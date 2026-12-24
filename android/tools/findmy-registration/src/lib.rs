// SPDX-License-Identifier: GPL-3.0-or-later
//! Read-only projection of an existing owner snapshot into a LibrePods report.
//! The caller owns authorization and transport. No account data is persisted here.

mod android;
mod connected;
pub use android::{lp_findmy_project, lp_findmy_read};
pub use connected::{lp_findmy_owner_generation, OwnerBinding};
mod live;
pub use live::live_owner_report;

use base64::{engine::general_purpose::STANDARD, Engine};
use cloudkit_proto::{identifier::Type, record::field, Identifier, Record, RecordZoneIdentifier};
use serde::Deserialize;
use serde_json::{json, Value};
use uuid::Uuid;

// Don't return raw parse errors, identifiers or unrelated account fields.
#[derive(Debug, PartialEq, Eq)]
pub struct InvalidReport;

type Checked<T> = Result<T, InvalidReport>;

fn id(value: &Option<Identifier>, kind: Type) -> Checked<&str> {
    let v = value.as_ref().ok_or(InvalidReport)?;
    if v.r#type != Some(kind as i32) {
        return Err(InvalidReport);
    }
    v.name
        .as_deref()
        .filter(|s| !s.is_empty())
        .ok_or(InvalidReport)
}

fn uuid(s: &str) -> Checked<Uuid> {
    let u = Uuid::parse_str(s).map_err(|_| InvalidReport)?;
    if u.is_nil() || !u.to_string().eq_ignore_ascii_case(s) {
        return Err(InvalidReport);
    }
    Ok(u)
}

fn record_id(zone: &RecordZoneIdentifier, record: &Record, kind: &str) -> Checked<Uuid> {
    let ident = record.record_identifier.as_ref().ok_or(InvalidReport)?;
    if ident.zone_identifier.as_ref() != Some(zone)
        || record.r#type.as_ref().and_then(|t| t.name.as_deref()) != Some(kind)
        || record.share_id.is_some()
        || record.share_info.is_some()
        || record.stable_url.is_some()
    {
        return Err(InvalidReport);
    }
    uuid(id(&ident.value, Type::Record)?)
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Serial {
    #[serde(rename = "rawValue")]
    raw: String,
}

#[derive(Deserialize)]
#[serde(untagged)]
enum Element {
    // Match arrays first. Serde also accepts ["l"] as a one-field struct.
    State(Vec<Value>),
    Key(Serial),
}

fn serial(key: &Serial) -> Checked<String> {
    let raw = STANDARD.decode(&key.raw).map_err(|_| InvalidReport)?;
    if raw.is_empty() || raw.len() > 20 {
        return Err(InvalidReport);
    }
    let text = std::str::from_utf8(&raw).map_err(|_| InvalidReport)?;
    let value = text.trim_end_matches('\0');
    if value.is_empty() || !value.bytes().all(|b| b.is_ascii_alphanumeric()) {
        return Err(InvalidReport);
    }
    Ok(value.to_owned())
}

struct Part {
    state: &'static str,
    role: Option<i64>,
    link: Option<Uuid>,
}

// The iPhone uses an unkeyed value with optional fields omitted. Do not assign a
// role from the order of dictionary entries or from a short run of integers.
fn part(fields: &[Value]) -> Checked<Part> {
    let (tag, mut tail) = fields.split_first().ok_or(InvalidReport)?;
    let member = match tag.as_str() {
        Some("l") if tail.is_empty() => {
            return Ok(Part {
                state: "locked",
                role: None,
                link: None,
            })
        }
        Some("p") => {
            let (name, rest) = tail.split_first().ok_or(InvalidReport)?;
            tail = rest;
            Some(uuid(name.as_str().ok_or(InvalidReport)?)?)
        }
        Some("u") => None,
        _ => return Err(InvalidReport),
    };
    if let Some(Value::Object(address)) = tail.first() {
        if address.len() != 2
            || !address.get("data").is_some_and(Value::is_string)
            || !matches!(address.get("type").and_then(Value::as_i64), Some(0 | 1))
        {
            return Err(InvalidReport);
        }
        tail = &tail[1..];
    }
    if member.is_some() && tail.first().is_some_and(Value::is_string) {
        tail = &tail[1..]; // Opaque optional data is never exported.
    }
    let numbers = tail
        .iter()
        .map(Value::as_i64)
        .collect::<Option<Vec<_>>>()
        .ok_or(InvalidReport)?;
    let (role, transport) = match (member.is_some(), numbers.as_slice()) {
        (true, [epoch, role, transport]) if *epoch > 0 => (*role, *transport),
        (false, [role, transport]) => (*role, *transport),
        (true, [..]) if numbers.len() < 3 => {
            return Ok(Part {
                state: "unknown",
                role: None,
                link: None,
            })
        }
        (false, [..]) if numbers.len() < 2 => {
            return Ok(Part {
                state: "unpaired",
                role: None,
                link: None,
            })
        }
        _ => return Err(InvalidReport),
    };
    if !matches!((role, transport), (0 | 1, 0) | (2, 1)) {
        return Err(InvalidReport);
    }
    Ok(Part {
        state: if member.is_some() {
            "paired"
        } else {
            "unpaired"
        },
        role: Some(role),
        link: member,
    })
}

fn field<'a>(
    record: &'a Record,
    name: &str,
    ty: field::value::Type,
) -> Checked<Option<&'a field::Value>> {
    let mut matched = record
        .record_field
        .iter()
        .filter(|f| f.identifier.as_ref().and_then(|i| i.name.as_deref()) == Some(name));
    let Some(f) = matched.next() else {
        return Ok(None);
    };
    let value = f.value.as_ref().ok_or(InvalidReport)?;
    if matched.next().is_some()
        || value.is_encrypted == Some(true)
        || value.r#type != Some(ty as i32)
    {
        return Err(InvalidReport);
    }
    Ok(Some(value))
}

