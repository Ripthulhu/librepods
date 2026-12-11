# 9B47 tracker setup-selector evidence

This package is separate from the MTIC mode-source evidence. It identifies
the producer of the raw cap-profile selector in `HeadsetLRSClientManager`
and binds its two supplied values to the callback's PLL/ASRC log labels.
Read `FINDINGS.md` for exact addresses and scope.

## Reproduce

Supply the original earbud RKOF privately; expected size 2,546,848 bytes and
SHA-256 `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd`.

```bash
python3 verify_selector_source.py --rkof /private/path/rkof.bin --out source-checks.json
python3 replay_selector.py --rkof /private/path/rkof.bin --out replay-results.json
python3 make_bounded_proof.py --rkof /private/path/rkof.bin --out bounded-proof.txt
```

The source verifier uses Python's standard library. The replay requires
Unicorn 2.x; this pass used 2.1.4. The optional readable-proof generator
requires Capstone; this pass used module version 5.0.7. The emulation CPU
profile is an execution choice, not a physical CPU identification.

`proof-spec.json` pins bounded regions, selected instruction/table bytes,
literal bindings and source strings. Jump-table entries and literal data
are explicitly separated from executable instructions in the readable proof.
`source-checks.json` and `replay-results.json` are the recorded successful
results. No complete firmware or live telemetry is included.

The replay starts at explicitly selected callback branches and uses a
controlled graph lookup. It stops before the setup method runs. It is not
a complete callback, queue, graph, audio or physical clock simulation.

The separate companion tracker-limit package verifies the dynamic record
construction and downstream clamps. The PLL/ASRC profile selector must not
be substituted for ReceiveBuffer or Game Mode.
