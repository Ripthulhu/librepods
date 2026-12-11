# Reproduce the tracker-limit evidence

Read [FINDINGS.md](FINDINGS.md) for conclusions and boundaries. The full firmware
is deliberately excluded. Supply the exact private 9B47 RKOF member whose hash
appears in [proof-spec.json](proof-spec.json).

With Python 3 and the standard library:

```sh
python3 verify_tracker_source.py --rkof /path/to/rkof.bin
```

With Unicorn 2.1.4 available to Python:

```sh
python3 replay_tracker_limits.py --rkof /path/to/rkof.bin
```

Both commands accept `--out /path/to/result.json`. The checked-in
[source-checks.json](source-checks.json) and [replay-results.json](replay-results.json)
were produced by these commands. The replay uses a Cortex-A15 execution profile
to run Thumb/VFP instructions; this is not identification of the physical CPU.
Hardware and state-machine substitutions are listed per case.

[bounded-proof.txt](bounded-proof.txt) separates decoded instructions from
literal/data words. Source verification checks every published region against
the pinned input; the hash identifies the analyzed file and does not verify its
Apple signature. All tools operate offline and send no device requests.
