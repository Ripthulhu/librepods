# Temporary charging override evidence

This follow-up closes the original timestamp and host-writer gaps and connects
the temporary DEOC window to the actual case charge-target routine. The
[protocol reference](../../charging-override.md) explains the intended
Charge to Full Now behavior and the remaining physical-device test.

| Evidence | Contents |
| --- | --- |
| [Host](host/FINDINGS.md) | Public iOS 26.1 inner writer and lifecycle, pinned iOS 27.0.1 Unix clock and 0x59/0x17 transport, source identities and verifier |
| [Clock](clock/FINDINGS.md) | Exact 9B47 time synchronization, UTC comparison, validation order, whole-hour rounding and rejected-command side effect; actual instruction replay |
| [OBC host request](obc-host/FINDINGS.md) | PowerUI temporary state, version selection and the distinction between clearing a prediction and changing a permanent preference |
| [OBC firmware](obc/FINDINGS.md) | Installed 9B47 prefix-1 callback, zero-token clearing, unsupported prefix-2 behavior and bounded execution |
| [Charge policy](policy/FINDINGS.md) | Actual 80-to-100 target contrasts, preference preservation, peer records, autonomous consumer, expiry and constructed per-key cancellation |
| [Calendar capture](capture/FINDINGS.md) | Independent observed Unix timestamp in the pinned Mac trace; no 0x59 command was present |
| [Offline experiment planner](offline_plan.py) | Validated packet encoding only; no Bluetooth or network code |

The proprietary firmware and host binaries, full public decompilations and
the original capture are not redistributed. Source hashes, exact regions and
explicit emulator hooks keep the conclusions reproducible. A Git blob match
establishes the identity of a public decompilation, not its complete correctness.

The replays run unmodified selected instructions, with bounded stand-ins for
hardware clocks, logs, persistent-store interfaces, schedulers and transport.
They are stronger than a separately rewritten policy model but do not emulate
the complete device or establish actual charging current. No commands were
sent to AirPods.

## Reproduction

Each lane documents its exact command-line arguments and private source inputs.
The binary replay/extraction scripts use Python **Capstone 5.0.7** and
**Unicorn 2.1.4**. Host, public-source, capture and packet-plan checks use the
Python standard library. The capture check reuses the repository's existing
USB/ACL/L2CAP decoder.

Run the packet planner's offline check without any private inputs:

```bash
python3 offline_plan.py --self-test
```

`MANIFEST.json` records the SHA-256 and size of each published evidence file.
