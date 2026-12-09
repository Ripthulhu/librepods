#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify one observed clock message; no charging override was in this capture."""
import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import struct


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--decoder", type=Path, help="Optional path to the existing pinned USB/ACL decoder")
    args = parser.parse_args()
    decoder = args.decoder or (Path(__file__).resolve().parents[2] / "audio-transport/capture/verify_capture.py")
    spec = importlib.util.spec_from_file_location("pinned_capture", decoder)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    raw = args.capture.read_bytes()
    assert len(raw) == module.BYTES and hashlib.sha256(raw).hexdigest() == module.SHA256
    # Also verify the actual PSM/CID negotiation and the rest of the pinned trace.
    module.summarize(raw)
    rows = []
    for first, last, direction, cid, body in module.l2cap(raw):
        if cid != (0x080A if direction == "in" else 0x0E0A):
            continue
        if not body.startswith(bytes.fromhex("04 00 04 00")):
            continue
        opcode = struct.unpack_from("<H", body, 4)[0]
        if opcode not in (0x1B, 0x59):
            continue
        row = {"frame": first, "end_frame": last, "direction": direction,
               "opcode": hex(opcode), "bytes": len(body)}
        if opcode == 0x1B:
            seconds, micros, length = struct.unpack_from("<IIH", body, 6)
            assert len(body) == 16 + length
            calendar_text = body[16:].decode("ascii")
            assert datetime.fromisoformat(calendar_text).timestamp() == seconds
            row.update(seconds=seconds, microseconds=micros, text=calendar_text,
                       unix_utc=datetime.fromtimestamp(seconds, timezone.utc).isoformat())
        rows.append(row)
    assert len(rows) == 1 and rows[0]["frame"] == 2926
    assert rows[0]["direction"] == "out" and rows[0]["opcode"] == "0x1b"
    assert rows[0]["seconds"] == 1796463691 and rows[0]["microseconds"] == 461338
    result = {"capture_sha256": module.SHA256, "capture_bytes": len(raw),
              "selected_messages": rows, "opcode_59_count": 0,
              "scope": "One observed Mac calendar sync; this session did not exercise a charging override.",
              "device_requests_sent": 0, "passed": True}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"passed": True, "clock_frame": 2926, "opcode_59_count": 0}))


if __name__ == "__main__":
    main()
