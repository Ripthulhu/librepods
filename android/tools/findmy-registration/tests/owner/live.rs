// SPDX-License-Identifier: GPL-3.0-or-later
use super::*;
use cloudkit_proto::{
    record::field, retrieve_changes_response::RecordChange, CloudKitEncryptedValue,
    CloudKitEncryptor, RetrieveChangesResponse as Page,
};
use librepods_findmy_report::lp_findmy_project;
use librepods_findmy_report::{live_owner_report, InvalidReport};
use prost::Message;
use std::future::{ready, Future};
use std::task::{Context, Poll, Waker};

// Identity transport exercises rustpush's real value encodings with synthetic bytes.
struct TestFields;
impl CloudKitEncryptor for TestFields {
    fn encrypt_data(&self, bytes: &[u8], _: &str) -> Vec<u8> {
        bytes.to_vec()
    }
    fn decrypt_data(&self, bytes: &[u8], name: &str) -> Vec<u8> {
        assert!(matches!(
            name,
            "beaconMap" | "groupIdentifier" | "isFMNEnabled"
        ));
        bytes.to_vec()
    }
}

fn protected(name: &str, data: impl CloudKitEncryptedValue) -> record::Field {
    record::Field {
        identifier: Some(field::Identifier {
            name: Some(name.into()),
        }),
        value: data.to_value_encrypted(&TestFields, name),
    }
}
fn upsert(record: Record) -> RecordChange {
    RecordChange {
        identifier: record.record_identifier.clone(),
        record_type: record.r#type.clone(),
        record: Some(record),
        ..Default::default()
    }
}
fn catalog() -> Vec<RecordChange> {
    let mut group = group();
    group.record_field = vec![
        protected("beaconMap", membership().to_string().into_bytes()),
        protected("isFMNEnabled", 0i64),
        protected("name", "Never export".to_string()),
    ];
    let mut changes = vec![upsert(group)];
    changes.extend(IDS.map(|id| {
        let mut r = record("MasterBeaconRecord", id);
        r.record_field
            .push(protected("groupIdentifier", GROUP.to_string()));
        upsert(r)
    }));
    changes
}

// The Android boundary only accepts a finished, decoded view. Use the same
// three anonymous members and expected response as the Compose UI tests.
fn decoded() -> Page {
    let mut changes = catalog();
    for row in &mut changes {
        let fields = &mut row.record.as_mut().unwrap().record_field;
        fields.retain(|f| f.identifier.as_ref().unwrap().name() != "name");
        for field in fields {
            let value = field.value.as_mut().unwrap();
            value.is_encrypted = Some(false);
            match field.identifier.as_ref().unwrap().name() {
                "beaconMap" => value.r#type = Some(field::value::Type::BytesType as i32),
                "isFMNEnabled" => {
                    value.bytes_value = None;
                    value.signed_value = Some(0);
                }
                "groupIdentifier" => {
                    value.bytes_value = None;
                    value.string_value = Some(GROUP.to_owned());
                }
                _ => unreachable!(),
            }
        }
    }
    page(changes, None)
}

fn project(bytes: &[u8], output: &mut [u8]) -> usize {
    // Both non-overlapping slices remain live for the complete call.
    unsafe {
        lp_findmy_project(
            bytes.as_ptr(),
            bytes.len(),
            output.as_mut_ptr(),
            output.len(),
        )
    }
}

#[test]
fn native_projection_matches_the_android_fixture_in_any_order() {
    let mut view = decoded();
    view.change.reverse();
    let mut out = [0; 8192];
    let bytes = view.encode_to_vec();
    let n = project(&bytes, &mut out);
    let expected = include_str!("../../../../app/src/test/resources/findmy/owner.json");
    assert_eq!(
        serde_json::from_slice::<Value>(&out[..n]).unwrap(),
        serde_json::from_str::<Value>(expected).unwrap()
    );
    assert!(out[n..].iter().all(|v| *v == 0));
}

