# ST5 retires matched application audio contexts before notification

AirPods Pro 3 / **9B47**, **12 December 2026**. This follows the
[Bluetooth completion and selected ST5 consumers](../../audio-start-targets-20261212/bt-completion/FINDINGS.md)
package. The new artifacts execute the two lower API bodies and application
receiver that the preceding package treated as recording boundaries.

## Result and boundary

**The selected ST5 lower calls clear the matched application's audio state and
stream identifier before forwarding its completion notification.** Clearing
requires lower API readiness and a matching stream-ID lookup. The later receiver
queues **policy message `0x10c`**, preserving the original ID captured by the
audio-manager callback. This notification still occurs in selected controls
where readiness or ID mismatch prevented clearing.

Two fixtures extend the original last-Bluetooth/other-LP teardown, including its
failed tracker cancellation. In the failed-cancellation fixture, application
fields clear while the checked lower tracker remains `updt`, with its PI integral
and counter retained. Application
retirement therefore does not establish a lower tracker reset. The queued policy
message and production analytics consumer remain unexecuted boundaries.

## Evidence identity

Private `rkof.bin`: **2,546,848 bytes**, SHA-256
`576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd`.
Code/table addresses are image offsets; supplied RAM objects are identified.
The full image is excluded.

Source verification passes with **356 bounded regions / 11,712 bytes**, **87
words**, **18 instruction anchors**, **502 direct branches** and **2,290 covered
executed firmware instructions**. Independent table decoding checks reason-1
destinations, ST5 app events, receiver dispatch and selected analytics codes.
**Eight replay fixtures pass.** Four prerequisite scripts are hash-checked before
their declarations are loaded; their old fixture suites are not counted again.

## 1. Actual lower API bodies clear precise, gated fields

The installed ST5 listener queues `0x10ed00`, retaining stream type, event and ID.
For selected stream ID `0x55aa`, its original callback executes:

| Class | Actual lower call | Reason-1 branch | Later app event |
| --- | --- | --- | ---: |
| A2DP, type `2` | `0x789f4(0x55aa, 1, 0, 0)` | `0x78a70` | `5` |
| HFP, type `1` | `0x7d4ec(0x55aa, 1, 0, 0)` | `0x7d556` | `9` |

Entry hooks record arguments without substituting a return. Supplied single-node
application lists and sentinel-filled contexts feed the original lookup and
selected reason dispatch.

| Class | Matching-ID field | State cleared | Identifier cleared |
| --- | --- | --- | --- |
| A2DP | Context `u16 +0x60` | Byte `+0x5e` | Halfword `+0x60` |
| HFP | Context `u16 +0x1c` | Byte `+0x1a` | Entire word `+0x1c` |

HFP's supplied word starts as `0xa5a555aa`, proving that the store clears its
upper half too. Complete supplied **112-byte A2DP** and **48-byte HFP** ranges are
compared before/after. Matched, ready cases change only the listed fields within
the selected range; the other class's monitored context is unchanged. Mismatch
and lower-not-ready controls preserve both monitored ranges. These observations
do not establish a global absence of other changes or transient writes.

The usual supplied audio-state byte is `4`; an A2DP control supplies `2` and
still observes the same reason-1 clearing. These are selected synthetic states,
not a reconstruction of a live connection or coverage of every API reason.

## 2. Notification preserves the original identifier

Actual receiver **`0x8f988`** runs after the lower API. Its event still carries
`0x55aa`, and its recorded context snapshot already reflects the clearing for
matched, ready cases. It does not reconstruct the ID from the cleared field.

The receiver switch selects `0x8fa76` for app event `5` and `0x8fa8e` for `9`, then
allocates a 16-byte message for the policy manager published through RAM
`0x201148d4 +0x38`:

| Checked field | A2DP event `5` | HFP event `9` |
| --- | --- | --- |
| Message ID | `0x10c` | `0x10c` |
| Halfword `+0x0c`, link type | `0` | `1` |
| Halfword `+0x0e`, stream ID | `0x55aa` | `0x55aa` |

Construction and queuing execute, but **the policy message is not delivered**.
Its internal manager namespace is distinct from AACP controls and START request
`0x116`. Mismatch and lower-not-ready controls still queue this notification
because later readiness is independently enabled. Notification alone would not
prove that the lower API found and cleared its context.

The receiver also reaches a recorded analytics interface with a 16-byte record,
namespace `0x4158`. Selected code-table entries are `0x20` for app `5` and `0x22`
for app `9`. The supplied interface returns zero; this does not establish actual
export, MTIC transport or the production consumer's effects. Application, policy
and analytics records contain synthetic residual bytes outside checked fields;
their opaque raw bytes are not canonical wire formats or fully decoded payloads.

## 3. Connected and isolated fixtures

| Fixture | Required new result |
| --- | --- |
| A2DP successful cancellation, last BT/another LP client | Original continuation reaches ST5; matched fields clear; policy message queued |
| A2DP failed cancellation, last BT/another LP client | Same retirement/notification while checked lower tracker remains updating |
| A2DP supplied audio state `2` | Selected reason-1 path still clears fields |
| A2DP ID mismatch | Context preserved, later app/policy notification still occurs |
| A2DP lower API not ready | Context preserved, independent later notification still occurs |
| HFP selected ST5 | Clears state byte and full stream word; link type `1` and original ID queued |
| HFP ID mismatch | Context preserved, later notification still occurs |
| HFP lower API not ready | Context preserved, later notification still occurs |

Only the first two execute the connected A2DP teardown sequence. Other A2DP/HFP
controls publish selected ST5 directly through the real broker and do not
establish another complete lifecycle. Each case compares its baseline checked
tracker snapshot with the final snapshot. Connected fixtures capture that baseline
after the lower cancellation; isolated fixtures capture it before publishing ST5.
In the connected failure case it remains `updt`, integral `125.25`, counter `19`,
history index `5`, scaled residual `-17.5`, preserved reference words and zero
request words. The 72-byte metrics cache is also unchanged. These observations
end before policy delivery and the production analytics interface.

## Controls and exclusions

Application objects/lists, context bytes, readiness, broker subscribers and
bindings are supplied. Message allocation, registry lookup and explicitly listed
entry points are controlled. In particular, this package does not independently
establish the exact semantics of new controlled entries `0x418ac`, `0x41990` and
`0xdf86c`; their bodies are not included or executed. Matched API bodies, field
stores, the app receiver, mappings and queue construction execute. Inherited
hardware and clock/subscriber boundaries remain as previously documented.

There is no full boot, new host reset opcode, completed policy/link teardown,
physical PLL/audio observation, actual analytics export or established cause of
the reported playback glitch.

## Reproduction

Use Python, Capstone for verification and Unicorn for execution, without `-O` or
`-OO`. Dependencies resolve in the repository evidence tree; `--evidence-root`
can provide that directory explicitly.

```sh
python verify_source.py --rkof /path/to/rkof.bin \
  --out /tmp/st5-source.json --proof /tmp/st5-proof.txt
python replay_st5_effects.py --rkof /path/to/rkof.bin \
  --out /tmp/st5-replay.json
```

Publication allowlist: `FINDINGS.md`, `proof-spec.json`, `bounded-proof.txt`,
`verify_source.py`, `verification.json`, `replay_st5_effects.py`,
`replay-results.json`. The preparation helper is excluded.
