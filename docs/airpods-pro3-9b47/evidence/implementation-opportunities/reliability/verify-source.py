#!/usr/bin/env python3
"""Read-only source/excerpt identity check; does not execute Kotlin or firmware."""
import argparse
import hashlib
import json
from pathlib import Path


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    here = Path(__file__).resolve().parent
    spec = json.loads((here / "source-spec.json").read_text())
    chunks = []
    results = []
    for item in spec["files"]:
        data = (args.repo / item["path"]).read_bytes()
        if len(data) != item["bytes"] or sha256(data) != item["sha256"]:
            raise SystemExit("Source identity mismatch: " + item["path"])
        lines = data.decode("utf-8").splitlines(keepends=True)
        for start, end in item["ranges"]:
            if not (1 <= start <= end <= len(lines)):
                raise SystemExit("Invalid excerpt range: " + item["path"])
            chunks.append(f"### {item['path']}:{start}-{end}\n")
            chunks.extend(f"{n:4d} | {lines[n-1]}" for n in range(start, end + 1))
            chunks.append("\n")
        results.append({"path": item["path"], "sha256": item["sha256"], "ranges": len(item["ranges"]), "matched": True})
    excerpts = "".join(chunks).encode()
    if excerpts != (here / "source-excerpts.txt").read_bytes():
        raise SystemExit("Published source excerpts differ")
    receipt = {"kind": "static-source-identity", "source_revision": spec["source_revision"], "files": results,
               "source_excerpts_sha256": sha256(excerpts), "all_checks_passed": True,
               "executes_app_or_firmware": False, "runtime_reproduction": False}
    result = json.dumps(receipt, indent=2) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(result)
    else:
        print(result, end="")


if __name__ == "__main__":
    main()