#[test]
fn native_projection_never_returns_partial_or_unscoped_data() {
    let mut small = [1; 16];
    assert_eq!(project(&decoded().encode_to_vec(), &mut small), 0);
    assert_eq!(small, [1; 16]);
    let mut out = [1; 8192];
    for bytes in [&[][..], &[0xff, 0xff], &[0u8; 8193]] {
        assert_eq!(project(bytes, &mut out), 0);
    }
    let mut view = decoded();
    view.change[0].identifier = view.change[1].identifier.clone();
    assert_eq!(project(&view.encode_to_vec(), &mut out), 0);
    let mut pending = decoded();
    pending.sync_continuation_token = Some(vec![1]);
    assert_eq!(project(&pending.encode_to_vec(), &mut out), 0);
    let mut extra = decoded();
    extra.change[0]
        .record
        .as_mut()
        .unwrap()
        .record_field
        .push(protected("name", "extra".to_string()));
    assert_eq!(project(&extra.encode_to_vec(), &mut out), 0);
    let mut deleted = decoded();
    deleted.change[1].record = None;
    assert_eq!(project(&deleted.encode_to_vec(), &mut out), 0);
    assert_eq!(project(&page(catalog(), None).encode_to_vec(), &mut out), 0);
    assert_eq!(out, [1; 8192]);
}

fn page(change: Vec<RecordChange>, more: Option<u8>) -> Page {
    Page {
        change,
        status: Some(if more.is_some() { 1 } else { 3 }),
        sync_continuation_token: more.map(|v| vec![v]),
        ..Default::default()
    }
}

const TARGET: [&str; 3] = ["TESTLEFT1", "TESTRIGHT1", "TESTCASE1"];

fn read(pages: Vec<Page>) -> Result<Vec<Value>, InvalidReport> {
    read_for(pages, TARGET)
}

fn read_for(pages: Vec<Page>, target: [&str; 3]) -> Result<Vec<Value>, InvalidReport> {
    let mut pages = pages.into_iter();
    let mut expected = None;
    let zone = zone();
    let mut run = std::pin::pin!(live_owner_report(
        &zone,
        target,
        |request| {
            assert_eq!(request.zone_identifier.as_ref(), Some(&zone));
            assert_eq!(request.sync_continuation_token, expected);
            assert_eq!(request.assets_to_download.unwrap().all_assets, Some(false));
            assert_eq!(request.newest_first, Some(false));
            assert_eq!(
                request
                    .requested_fields
                    .unwrap()
                    .fields
                    .into_iter()
                    .map(|field| field.name.unwrap())
                    .collect::<Vec<_>>(),
                ["beaconMap", "isFMNEnabled", "groupIdentifier"]
            );
            let page = pages.next();
            expected = page
                .as_ref()
                .and_then(|p| p.sync_continuation_token.clone());
            ready(page)
        },
        |record| {
            assert!(record
                .record_field
                .iter()
                .all(|f| f.identifier.as_ref().unwrap().name() != "name"));
            Some(TestFields)
        }
    ));
    let Poll::Ready(reports) = run.as_mut().poll(&mut Context::from_waker(Waker::noop())) else {
        panic!("all simulated pages are ready");
    };
    Ok(reports?
        .iter()
        .map(|bytes| serde_json::from_slice(bytes).unwrap())
        .collect())
}

#[test]
fn one_bound_pair_only_and_no_order_based_matches() {
    let rows = catalog();
    for other in [
        ["TESTLEFT1", "TESTRIGHT1", "NEWCASE"],
        ["TESTRIGHT1", "TESTLEFT1", "TESTCASE1"],
        ["testleft1", "TESTRIGHT1", "TESTCASE1"],
    ] {
        assert!(read_for(vec![page(rows.clone(), None)], other)
            .unwrap()
            .is_empty());
    }
    let mut reversed = membership();
    reversed.as_array_mut().unwrap().rotate_left(2);
    let mut changed = rows;
    changed[0].record.as_mut().unwrap().record_field[0] =
        protected("beaconMap", reversed.to_string().into_bytes());
    assert_eq!(read(vec![page(changed, None)]).unwrap().len(), 1);
}

