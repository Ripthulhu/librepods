#!/usr/bin/env python3
"""Verify publication integrity and optionally rerun all four source receipts."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verify_manifest(path, exact=False):
    spec = json.loads(path.read_text())
    listed = set()
    for row in spec["files"]:
        relative = Path(row["path"])
        require(not relative.is_absolute() and ".." not in relative.parts, "Invalid manifest path")
        require(row["path"] not in listed, "Duplicate manifest entry")
        listed.add(row["path"])
        data = (path.parent / relative).read_bytes()
        length = row.get("bytes", row.get("size"))
        require(isinstance(length, int) and len(data) == length, "Length mismatch: " + row["path"])
        require(hashlib.sha256(data).hexdigest() == row["sha256"], "Hash mismatch: " + row["path"])
    if exact:
        actual = {p.relative_to(path.parent).as_posix() for p in path.parent.rglob("*") if p.is_file()}
        require(actual == listed | {path.name}, "Publication file set differs from manifest")
    return len(listed)


def main():
    require(__debug__, "Run without -O or PYTHONOPTIMIZE")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rkof", type=Path)
    parser.add_argument("--ios-bluetoothd", type=Path)
    parser.add_argument("--repo", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.out and args.out.resolve().is_relative_to(HERE):
        parser.error("--out must be outside this evidence directory")
    root_count = verify_manifest(HERE / "MANIFEST.json", exact=True)
    nested = sorted(p for p in HERE.rglob("MANIFEST.json") if p.parent != HERE)
    for path in nested:
        verify_manifest(path, exact=True)

    with tempfile.TemporaryDirectory(prefix="airpods-implementation-check-") as temporary:
        output = args.out or Path(temporary)
        output.mkdir(parents=True, exist_ok=True)
        results = []
        jobs = [
            ("gestures", ("rkof", "repo"), "verify_gestures.py", "--receipt"),
            ("camera", ("ios_bluetoothd", "repo"), "verify_camera.py", "--out"),
            ("case", ("rkof", "ios_bluetoothd", "repo"), "verify_case.py", "--out"),
            ("reliability", ("repo",), "verify-source.py", "--out"),
        ]
        for group, required, script, out_flag in jobs:
            missing = [name for name in required if getattr(args, name) is None]
            if missing:
                results.append({"group": group, "ran": False, "missing_inputs": missing})
                continue
            directory = output / group
            directory.mkdir(parents=True, exist_ok=True)
            receipt = directory / "verification.json"
            cmd = [sys.executable, "-B", str(HERE / group / script)]
            for name in required:
                flag = "--bluetoothd" if group == "camera" and name == "ios_bluetoothd" else "--" + name.replace("_", "-")
                cmd.extend([flag, str(getattr(args, name).resolve())])
            cmd.extend([out_flag, str(receipt if group in ("gestures", "reliability") else directory)])
            completed = subprocess.run(cmd, check=False, capture_output=True, text=True)
            require(completed.returncode == 0, group + " verifier failed:\n" + completed.stdout + completed.stderr)
            observed = json.loads(receipt.read_text())
            expected = json.loads((HERE / group / "verification.json").read_text())
            require(observed == expected, group + " receipt differs from published result")
            results.append({"group": group, "ran": True, "receipt_matches": True})
        summary = {"package_integrity_passed": True, "payload_files": root_count,
                   "nested_manifests": len(nested), "source_checks": results,
                   "all_source_checks_run": all(item["ran"] for item in results),
                   "all_run_checks_passed": True, "app_or_firmware_executed": False,
                   "device_requests_sent": 0}
        encoded = json.dumps(summary, indent=2) + "\n"
        if args.out:
            (output / "verification-summary.json").write_text(encoded)
        print(encoded, end="")


if __name__ == "__main__":
    main()
