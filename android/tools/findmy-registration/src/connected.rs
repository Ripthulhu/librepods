// SPDX-License-Identifier: GPL-3.0-or-later
//! One foreground owner per app process. Android sees only a generation number.
//! Dropping the binding on logout invalidates outstanding reads immediately.
use crate::{Checked, InvalidReport};
use std::sync::{Arc, Mutex};

type Read = dyn Fn([&str; 3], &dyn Fn() -> bool) -> Checked<Option<Vec<u8>>> + Send + Sync;
static OWNER: Mutex<(i64, Option<Arc<Read>>)> = Mutex::new((0, None));

#[must_use = "Keep the binding only for the lifetime of this login"]
pub struct OwnerBinding(i64);

impl OwnerBinding {
    pub fn bind(
        read: impl Fn([&str; 3], &dyn Fn() -> bool) -> Checked<Option<Vec<u8>>> + Send + Sync + 'static,
    ) -> Checked<Self> {
        let mut state = OWNER.lock().map_err(|_| InvalidReport)?;
        state.0 = state.0.checked_add(1).ok_or(InvalidReport)?;
        let generation = state.0;
        let old = state.1.replace(Arc::new(read));
        drop(state);
        drop(old);
        Ok(Self(generation))
    }
}

impl Drop for OwnerBinding {
    fn drop(&mut self) {
        if let Ok(mut state) = OWNER.lock() {
            if state.0 == self.0 {
                let reader = state.1.take();
                drop(state);
                drop(reader);
            }
        }
    }
}

#[no_mangle]
pub extern "C" fn lp_findmy_owner_generation() -> i64 {
    match OWNER.lock() {
        Ok(state) if state.1.is_some() => state.0,
        _ => 0,
    }
}

pub(crate) fn read(generation: i64, data: &[u8]) -> Checked<Option<Vec<u8>>> {
    let serials = std::str::from_utf8(data).map_err(|_| InvalidReport)?;
    let mut fields = serials.split('\n');
    let mut next = || fields.next().ok_or(InvalidReport);
    let target = [next()?, next()?, next()?];
    if fields.next().is_some() {
        return Err(InvalidReport);
    }
    crate::live::validate_target(target)?;
    let reader = {
        let state = OWNER.lock().map_err(|_| InvalidReport)?;
        if state.0 != generation {
            return Err(InvalidReport);
        }
        state.1.clone().ok_or(InvalidReport)?
    };
    // Never hold the owner lock over a network request.
    let current = || lp_findmy_owner_generation() == generation;
    let mut report = reader(target, &current)?;
    if !current()
        || report
            .as_ref()
            .is_some_and(|r| r.is_empty() || r.len() > 8192)
    {
        if let Some(bytes) = &mut report {
            bytes.fill(0);
        }
        return Err(InvalidReport);
    }
    Ok(report)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn only_a_current_owner_can_return_a_report() {
        const PAIR: &[u8] = b"LEFT\nRIGHT\nCASE";
        assert_eq!(lp_findmy_owner_generation(), 0);
        assert!(read(0, PAIR).is_err());
        let first = OwnerBinding::bind(|_, _| Ok(None)).unwrap();
        assert_eq!(read(first.0, PAIR), Ok(None));
        let second = OwnerBinding::bind(|target, active| {
            assert_eq!(target, ["LEFT", "RIGHT", "CASE"]);
            assert!(active());
            Ok(Some(vec![5]))
        })
        .unwrap();
        assert!(read(first.0, PAIR).is_err());
        drop(first);
        assert_eq!(read(second.0, PAIR), Ok(Some(vec![5])));
        assert!(read(second.0, b"LEFT\nRIGHT\n").is_err());
        assert!(read(second.0, b"LEFT\nRIGHT\nCASE\nEXTRA").is_err());
        drop(second);
        let third = OwnerBinding::bind(|_, active| {
            let _replacement = OwnerBinding::bind(|_, _| Ok(None))?;
            assert!(!active());
            Ok(Some(vec![1]))
        })
        .unwrap();
        assert!(read(third.0, PAIR).is_err());
        assert_eq!(lp_findmy_owner_generation(), 0);
    }
}
