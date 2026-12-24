// SPDX-License-Identifier: GPL-3.0-or-later
//! One read of an existing private zone. No cursor, state or display-list dependency.
use crate::{id, parse_map, record_id, report_json, uuid, Checked, InvalidReport};
use cloudkit_proto::{
    identifier::Type,
    record::field::{self, value::Type as Kind},
    AssetsToDownload, CloudKitEncryptor, Record, RecordZoneIdentifier, RequestedFields,
    RetrieveChangesRequest, RetrieveChangesResponse,
};
use prost::Message;
use std::{
    collections::{BTreeMap, HashSet},
    future::Future,
};
use uuid::Uuid;

const GROUP: &str = "BeaconGroup";
const MEMBER: &str = "MasterBeaconRecord";
const FIELDS: [&str; 3] = ["beaconMap", "isFMNEnabled", "groupIdentifier"];

pub(crate) fn validate_target(target: [&str; 3]) -> Checked<()> {
    for (index, serial) in target.iter().enumerate() {
        if serial.is_empty()
            || serial.len() > 20
            || !serial.bytes().all(|b| b.is_ascii_alphanumeric())
            || target[..index].contains(serial)
        {
            return Err(InvalidReport);
        }
    }
    Ok(())
}

/// The owner client performs the supplied operation on its active private database
/// and provides its normal per-record field reader. Never use a shared database.
/// Every call starts at the beginning, including after an error or account change.
/// Errors intentionally omit transport details and the contents of the records.
/// The target serials are ordered left, right, case. A missing match does not
/// establish that the accessory is absent from the account.
pub async fn live_owner_report<F, Page, E>(
    zone: &RecordZoneIdentifier,
    target: [&str; 3],
    mut fetch: F,
    mut reader: impl FnMut(&Record) -> Option<E>,
) -> Checked<Option<Vec<u8>>>
where
    F: FnMut(RetrieveChangesRequest) -> Page,
    Page: Future<Output = Option<RetrieveChangesResponse>>,
    E: CloudKitEncryptor,
{
    if id(&zone.value, Type::RecordZone)? != "BeaconStore" {
        return Err(InvalidReport);
    }
    id(&zone.owner_identifier, Type::User)?;
    validate_target(target)?;
    let mut records = BTreeMap::new();
    let mut tokens = HashSet::new();
    let mut cursor = None;
    for _ in 0..64 {
        let page = fetch(RetrieveChangesRequest {
            zone_identifier: Some(zone.clone()),
            sync_continuation_token: cursor.take(),
            requested_fields: Some(RequestedFields {
                fields: FIELDS
                    .iter()
                    .map(|name| field::Identifier {
                        name: Some((*name).into()),
                    })
                    .collect(),
            }),
            max_changes: Some(200),
            requested_changes_types: Some(3),
            assets_to_download: Some(AssetsToDownload {
                all_assets: Some(false),
                asset_fields: None,
            }),
            newest_first: Some(false),
            ..Default::default()
        })
        .await
        .ok_or(InvalidReport)?;
        if page.pending_archived_records == Some(true)
            || !page.changed_deltas.is_empty()
            || !page.changed_shares.is_empty()
            || !page.sync_obligations.is_empty()
            || page.zone_attributes_changes.is_some()
            || page.change.len() > 200
        {
            return Err(InvalidReport);
        }
        // Keep only the newest version of each relevant record. Apply deletions,
        // type changes and transitions to shared records before decoding anything.
        for change in page.change {
            let outer = change.identifier.as_ref().ok_or(InvalidReport)?;
            if outer.zone_identifier.as_ref() != Some(zone) {
                return Err(InvalidReport);
            }
            let name = id(&outer.value, Type::Record)?;
            let Ok(key) = uuid(name) else {
                // Other record classes use non-UUID names.
                if matches!(
                    change.record_type.as_ref().and_then(|t| t.name.as_deref()),
                    Some(GROUP | MEMBER)
                ) || matches!(change.record.as_ref().and_then(kind), Some(GROUP | MEMBER))
                {
                    return Err(InvalidReport);
                }
                continue;
            };
            records.remove(&key);
            let Some(mut record) = change.record else {
                continue;
            };
            if record.record_identifier.as_ref() != Some(outer)
                || (change.record_type.is_some() && change.record_type != record.r#type)
            {
                return Err(InvalidReport);
            }
            let Some(ty @ (GROUP | MEMBER)) = kind(&record) else {
                continue;
            };
            if record_id(zone, &record, ty).is_err() {
                continue; // never retain shared records
            }
            record.record_field.retain(|f| {
                f.identifier
                    .as_ref()
                    .and_then(|i| i.name.as_deref())
                    .is_some_and(|name| FIELDS.contains(&name))
            });
            if records.len() >= 512 {
                return Err(InvalidReport);
            }
            records.insert(key, record);
        }
        match page.status {
            Some(3) => return project(zone, target, &records, &mut reader),
            Some(1 | 2) => {
                let next = page.sync_continuation_token.ok_or(InvalidReport)?;
                if next.is_empty() || next.len() > 8192 || !tokens.insert(next.clone()) {
                    return Err(InvalidReport);
                }
                cursor = Some(next);
            }
            _ => return Err(InvalidReport),
        }
    }
    Err(InvalidReport)
}

fn kind(record: &Record) -> Option<&str> {
    record.r#type.as_ref()?.name.as_deref()
}

// Only request a field reader for protected values. The upstream scalar
// helpers substitute defaults for absent values, so inspect presence here.
fn value<E: CloudKitEncryptor>(
    record: &Record,
    name: &str,
    ty: Kind,
    reader: &mut impl FnMut(&Record) -> Option<E>,
) -> Checked<Option<field::Value>> {
    let mut fields = record
        .record_field
        .iter()
        .filter(|f| f.identifier.as_ref().and_then(|i| i.name.as_deref()) == Some(name));
    let Some(f) = fields.next() else {
        return Ok(None);
    };
    let v = f.value.as_ref().ok_or(InvalidReport)?;
    if fields.next().is_some() {
        return Err(InvalidReport);
    }
    let protected =
        v.is_encrypted == Some(true) || v.r#type == Some(Kind::EncryptedBytesType as i32);
    if v.r#type != Some(ty as i32)
        && !(ty == Kind::BytesType && v.r#type == Some(Kind::EncryptedBytesType as i32))
    {
        return Err(InvalidReport);
    }
    if !protected {
        return Ok(Some(v.clone()));
    }
    let data = v
        .bytes_value
        .as_deref()
        .filter(|b| !b.is_empty() && b.len() <= 16384)
        .ok_or(InvalidReport)?;
    // The upstream PCS reader can panic on a malformed protected value.
    let decoded = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
        reader(record).map(|key| key.decrypt_data(data, name))
    }))
    .ok()
    .flatten()
    .filter(|data| !data.is_empty() && data.len() <= 16384)
    .ok_or(InvalidReport)?;
    let mut field = field::Value::default();
    if ty == Kind::BytesType {
        field.bytes_value = Some(decoded);
    } else {
        let scalar =
            field::EncryptedValue::decode(decoded.as_slice()).map_err(|_| InvalidReport)?;
        field.signed_value = scalar.signed_value;
        field.string_value = scalar.string_value;
    }
    Ok(Some(field))
}

