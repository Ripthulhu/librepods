#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check this public evidence bundle's file hashes; no private image required."""
import hashlib
import json
from pathlib import Path


def main():
    root = Path(__file__).resolve().parent
    manifest = json.loads((root / 'manifest.json').read_text())
    for item in manifest['files']:
        path = (root / item['path']).resolve()
        assert path.is_relative_to(root), item['path']
        data = path.read_bytes()
        assert len(data) == item['bytes'], item['path']
        assert hashlib.sha256(data).hexdigest() == item['sha256'], item['path']
    print(json.dumps({'status': 'pass', 'files_checked': len(manifest['files']),
                      'scope': 'published file integrity, not a new firmware or hardware check'}))


if __name__ == '__main__':
    main()