#[test]
fn exact_serials_can_place_warnings_but_never_supply_missing_roles() {
    for (state, expected) in [
        (json!(["l"]), "locked"),
        (json!(["p", IDS[2], 42, 2]), "unknown"),
        (json!(["u"]), "unpaired"),
    ] {
        let mut map = membership();
        map[5] = state;
        let mut rows = catalog();
        rows[0].record.as_mut().unwrap().record_field[0] =
            protected("beaconMap", map.to_string().into_bytes());
        // The missing role must not cause a lookup, even for an existing member.
        rows[3].record.as_mut().unwrap().record_field = vec![protected("groupIdentifier", 123i64)];
        let result = read(vec![page(rows.clone(), None)]).unwrap();
        assert_eq!(
            result[0]["group"]["beaconMap"][2],
            json!({"serial": "TESTCASE1", "state": expected})
        );
        assert_eq!(result[0]["members"].as_array().unwrap().len(), 2);
        assert!(read_for(
            vec![page(rows, None)],
            ["TESTLEFT1", "TESTRIGHT1", "NEWCASE"]
        )
        .unwrap()
        .is_empty());
    }
}

#[test]
fn empty_or_unsupported_maps_cannot_identify_a_pair() {
    for map in [json!([]), json!([serial(b"TESTLEFT1"), ["l"]]), json!({})] {
        let mut rows = catalog();
        rows[0].record.as_mut().unwrap().record_field[0] =
            protected("beaconMap", map.to_string().into_bytes());
        assert!(read(vec![page(rows, None)]).unwrap().is_empty());
    }
}

#[test]
fn incomplete_targets_are_rejected_before_fetching_any_page() {
    for target in [
        ["", "R", "C"],
        ["L", "L", "C"],
        ["L", "R", "R"],
        ["L", "R", "A/B"],
        ["L", "R", "012345678901234567890"],
    ] {
        let zone = zone();
        let mut run = std::pin::pin!(live_owner_report(
            &zone,
            target,
            |_| -> std::future::Ready<Option<Page>> { panic!("unexpected fetch") },
            |_| Some(TestFields)
        ));
        assert!(matches!(
            run.as_mut().poll(&mut Context::from_waker(Waker::noop())),
            Poll::Ready(Err(_))
        ));
    }
}

#[test]
fn two_matching_groups_are_ambiguous_even_across_pages() {
    let rows = catalog();
    let mut second = record("BeaconGroup", "77cc6539-d983-401c-a23c-7c7928036b99");
    second.record_field = rows[0].record.as_ref().unwrap().record_field.clone();
    assert!(read(vec![page(rows, Some(8)), page(vec![upsert(second)], None)]).is_err());
}

#[test]
fn unrelated_group_flags_and_member_details_are_never_opened() {
    let mut other = record("BeaconGroup", "77cc6539-d983-401c-a23c-7c7928036b99");
    let mut map = membership();
    map[0] = serial(b"OTHERLEFT");
    other.record_field = vec![
        protected("beaconMap", map.to_string().into_bytes()),
        // The wrong type would abort a read if this field were opened.
        protected("isFMNEnabled", "unrelated".to_owned()),
    ];
    let rows = vec![upsert(other)];
    let result = read(vec![page(rows, Some(2)), page(catalog(), None)]).unwrap();
    assert_eq!(result.len(), 1);
    assert!(!result[0].to_string().contains("OTHERLEFT"));
}

#[test]
fn no_partial_result_on_unknown_status_obligations_or_changed_shares() {
    let mut invalid = page(catalog(), Some(5));
    invalid.status = Some(999);
    assert!(read(vec![invalid, page(vec![], None)]).is_err());
    let mut pending = page(catalog(), None);
    pending.sync_obligations.push(vec![1]);
    assert!(read(vec![pending]).is_err());
    let mut shared = page(catalog(), None);
    shared.changed_shares.push(vec![1]);
    assert!(read(vec![shared]).is_err());
}

#[test]
fn unnamed_members_across_pages_produce_the_android_fixture() {
    let mut rows = catalog();
    let group = rows.remove(0);
    rows.push(upsert(record("BeaconNamingRecord", "not-a-uuid")));
    let actual = read(vec![page(rows, Some(9)), page(vec![group], None)]).unwrap();
    let fixture: Value = serde_json::from_str(include_str!(
        "../../../../app/src/test/resources/findmy/owner.json"
    ))
    .unwrap();
    assert_eq!(actual, vec![fixture]);
}

