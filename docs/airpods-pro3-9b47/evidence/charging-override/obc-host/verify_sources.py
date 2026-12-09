#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the pinned public PowerUI/prox source audit; no network or device I/O."""
import argparse
import hashlib
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    spec = json.loads((Path(__file__).resolve().parent / "source-spec.json").read_text())
    checks = []

    def check(name, actual, expected):
        checks.append({"name": name, "passed": actual == expected,
                       "actual": actual, "expected": expected})

    for source in spec["sources"]:
        content = (args.source_dir / source["file"]).read_bytes()
        check(source["file"] + " byte count", len(content), source["bytes"])
        check(source["file"] + " SHA-256", hashlib.sha256(content).hexdigest(), source["sha256"])
        blob = hashlib.sha1(b"blob " + str(len(content)).encode() + b"\0" + content).hexdigest()
        check(source["file"] + " immutable Git blob", blob, source["git_blob_sha1"])
        lines = content.decode("utf-8").splitlines()
        for region in source["regions"]:
            part = ("\n".join(lines[region["first_line"] - 1:region["last_line"]]) + "\n").encode()
            check(region["label"], hashlib.sha256(part).hexdigest(), region["sha256"])
    report = {"schema": 1, "passed": all(c["passed"] for c in checks),
              "check_count": len(checks), "scope": spec["scope"],
              "device_requests_sent": 0, "checks": checks}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({key: report[key] for key in ("passed", "check_count", "device_requests_sent")}))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