/// Read a selected group and its current members from an authorized client that
/// already exposes decoded fields as rustpush Record values. Only three named
/// fields are read. Pass the current private zone separately, never from a file.
/// The caller must resolve deletions and finish all pages before calling this.
pub fn from_owner_records(
    zone: &RecordZoneIdentifier,
    group: &Record,
    members: &[Record],
) -> Checked<String> {
    use field::value::Type::{BytesType, Int64Type, StringType};
    if members.len() > 3 {
        return Err(InvalidReport);
    }
    record_id(zone, group, "BeaconGroup")?;
    let map = field(group, "beaconMap", BytesType)?
        .and_then(|v| v.bytes_value.as_deref())
        .ok_or(InvalidReport)?;
    let enabled = match field(group, "isFMNEnabled", Int64Type)? {
        None => None,
        Some(v) => Some(match v.signed_value {
            Some(0) => false,
            Some(1) => true,
            _ => return Err(InvalidReport),
        }),
    };
    let mut records = std::collections::HashMap::new();
    for member in members {
        let id = record_id(zone, member, "MasterBeaconRecord")?;
        let backlink = field(member, "groupIdentifier", StringType)?
            .map(|v| v.string_value.as_deref().ok_or(InvalidReport))
            .transpose()?;
        if records.insert(id, (member, backlink)).is_some() {
            return Err(InvalidReport);
        }
    }
    let report = owner_report(zone, group, map, enabled, |id| records.remove(&id))?;
    if !records.is_empty() {
        return Err(InvalidReport);
    }
    Ok(report)
}

/// Call with one complete, current, private owner view. Supply the decoded
/// BeaconGroup.beaconMap and a lookup in that same view returning the matching
/// MasterBeaconRecord and its own decoded groupIdentifier. Never infer the
/// backlink from the group. None means missing, not "unpaired".
/// The caller controls provenance. Output contains serials and record IDs.
pub fn owner_report<'a>(
    zone: &RecordZoneIdentifier,
    group: &Record,
    beacon_map: &[u8],
    network_enabled: Option<bool>,
    mut lookup: impl FnMut(Uuid) -> Option<(&'a Record, Option<&'a str>)>,
) -> Checked<String> {
    if id(&zone.value, Type::RecordZone)? != "BeaconStore" {
        return Err(InvalidReport);
    }
    id(&zone.owner_identifier, Type::User)?;
    let group_id = record_id(zone, group, "BeaconGroup")?;
    report_json(
        zone,
        group_id,
        parse_map(group_id, beacon_map)?,
        network_enabled,
        |key| Ok(lookup(key).map(|(record, back)| (record, back.map(str::to_owned)))),
    )
}

fn parse_map(group_id: Uuid, beacon_map: &[u8]) -> Checked<Vec<(String, Part)>> {
    if beacon_map.len() > 8192 {
        return Err(InvalidReport);
    }
    let elements: Vec<Element> = serde_json::from_slice(beacon_map).map_err(|_| InvalidReport)?;
    if !matches!(elements.len(), 2 | 4 | 6) {
        return Err(InvalidReport);
    }

    let mut parts = Vec::new();
    for pair in elements.chunks_exact(2) {
        let [Element::Key(key), Element::State(raw)] = pair else {
            return Err(InvalidReport);
        };
        let serial = serial(key)?;
        let part = part(raw)?;
        if part.link == Some(group_id)
            || parts.iter().any(|(s, p): &(String, Part)| {
                *s == serial
                    || part.role.is_some() && p.role == part.role
                    || part.link.is_some() && p.link == part.link
            })
        {
            return Err(InvalidReport);
        }
        parts.push((serial, part));
    }
    Ok(parts)
}

fn report_json<'a>(
    zone: &RecordZoneIdentifier,
    group_id: Uuid,
    parts: Vec<(String, Part)>,
    network_enabled: Option<bool>,
    mut lookup: impl FnMut(Uuid) -> Checked<Option<(&'a Record, Option<String>)>>,
) -> Checked<String> {
    let mut entries = Vec::new();
    let mut members = Vec::new();
    for (serial, part) in parts {
        let mut row = json!({"serial": serial, "state": part.state});
        if let Some(role) = part.role {
            row["partId"] = json!(role);
        }
        if let Some(link) = part.link {
            row["member"] = json!(link.to_string());
            if let Some((owner, backlink)) = lookup(link)? {
                if record_id(zone, owner, "MasterBeaconRecord")? != link {
                    return Err(InvalidReport);
                }
                let mut member = json!({"recordName":link.to_string()});
                if let Some(back) = backlink {
                    member["groupIdentifier"] = json!(uuid(&back)?.to_string());
                }
                members.push(member);
            }
        }
        entries.push(row);
    }
    let mut group = json!({"recordName": group_id.to_string(), "beaconMap": entries});
    if let Some(enabled) = network_enabled {
        group["isFMNEnabled"] = json!(enabled);
    }
    Ok(json!({
        "format": "librepods.findmy.v1",
        "group": group,
        "members": members
    })
    .to_string())
}