fn project<E: CloudKitEncryptor>(
    zone: &RecordZoneIdentifier,
    target: [&str; 3],
    records: &BTreeMap<Uuid, Record>,
    reader: &mut impl FnMut(&Record) -> Option<E>,
) -> Checked<Option<Vec<u8>>> {
    let mut selected = None;
    for (&group_id, group) in records.iter().filter(|(_, r)| kind(r) == Some(GROUP)) {
        let Some(map) = value(group, "beaconMap", Kind::BytesType, reader)? else {
            continue;
        };
        // Other accessories may have a different layout. Never assign roles
        // by dictionary order or include their records in a supported group.
        let Ok(parts) = parse_map(group_id, map.bytes_value.as_deref().ok_or(InvalidReport)?)
        else {
            continue;
        };
        if parts.len() != target.len()
            || !parts.iter().all(|(serial, part)| match part.role {
                Some(role) => target.get(role as usize).copied() == Some(serial.as_str()),
                // Both sets of serials are unique. A roleless row may place
                // a warning for this exact pair, never a positive member link.
                None => part.link.is_none() && target.contains(&serial.as_str()),
            })
        {
            continue;
        }
        if selected.is_some() {
            return Err(InvalidReport);
        }
        selected = Some((group_id, group, parts));
    }
    // Do not decode a single member or network flag for any other group.
    let Some((group_id, group, parts)) = selected else {
        return Ok(None);
    };
    let enabled = match value(group, "isFMNEnabled", Kind::Int64Type, reader)? {
        Some(v) => Some(match v.signed_value {
            Some(0) => false,
            Some(1) => true,
            _ => return Err(InvalidReport),
        }),
        None => None,
    };
    let report = report_json(zone, group_id, parts, enabled, |key| {
        let Some(member) = records.get(&key).filter(|r| kind(r) == Some(MEMBER)) else {
            return Ok(None);
        };
        let back = value(member, "groupIdentifier", Kind::StringType, reader)?
            .map(|v| v.string_value.ok_or(InvalidReport))
            .transpose()?;
        Ok(Some((member, back)))
    })?;
    if report.len() > 8192 {
        return Err(InvalidReport);
    }
    Ok(Some(report.into_bytes()))
}
