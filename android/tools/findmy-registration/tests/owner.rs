// SPDX-License-Identifier: GPL-3.0-or-later
use base64::{engine::general_purpose::STANDARD, Engine};
use cloudkit_proto::{
    identifier::Type, record, Identifier, Record, RecordIdentifier, RecordZoneIdentifier,
};
use librepods_findmy_report::{from_owner_records, owner_report};
use serde_json::{json, Value};
use uuid::Uuid;

#[path = "owner/live.rs"]
mod live;

const GROUP: &str = "a9e85d57-fbcb-42f0-b524-2f2c678324f5";
const IDS: [&str; 3] = [
    "7f6bfd25-0602-49e7-9cdb-bb32a6bf2be1",
    "7f6bfd25-0602-49e7-9cdb-bb32a6bf2be2",
    "7f6bfd25-0602-49e7-9cdb-bb32a6bf2be3",
];

fn id(name: &str, kind: Type) -> Option<Identifier> {
    Some(Identifier {
        name: Some(name.into()),
        r#type: Some(kind as i32),
    })
}
fn zone() -> RecordZoneIdentifier {
    RecordZoneIdentifier {
        value: id("BeaconStore", Type::RecordZone),
        owner_identifier: id("TEST_OWNER", Type::User),
        ..Default::default()
    }
}
fn record(kind: &str, name: &str) -> Record {
    Record {
        record_identifier: Some(RecordIdentifier {
            value: id(name, Type::Record),
            zone_identifier: Some(zone()),
        }),
        r#type: Some(record::Type {
            name: Some(kind.into()),
        }),
        etag: Some("UNRELATED".into()),
        ..Default::default()
    }
}
fn group() -> Record {
    record("BeaconGroup", GROUP)
}

#[test]
fn read_decoded_rustpush_records_without_the_display_list_or_a_save() {
    use cloudkit_proto::{record::field, CloudKitValue};
    fn field(name: &str, v: field::Value) -> record::Field {
        record::Field {
            identifier: Some(field::Identifier {
                name: Some(name.into()),
            }),
            value: Some(v),
        }
    }
    let mut group = group();
    group.record_field = vec![
        field(
            "beaconMap",
            membership().to_string().into_bytes().to_value().unwrap(),
        ),
        field(
            "isFMNEnabled",
            field::Value {
                r#type: Some(field::value::Type::Int64Type as i32),
                signed_value: Some(0),
                ..Default::default()
            },
        ),
        field("name", "Never export this".to_owned().to_value().unwrap()),
    ];
    let mut records = IDS.map(|name| {
        let mut r = record("MasterBeaconRecord", name);
        r.record_field.push(field(
            "groupIdentifier",
            GROUP.to_owned().to_value().unwrap(),
        ));
        r
    });
    records.reverse();
    let report = from_owner_records(&zone(), &group, &records).unwrap();
    let fixture = include_str!("../../../app/src/test/resources/findmy/owner.json");
    assert_eq!(
        serde_json::from_str::<Value>(&report).unwrap(),
        serde_json::from_str::<Value>(fixture).unwrap()
    );
    let mut bad = records.clone();
    bad[0] = bad[1].clone();
    assert!(from_owner_records(&zone(), &group, &bad).is_err());
    let mut bad = group.clone();
    bad.record_field.push(group.record_field[0].clone());
    assert!(from_owner_records(&zone(), &bad, &records).is_err());
    group.record_field[0].value.as_mut().unwrap().is_encrypted = Some(true);
    assert!(from_owner_records(&zone(), &group, &records).is_err());
}
fn serial(value: &[u8]) -> Value {
    json!({"rawValue":STANDARD.encode(value)})
}
fn membership() -> Value {
    // Swift Codable uses alternating keys and values. The optional prefix varies.
    json!([
        serial(b"TESTLEFT1\0\0"),["p",IDS[0],{"data":"AQIDBAUG","type":1},"AAEC",42,0,0],
        serial(b"TESTRIGHT1"),["p",IDS[1],"YWJj",42,1,0],
        serial(b"TESTCASE1"),["p",IDS[2],42,2,1]
    ])
}

#[test]
fn same_report_as_android_with_no_extraneous_fields() {
    let records = IDS.map(|id| record("MasterBeaconRecord", id));
    let report = owner_report(
        &zone(),
        &group(),
        membership().to_string().as_bytes(),
        Some(false),
        |id| {
            let i = IDS.iter().position(|s| Uuid::parse_str(s).unwrap() == id)?;
            Some((&records[i], Some(GROUP)))
        },
    )
    .unwrap();
    let fixture = include_str!("../../../app/src/test/resources/findmy/owner.json");
    assert_eq!(
        serde_json::from_str::<Value>(&report).unwrap(),
        serde_json::from_str::<Value>(fixture).unwrap()
    );
}

