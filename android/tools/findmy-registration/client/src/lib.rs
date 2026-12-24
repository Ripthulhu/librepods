// SPDX-License-Identifier: GPL-3.0-or-later
//! Optional in-process rustpush integration. The platform supplies its own
//! interactive sign-in, device trust and iCloud Keychain context. No serialized
//! credentials, account files, activation material or IPC enter this interface.
use librepods_findmy_report::{live_owner_report, InvalidReport, OwnerBinding};
use rustpush::{
    cloudkit::{
        pcs_keys_for_record, CloudKitClient, CloudKitSession, CloudKitState,
        FetchRecordChangesOperation,
    },
    cloudkit_proto::request_operation::header::{Database, IsolationLevel},
    findmy::FindMyClient,
    AnisetteProvider, AppleAccount, DebugMutex, DebugRwLock, LoginState, OSConfig, TokenProvider,
};
use std::{sync::Arc, time::Duration};
use tokio::time::timeout;

#[derive(Debug, PartialEq, Eq)]
pub enum AccessError {
    SignInRequired,
    TwoFactorRequired,
    AdditionalStepRequired,
    ServiceUnavailable,
    AccountChanged,
    ProtectedDataUnavailable,
    IncompleteRead,
    TimedOut,
}

fn signed_in(state: &LoginState) -> Result<(), AccessError> {
    match state {
        LoginState::LoggedIn => Ok(()),
        LoginState::NeedsLogin => Err(AccessError::SignInRequired),
        LoginState::NeedsExtraStep(_) => Err(AccessError::AdditionalStepRequired),
        LoginState::NeedsDevice2FA
        | LoginState::Needs2FAVerification
        | LoginState::NeedsSMS2FA
        | LoginState::NeedsSMS2FAVerification(_) => Err(AccessError::TwoFactorRequired),
    }
}

/// A fresh client for one interactive Apple Account login. This object cannot
/// be deserialized, used as an account cache, or transferred between processes.
pub struct Owner<P: AnisetteProvider> {
    cloud: Arc<CloudKitClient<P>>,
    account_id: String,
}

impl<P: AnisetteProvider> Owner<P> {
    /// Consume the successful result of the platform's rustpush AppleAccount
    /// flow. Leave all factor, consent and account-update prompts to that flow.
    pub async fn after_login(
        state: &LoginState,
        account: AppleAccount<P>,
        config: Arc<dyn OSConfig>,
    ) -> Result<Self, AccessError> {
        signed_in(state)?;
        let account_id = account
            .spd
            .as_ref()
            .and_then(|fields| fields.get("DsPrsId"))
            .and_then(|value| value.as_unsigned_integer())
            .filter(|id| *id != 0)
            .ok_or(AccessError::SignInRequired)?
            .to_string();
        let cloud_state =
            CloudKitState::new(account_id.clone()).ok_or(AccessError::ServiceUnavailable)?;
        let anisette = account.anisette.clone();
        let token_provider = TokenProvider::new(Arc::new(DebugMutex::new(account)), config.clone());
        timeout(Duration::from_secs(30), token_provider.refresh_mme())
            .await
            .map_err(|_| AccessError::TimedOut)?
            .map_err(|_| AccessError::ServiceUnavailable)?;
        let cloud = Arc::new(CloudKitClient {
            state: DebugRwLock::new(cloud_state),
            anisette,
            token_provider,
            config,
        });
        Ok(Self { cloud, account_id })
    }

    /// Use the same client when the platform initializes its trusted Find My context.
    pub fn cloud(&self) -> Arc<CloudKitClient<P>> {
        self.cloud.clone()
    }

    /// Keep the returned binding alongside the foreground platform login.
    /// Drop it on logout, then signal RustpushRecords.ownerChanged() on Android.
    /// The caller owns a running multi-thread runtime. JNI reads run on an IO worker.
    pub async fn bind(
        self: Arc<Self>,
        items: Arc<FindMyClient<P>>,
    ) -> Result<OwnerBinding, AccessError>
    where
        P: Send + 'static,
    {
        if !Arc::ptr_eq(&items.client, &self.cloud)
            || items.state.state.lock().await.dsid != self.account_id
        {
            return Err(AccessError::AccountChanged);
        }
        let runtime =
            tokio::runtime::Handle::try_current().map_err(|_| AccessError::ServiceUnavailable)?;
        OwnerBinding::bind(move |target, current| {
            runtime
                .block_on(self.read_registration(&items, target, current))
                .map_err(|_| InvalidReport)
        })
        .map_err(|_| AccessError::ServiceUnavailable)
    }

    /// One explicit foreground read. 'current' must become permanently false
    /// on logout, a change of connected pair, or cancellation of the request.
    pub async fn read_registration(
        &self,
        items: &FindMyClient<P>,
        target: [&str; 3],
        current: impl Fn() -> bool,
    ) -> Result<Option<Vec<u8>>, AccessError> {
        timeout(Duration::from_secs(30), async {
            let same_account = || async {
                if !current() || !Arc::ptr_eq(&items.client, &self.cloud) {
                    return false;
                }
                let same = items.state.state.lock().await.dsid == self.account_id;
                same && current()
            };
            if !same_account().await {
                return Err(AccessError::AccountChanged);
            }
            // Ask the authenticated item client to open its own container.
            // sync_items and zone setup can write to the account, so neither
            // is appropriate here. Missing protected access stays missing.
            let container = items
                .get_container()
                .await
                .map_err(|_| AccessError::ServiceUnavailable)?;
            if !same_account().await
                || container.database_type != Database::PrivateDb
                || !Arc::ptr_eq(&container.client, &self.cloud)
                || container.user_id.trim().is_empty()
            {
                return Err(AccessError::AccountChanged);
            }
            let zone = container.private_zone("BeaconStore".to_owned());
            let keys = container
                .keys
                .lock()
                .await
                .get("BeaconStore")
                .cloned()
                .ok_or(AccessError::ProtectedDataUnavailable)?;
            let active = || async {
                if !same_account().await {
                    return false;
                }
                let same = items
                    .container
                    .lock()
                    .await
                    .as_ref()
                    .is_some_and(|open| Arc::ptr_eq(open, &container));
                same && current()
            };
            let report = live_owner_report(
                &zone,
                target,
                |request| async {
                    if !active().await {
                        return None;
                    }
                    let mut responses = container
                        .perform_operations_checked(
                            &CloudKitSession::new(),
                            &[FetchRecordChangesOperation(request)],
                            IsolationLevel::Zone,
                        )
                        .await
                        .ok()?;
                    let (assets, page) = responses.pop()?;
                    (responses.is_empty() && assets.is_empty() && active().await).then_some(page)
                },
                |record| pcs_keys_for_record(record, &keys).ok(),
            )
            .await;
            if !active().await {
                return Err(AccessError::AccountChanged);
            }
            report.map_err(|_| AccessError::IncompleteRead)
        })
        .await
        .map_err(|_| AccessError::TimedOut)?
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn only_a_completed_login_can_begin_service_authorization() {
        assert_eq!(signed_in(&LoginState::LoggedIn), Ok(()));
        assert_eq!(
            signed_in(&LoginState::NeedsLogin),
            Err(AccessError::SignInRequired)
        );
        for state in [
            LoginState::Needs2FAVerification,
            LoginState::NeedsDevice2FA,
            LoginState::NeedsSMS2FA,
        ] {
            assert_eq!(signed_in(&state), Err(AccessError::TwoFactorRequired));
        }
        assert_eq!(
            signed_in(&LoginState::NeedsExtraStep("pending".into())),
            Err(AccessError::AdditionalStepRequired)
        );
    }
}
