#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify pinned source/doc identities for the Android protocol contract audit.

Reads committed Git objects only. No app, firmware, network or device execution.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
COMMIT = 'f47e29a6283a8ad4eaa123afb7b27d2ce0f14cd6'


def require(value, label):
    if not value:
        raise AssertionError(label)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', required=True, type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    index = json.loads((HERE / 'source-index.json').read_text())
    require(index['commit'] == COMMIT, 'Pinned commit')

    def git(*words):
        return subprocess.check_output(['git', '-C', str(args.repo), *words])

    require(git('rev-parse', '--verify', COMMIT + '^{commit}').decode().strip() == COMMIT,
            'Commit exists')
    rendered = []
    excerpt_count = line_count = byte_count = 0
    for row in index['files']:
        path = row['path']
        data = git('show', COMMIT + ':' + path)
        blob = git('rev-parse', COMMIT + ':' + path).decode().strip()
        require(blob == row['git_blob'], path + ' Git identity')
        require(len(data) == row['bytes'] and hashlib.sha256(data).hexdigest() == row['sha256'],
                path + ' SHA-256 identity')
        lines = data.decode().splitlines(keepends=True)
        for excerpt in row['excerpts']:
            start, end = excerpt['start_line'], excerpt['end_line']
            require(1 <= start <= end <= len(lines), path + ' line range')
            selected = ''.join(lines[start - 1:end]).encode()
            require(len(selected) == excerpt['bytes'] and
                    hashlib.sha256(selected).hexdigest() == excerpt['sha256'], path + ' excerpt')
            rendered.append(f'FILE {path}\nCOMMIT {COMMIT}\nLINES {start}-{end}\n' +
                            ''.join(f'{i:5d}|{line.rstrip()}\n' for i, line in enumerate(lines[start - 1:end], start)) + '\n')
            excerpt_count += 1
            line_count += end - start + 1
            byte_count += len(selected)
    proof = (''.join(rendered).rstrip() + '\n').encode()
    require(proof == (HERE / 'source-excerpts.txt').read_bytes(), 'Rendered source excerpts')
    require(hashlib.sha256(proof).hexdigest() == index['source_excerpts_sha256'], 'Excerpt file hash')
    receipt = {'result': 'PASS', 'commit': COMMIT, 'source_files': len(index['files']),
               'excerpts': excerpt_count, 'selected_lines': line_count, 'selected_bytes': byte_count,
               'source_excerpts_sha256': index['source_excerpts_sha256'],
               'executed_firmware_fixtures': 0, 'app_runtime_tests': 0}
    text = json.dumps(receipt, indent=2) + '\n'
    if args.out:
        args.out.write_text(text)
    print(text, end='')


if __name__ == '__main__':
    main()