#[test]
fn missing_member_and_missing_or_wrong_backlinks_stay_distinct() {
    let records = IDS.map(|id| record("MasterBeaconRecord", id));
    let report = owner_report(
        &zone(),
        &group(),
        membership().to_string().as_bytes(),
        None,
        |id| {
            if id.to_string() == IDS[0] {
                None
            } else if id.to_string() == IDS[1] {
                Some((&records[1], None))
            } else {
                Some((&records[2], Some(IDS[0])))
            }
        },
    )
    .unwrap();
    let data: Value = serde_json::from_str(&report).unwrap();
    assert!(data["group"].get("isFMNEnabled").is_none());
    assert_eq!(
        data["members"],
        json!([
            {"recordName": IDS[1]},
            {"recordName": IDS[2],"groupIdentifier":IDS[0]}
        ])
    );
}

#[test]
fn roleless_states_and_short_integer_tails_do_not_trigger_lookups() {
    let map = json!([
        serial(b"TESTCASE1"),
        ["l"],
        serial(b"TESTLEFT1"),
        ["u", 0, 0],
        serial(b"TESTRIGHT1"),
        ["p", IDS[1], 1, 0]
    ]);
    let report = owner_report(
        &zone(),
        &group(),
        map.to_string().as_bytes(),
        Some(true),
        |_| panic!(),
    )
    .unwrap();
    let data: Value = serde_json::from_str(&report).unwrap();
    assert_eq!(
        data["group"]["beaconMap"],
        json!([
            {"serial":"TESTCASE1","state":"locked"},
            {"serial":"TESTLEFT1","state":"unpaired","partId":0},
            {"serial":"TESTRIGHT1","state":"unknown"}
        ])
    );
    assert_eq!(data["members"], json!([]));
}

#[test]
fn shared_foreign_and_unrelated_records_are_rejected() {
    let raw = membership().to_string();
    let mut other_zone = zone();
    other_zone.owner_identifier = id("OTHER", Type::User);
    assert!(owner_report(&other_zone, &group(), raw.as_bytes(), None, |_| panic!()).is_err());
    let mut shared = group();
    shared.share_id = Some(Default::default());
    assert!(owner_report(&zone(), &shared, raw.as_bytes(), None, |_| panic!()).is_err());
    let mut wrong_owner = record("MasterBeaconRecord", IDS[0]);
    wrong_owner
        .record_identifier
        .as_mut()
        .unwrap()
        .zone_identifier = Some(other_zone);
    for bad in [
        wrong_owner,
        record("SharedBeaconRecord", IDS[0]),
        record("MasterBeaconRecord", IDS[1]),
    ] {
        assert!(
            owner_report(&zone(), &group(), raw.as_bytes(), None, |_| Some((
                &bad,
                Some(GROUP)
            )))
            .is_err()
        );
    }
}

#[test]
fn no_lookup_for_ambiguous_malformed_or_unsupported_groups() {
    for map in [
        json!([]),
        json!([serial(b"A")]),
        json!([serial(b"A"), ["p", "bad", 3, 1, 0]]),
        json!([serial(b"A"), ["u", 2, 0]]),
        json!([serial(b"A"), ["u", 3, 1]]),
        json!([serial(b"A"), ["p", IDS[0], 0, 1, 0]]),
        json!([serial(b"A"), ["l", 1]]),
        json!([
            serial(b"A"),
            ["p", IDS[0], 123, 0, 0],
            serial(b"B"),
            ["p", IDS[0], 123, 1, 0]
        ]),
        json!([serial(b"A"), ["u", 1, 0], serial(b"B"), ["u", 1, 0]]),
        json!([serial(b"A"), ["u", 0, 0], serial(b"A\0"), ["l"]]),
        json!([serial(b"\0\0"), ["l"]]),
        json!([serial(b"A\0B"), ["l"]]),
        json!([serial(b"A"), ["p", GROUP, 4, 0, 0]]),
    ] {
        assert!(owner_report(
            &zone(),
            &group(),
            map.to_string().as_bytes(),
            None,
            |_| panic!()
        )
        .is_err());
    }
    assert!(owner_report(&zone(), &group(), &[b' '; 8193], None, |_| panic!()).is_err());
}
