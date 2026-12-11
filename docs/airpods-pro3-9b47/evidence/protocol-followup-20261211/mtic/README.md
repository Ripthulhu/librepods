# 9B47 MTIC mode-source evidence

Read `FINDINGS.md` for conclusions, exact addresses and preserved limitations.
This package adds source-backed ULLA/ULLA Lite receiver identities and an
installed producer of the sequence mode consumed by the MTIC collector.

## Files

- `proof-spec.json`: full-image pin, bounded-region hashes, instruction/table
  anchors, literal bindings and source filenames.
- `bounded-proof.txt`: readable bounded disassembly. Embedded jump tables,
  literal words, vtable words and strings are labeled as data.
- `verify_mode_source.py` / `source-checks.json`: standard-library source
  checks and the successful output from this pass.
- `replay_mode_request.py` / `replay-results.json`: actual-instruction replay
  of the callback/getter and a separately entered setter-copy block, with
  controlled external boundaries and synthetic words.
- `make_bounded_proof.py`: optional Capstone presentation reproducer.
- `tracker-selector/`: a separate follow-up package for the PLL/ASRC setup
  selector. It does not extend the MTIC provenance claims.

No complete firmware or live telemetry is included. Supply the original
9B47 earbud `rkof.bin` privately. Expected length is 2,546,848 bytes and
SHA-256 is `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd`.

## Reproduce

From this directory, using an environment with Python 3 and Unicorn 2.x:

```bash
python3 verify_mode_source.py --rkof /private/path/rkof.bin --out source-checks.json
python3 replay_mode_request.py --rkof /private/path/rkof.bin --out replay-results.json
```

The recorded execution used Unicorn 2.1.4. The standard-library source check
requires no installed disassembler or emulator. To regenerate the readable
proof with Capstone:

```bash
python3 make_bounded_proof.py --rkof /private/path/rkof.bin --out bounded-proof.txt
```

The recorded presentation used Capstone module version 5.0.7. Source checks
and actual-instruction replay are the verification results; disassembly is
a readable presentation of the pinned bytes.

The replay's stops and stubs are part of its documented scope. In particular,
it does not execute full graph application or prove physical audio/MTIC
delivery. Do not remove those qualifications when interpreting its output.
