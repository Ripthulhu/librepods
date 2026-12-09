#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Encode a bounded 9B47 charging-override experiment, entirely offline.

This program has no Bluetooth or network code. The resulting packets describe
a candidate device trial; successful local encoding does not confirm accessory
acceptance, charging current, a 100% reading, or a single-charge lifecycle.
"""
import argparse
import calendar
from datetime import datetime, timezone
import json
import struct

FIRMWARE_SHA256 = "576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd"
HEADER = bytes.fromhex("04 00 04 00")
MAX_SECONDS = 0xFFFFFFFF


def build_plan(at, hours):
    if at.tzinfo is None or at.utcoffset() is None:
        raise ValueError("An explicit timezone is required")
    if type(hours) is not int or not 1 <= hours <= 24:
        raise ValueError("This experiment permits integral durations from 1 to 24 hours")
    now = at.astimezone(timezone.utc)
    start = calendar.timegm(now.utctimetuple())
    end = start + hours * 3600
    if not 0 < start <= end <= MAX_SECONDS:
        raise ValueError("The synchronized firmware comparison clock must remain within nonzero u32 seconds")

    # Keep numeric and textual time in UTC, matching LibrePods' existing writer.
    text = now.strftime("%Y-%m-%dT%H:%M:%S+00:00").encode("ascii")
    clock = HEADER + struct.pack("<HIIH", 0x1B, start, now.microsecond, len(text)) + text

    # 9B47 accepts prefix 1 and a little-endian u64 duration in milliseconds.
    # Zero removes the current OBC token. It is not the newer prefix-2 state API.
    clear_body = b"\x01" + struct.pack("<Q", 0)
    obc = HEADER + struct.pack("<HIH", 0x17, 0x00020000, len(clear_body)) + clear_body

    # Whole hours avoid the firmware's division/truncation and u16 wrap behavior.
    window_body = b"\x01" + struct.pack("<QQ", start, end)
    window = HEADER + struct.pack("<HH", 0x59, len(window_body)) + window_body

    def row(name, frame):
        return {"operation": name, "bytes": len(frame), "hex": frame.hex(" ")}

    return {
        "schema": 1,
        "scope": "Offline candidate experiment for AirPods Pro 3 / 9B47; not hardware validated",
        "firmware_sha256": FIRMWARE_SHA256,
        "start_unix_seconds": start,
        "end_unix_seconds": end,
        "window_hours": hours,
        "start_utc": datetime.fromtimestamp(start, timezone.utc).isoformat(),
        "end_utc": datetime.fromtimestamp(end, timezone.utc).isoformat(),
        "ordinary_charge_limit_0x3b_changed": False,
        "device_requests_sent": 0,
        "trial_preconditions": [
            "The identified target is AirPods Pro 3 running the investigated 9B47 firmware.",
            "The ordinary 0x3B charge-limit preference is already enabled.",
            "Use a fresh control session and the modern u32 custom-message selector envelope.",
            "Regenerate the timestamped plan at the actual trial time; do not replay this example later.",
        ],
        "candidate_order": [row("synchronize_calendar_clock", clock),
                            row("clear_current_obc_prediction", obc),
                            row("set_temporary_deoc_window", window)],
        "limitations": [
            "A socket write is not a device acknowledgment.",
            "The DEOC exception ends by time; full charge or undocking is not its proven expiry condition.",
            "A later host OBC prediction can replace the cleared token.",
            "OBC clear alone does not call the immediate policy refresh; the final DEOC request is intended to schedule reevaluation.",
            "The 1-to-24-hour range is a conservative experiment policy, not the firmware's acceptance range.",
        ],
    }


def self_test():
    at = datetime.fromisoformat("2026-12-05T10:41:31.461338+01:00")
    plan = build_plan(at, 4)
    rows = [bytes.fromhex(row["hex"]) for row in plan["candidate_order"]]
    # Numeric seconds and microseconds reproduce the independent Tahoe capture.
    assert rows[0][6:14] == bytes.fromhex("4b dc 13 6b 1a 0a 07 00")
    assert rows[1] == bytes.fromhex("04 00 04 00 17 00 00 00 02 00 09 00 01 00 00 00 00 00 00 00 00")
    assert len(rows[2]) == 25 and rows[2][:9] == bytes.fromhex("04 00 04 00 59 00 11 00 01")
    start, end = struct.unpack_from("<QQ", rows[2], 9)
    assert start == 1796463691 and end - start == 14400
    assert build_plan(at.astimezone(timezone.utc), 4)["candidate_order"] == plan["candidate_order"]
    assert all(struct.unpack_from("<H", frame, 4)[0] != 0x09 for frame in rows)
    assert plan["device_requests_sent"] == 0 and not plan["ordinary_charge_limit_0x3b_changed"]

    invalid = [
        (at.replace(tzinfo=None), 4), (at, 0), (at, 25), (at, 1.5), (at, True),
        (datetime(1970, 1, 1, tzinfo=timezone.utc), 1),
        (datetime.fromtimestamp(MAX_SECONDS, timezone.utc), 1),
    ]
    for bad_at, bad_hours in invalid:
        try:
            build_plan(bad_at, bad_hours)
        except ValueError:
            pass
        else:
            raise AssertionError((bad_at, bad_hours))
    return {"passed": True, "invalid_inputs_rejected": len(invalid), "device_requests_sent": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--at", help="Explicit timestamp including timezone; no implicit current time")
    parser.add_argument("--hours", type=int, help="Integral experimental window, 1 to 24 hours")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        result = self_test()
    else:
        if args.at is None or args.hours is None:
            parser.error("--at and --hours are required")
        try:
            result = build_plan(datetime.fromisoformat(args.at.replace("Z", "+00:00")), args.hours)
        except ValueError as exc:
            parser.error(str(exc))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
