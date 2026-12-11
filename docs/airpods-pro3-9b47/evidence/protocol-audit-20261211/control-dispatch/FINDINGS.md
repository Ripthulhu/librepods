# Host control names do not establish local 9B47 implementation

The host/app control catalog and the AirPods Pro 3 / 9B47 RKOF control
callback have different scopes. This correction identifies return paths in
one installed callback; it does not claim that an identifier is unsupported
by every device, another processor, or an upstream forwarding path.

## Exact dispatcher

RKOF `0x9640c` accepts a normalized control record. It logs the control ID and
full value, reads ID at record `+6`, subtracts one, compares the index against
`0x41`, then dispatches through the halfword table at `0x9643c`. The table
therefore has **66 entries, for IDs `0x01` through `0x42`**, not a maximum ID
of `0x41`. Each target is `0x9643c + 2 × table[ID - 1]`.

| Host/app catalog identifier | Local 9B47 callback result |
| --- | --- |
| `0x1e` Auto Answer | Direct return path |
| `0x27` Software Mute | Direct return path |
| `0x38` PPE Cap Level | Direct return path |
| `0x3f` Uplink EQ Source | Direct return path |
| `0x40` In Case Tone Volume | Direct return path |
| `0x41` Disable Button Input | Direct return path |
| `0x42` Extended Hold and Release | Common context gate, then return without an identifier-specific setter |

For the first six rows, the first table directly selects `0x97050`. That
address restores the stack, branches to `0x1cc8d4`, and pops the saved registers
and return address. It is not a hidden handler for the catalog name.

ID `0x42` selects `0x964c0`. A nonzero common-gate result exits immediately.
Otherwise the second table's range check excludes this ID and the final
comparisons at `0x96578–0x96586` accept only IDs `1`, `0x34`, and `0x39`.
ID `0x42` reaches the same epilogue. Its mere presence within the first table's
range does not establish an extended-hold implementation.

The table also returns directly for unnamed/catalog-unknown IDs; the verifier
reports those without assigning semantics. It checks the complete table,
the common branch conditions, and the actual epilogue from pinned bytes.

## Protocol consequence

Retain catalog identifiers for interoperability and research, but distinguish
them from demonstrated receivers and values. In particular, the name
`DisableButtonInput` is not evidence that `0x41` provides another working
stem-suppression mechanism on these buds. The separately traced `0x05` and
`0x39` consumers remain the evidence for classified-gesture delegation.

Do not infer success from the absence of an error or use these return paths
to invent a capability bitmap. This analysis does not prove a wire
acknowledgement policy, a response format, or the absence of all other paths.

## Reproduce

```sh
python3 verify_control_dispatch.py --rkof /path/to/rkof.bin --out verification.json
```

The verifier uses Python's standard library. The source is the 2,546,848-byte
RKOF image with SHA-256
`576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd`.
`proof-spec.json` pins bounded regions; `bounded-proof.txt` shows code and
table data separately. Addresses are raw file offsets. There is no firmware
execution, device request, or new physical observation in this proof.