#[test]
fn deletions_in_order_do_not_resurrect_stale_members_or_groups() {
    let rows = catalog();
    let mut delete = rows[1].clone();
    delete.record = None;
    let mut remove_group = rows[0].clone();
    remove_group.record = None;
    let result = read(vec![
        page(rows.clone(), Some(7)),
        page(vec![delete.clone()], None),
    ])
    .unwrap();
    assert_eq!(result[0]["members"].as_array().unwrap().len(), 2);
    let mut restored = rows.clone();
    restored.extend([delete, rows[1].clone()]);
    assert_eq!(
        read(vec![page(restored, None)]).unwrap()[0]["members"]
            .as_array()
            .unwrap()
            .len(),
        3
    );
    assert!(
        read(vec![page(rows, Some(7)), page(vec![remove_group], None)])
            .unwrap()
            .is_empty()
    );
}

#[test]
fn missing_page_repeat_token_unknown_status_or_pending_archive_never_publish() {
    let first = page(catalog(), Some(7));
    assert!(read(vec![first.clone()]).is_err());
    assert!(read(vec![first.clone(), first, page(vec![], None)]).is_err());
    let mut bad = page(catalog(), None);
    bad.status = None;
    assert!(read(vec![bad]).is_err());
    let mut partial = page(catalog(), None);
    partial.pending_archived_records = Some(true);
    assert!(read(vec![partial]).is_err());
    assert!(read((0..65).map(|i| page(vec![], Some(i))).collect()).is_err());
}

#[test]
fn mismatched_zone_id_or_type_invalidates_the_view() {
    let mut rows = catalog();
    rows[1]
        .identifier
        .as_mut()
        .unwrap()
        .zone_identifier
        .as_mut()
        .unwrap()
        .owner_identifier = id("OTHER", Type::User);
    assert!(read(vec![page(rows, None)]).is_err());
    let mut rows = catalog();
    rows[1].identifier = rows[2].identifier.clone();
    assert!(read(vec![page(rows, None)]).is_err());
    let mut rows = catalog();
    rows[1].record_type = rows[0].record_type.clone();
    assert!(read(vec![page(rows, None)]).is_err());
}

#[test]
fn shared_replacement_and_type_change_remove_old_members() {
    let mut rows = catalog();
    let mut shared = rows[2].clone();
    shared.record.as_mut().unwrap().share_info = Some(Default::default());
    rows.extend([shared, upsert(record("BeaconNamingRecord", IDS[0]))]);
    let result = read(vec![page(rows, None)]).unwrap();
    assert_eq!(result[0]["members"].as_array().unwrap().len(), 1);
    assert_eq!(result[0]["members"][0]["recordName"], IDS[2]);
    // The following read cannot inherit any of the first owner's members.
    let mut rows = catalog();
    rows.truncate(1);
    assert!(read(vec![page(rows, None)]).unwrap()[0]["members"]
        .as_array()
        .unwrap()
        .is_empty());
}

#[test]
fn backlink_is_independent_and_malformed_protected_values_fail() {
    let mut rows = catalog();
    rows[2].record.as_mut().unwrap().record_field =
        vec![protected("groupIdentifier", IDS[0].to_owned())];
    let actual = read(vec![page(rows.clone(), None)]).unwrap();
    assert_eq!(actual[0]["members"][1]["groupIdentifier"], IDS[0]);
    rows[2].record.as_mut().unwrap().record_field.clear();
    assert!(
        read(vec![page(rows.clone(), None)]).unwrap()[0]["members"][1]
            .get("groupIdentifier")
            .is_none()
    );
    rows[1]
        .record
        .as_mut()
        .unwrap()
        .record_field
        .push(protected("groupIdentifier", GROUP.to_owned()));
    assert!(read(vec![page(rows, None)]).is_err());
    let mut rows = catalog();
    rows[0].record.as_mut().unwrap().record_field[1]
        .value
        .as_mut()
        .unwrap()
        .bytes_value = Some(vec![0xff]);
    assert!(read(vec![page(rows, None)]).is_err());
}
