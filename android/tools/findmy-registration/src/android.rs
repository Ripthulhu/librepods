// SPDX-License-Identifier: GPL-3.0-or-later
//! The file reader is offline. The separate foreground read requires a bound
//! in-process owner. The caller owns both buffers.
use crate::{from_owner_records, Checked, InvalidReport};
use cloudkit_proto::{Record, RetrieveChangesResponse};
use prost::Message;

const LIMIT: usize = 8192;

fn snapshot(data: &[u8]) -> Checked<String> {
    let page = RetrieveChangesResponse::decode(data).map_err(|_| InvalidReport)?;
    // Only a finished metadata view. No deltas, tombstones, page tokens,
    // unrelated fields or shared material may be passed across this boundary.
    if page.status != Some(3)
        || !(1..=4).contains(&page.change.len())
        || page.sync_continuation_token.is_some()
        || page.client_change_token.is_some()
        || page.pending_archived_records == Some(true)
        || !page.changed_deltas.is_empty()
        || !page.changed_shares.is_empty()
        || !page.sync_obligations.is_empty()
        || page.zone_attributes_changes.is_some()
    {
        return Err(InvalidReport);
    }
    let mut group = None;
    let mut members = Vec::new();
    for change in page.change {
        let record = change.record.ok_or(InvalidReport)?;
        if change.identifier.is_none()
            || change.identifier != record.record_identifier
            || change.record_type.is_some() && change.record_type != record.r#type
            || record.protection_info.is_some()
            || record.pcs_key.is_some()
        {
            return Err(InvalidReport);
        }
        let ty = record.r#type.as_ref().and_then(|t| t.name.as_deref());
        for field in &record.record_field {
            let name = field.identifier.as_ref().and_then(|i| i.name.as_deref());
            if !matches!(
                (ty, name),
                (Some("BeaconGroup"), Some("beaconMap" | "isFMNEnabled"))
                    | (Some("MasterBeaconRecord"), Some("groupIdentifier"))
            ) {
                return Err(InvalidReport);
            }
        }
        match ty {
            Some("BeaconGroup") if group.is_none() => group = Some(record),
            Some("MasterBeaconRecord") => members.push(record),
            _ => return Err(InvalidReport),
        }
    }
    let group: Record = group.ok_or(InvalidReport)?;
    let zone = group
        .record_identifier
        .as_ref()
        .and_then(|id| id.zone_identifier.as_ref())
        .ok_or(InvalidReport)?;
    from_owner_records(zone, &group, &members)
}

/// # Safety
/// The JNI shim supplies disjoint input and output buffers valid for the call.
/// Return the written length, or zero without exposing a partial result.
#[no_mangle]
pub unsafe extern "C" fn lp_findmy_project(
    input: *const u8,
    size: usize,
    output: *mut u8,
    capacity: usize,
) -> usize {
    if input.is_null() || output.is_null() || !(1..=LIMIT).contains(&size) {
        return 0;
    }
    let bytes = unsafe { std::slice::from_raw_parts(input, size) };
    let Ok(Ok(report)) = std::panic::catch_unwind(|| snapshot(bytes)) else {
        return 0;
    };
    if report.len() > capacity.min(LIMIT) {
        return 0;
    }
    unsafe {
        std::ptr::copy_nonoverlapping(report.as_ptr(), output, report.len());
    }
    report.len()
}

/// # Safety
/// JNI provides nonoverlapping buffers valid for the duration of this call.
/// A negative length means unavailable. Zero means no exact three-part match.
#[no_mangle]
pub unsafe extern "C" fn lp_findmy_read(
    generation: i64,
    input: *const u8,
    size: usize,
    output: *mut u8,
    capacity: usize,
) -> isize {
    if generation <= 0 || input.is_null() || output.is_null() || !(5..=62).contains(&size) {
        return -1;
    }
    let bytes = unsafe { std::slice::from_raw_parts(input, size) };
    match std::panic::catch_unwind(|| crate::connected::read(generation, bytes)) {
        Ok(Ok(Some(mut report))) => {
            let result = if report.len() <= capacity.min(LIMIT) {
                unsafe { std::ptr::copy_nonoverlapping(report.as_ptr(), output, report.len()) };
                report.len() as isize
            } else {
                -1
            };
            report.fill(0);
            result
        }
        Ok(Ok(None)) => 0,
        _ => -1,
    }
}
