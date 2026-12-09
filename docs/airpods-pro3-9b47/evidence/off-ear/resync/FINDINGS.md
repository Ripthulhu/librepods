# Natural APRelay resynchronization: bounded follow-up

Research date: 2026-12-09. Firmware: AirPods Pro 3 / 9B47.
Read-only firmware follow-up on the cleanup blocker for ordinary off-ear stem
controls. No device commands, runtime override, firmware patch or app edit was
performed. This is static evidence, not an implemented control contract.

## Result

**No proven host-accessible action that requests a fresh natural APRelay event
was established in this bounded pass.** This is not a claim that none exists.
The receiving side and cached wear getter are now traced more precisely; the
upstream natural-event publisher and a host-triggerable reassertion remain
unresolved. C0 clear still cannot be called a complete restoration procedure.

The companion verifier passes 13 instruction anchors, 13 bounded regions,
RTPF dispatch/service bindings and RKOF getter/vtable/table bindings. It uses
the same pinned rtpf.bin and rkof.bin as the published off-ear evidence. This
pass is static verification, not a new native replay or hardware test.

## 1. Registering a listener does not request current state

The known Neo registration path uses RTPF 0x1660c. That routine validates the
service index and callback, allocates a 12-byte listener node, and stores the
callback/context/next pointers at 0x1662c–0x1663e. It links the node into the
selected service's listener list and returns success. The bounded function
does not call the listener, read a saved event, or request an upstream event.

The worker at 0x16480 consumes each service queue, then calls the registered
listeners at 0x164d2–0x164dc with each queued payload. This establishes queue
fan-out, not a current-state replay facility. Pending queued events could still
arrive after a C0 change; this does not guarantee a current natural state or
provide a host-facing resynchronization operation.

## 2. A concrete APRelay receiver accepts caller-supplied events

RTPF command dispatcher 0x15900 reads the command-body selector from packet+8.
Selector 0x81 maps through the table at 0x15988 to handler 0x15a28. This is an
**internal RTPF command-body selector**; it is not established here as an
ordinary AACP opcode or a host WX feature ID.

That handler:

- Requires packet byte 0 to equal 0x80, via helper 0x2f1ec.
- Requires a body length of 10 at 0x15a30–0x15a36.
- Copies those supplied 10 bytes from packet+8 at 0x15a3a–0x15a3e.
- Reads the supplied u32 family/type at body+2, accepting 0–7.
- Applies a dynamic type-filter list; allowed messages reach 0x162f4.
- Calls 0x1659c with internal service 5 and the supplied 10-byte body.

The name table at 0x31388 binds service 5 to `aprelay`. For the already traced
family/type 2, the body+6 event is therefore delivered to the IED/Neo callbacks.
This closes the receiving side of the event chain. It **does not** show a
request to query/recompute the current natural state: the event was already
provided by the caller. Fabricating another type-2 event is not a natural-state
resynchronization solution. Other type families and their upstream senders are
outside these bounded claims.

## 3. RKOF cached wear getter now resolves to its exact implementation

The previously noted local/peer debug getters reach 0xc5994 with side 0/1.
That wrapper uses the object at [0x201148d4+0x64] and the vtable held by
0x200cd620, slot +0x18. Initialization binds that object's vtable to 0x231460
through 0x17e7c2–0x17e7d0 / helper 0x1cd6ec. The pinned slot resolves to
**0xc57f0**.

The actual getter validates side <2, then reads byte:

`self + 0x7c + 0x30 * side`

It tail-calls 0xc4fd4 to translate the cached byte using the initialized table
at 0x23133c: `[8, 8, 0, 1, 2, 3, 4, 5, 6, 7, 8]`. This bounded read performs
no sensor refresh and emits no APRelay event. It does not establish a mapping
from that return value to Neo's mixed-event DE namespace.

## 4. Reapplying Neo policy also uses cached DE

Neo's ordinary selector 0x26a94 reads the existing engine+0x1bb DE byte, subject
to the previously documented selector/DF overrides. The policy-reapply callback
at 0x26f94 invokes that selector and the operation-mode setter; it does not
query APRelay or replace DE with current physical state. Thus a generic policy
reapply cannot be treated as resolving a DE value left stale during C0 inhibit.
Host access to that callback itself was not established here.

## Remaining chain and limits

The concrete downstream chain is now:

`unresolved upstream producer → RTPF internal selector 0x81 supplied event →
service 5 queue → callback worker → Neo C0-gated callback → mapped DE policy`

The missing step is a proved upstream operation that reasserts the *current*
natural event, plus a proved production-host route to invoke it. A host read
of cached wear, a saved DE snapshot, a fresh connection, or listener registration
must not be substituted for that missing proof.

The ordinary AACP 0x0A enable path still reaches RKOF 0x17c9a8(1,1), which
reads cached local/peer wear through the getter above and invokes several
other helpers. This pass did not finish tracing all of those side effects to
an APRelay publisher. It therefore neither establishes 0x0A as a resync command
nor claims that all of its effects have been excluded.

No broader negative conclusion about other firmware APIs, reconnection or
lifecycle paths is justified. The product-level off-ear override remains
unvalidated; ordinary classified presses and both swipe directions still need
end-to-end hardware evidence independently of this cleanup investigation.

## Reproduce

```bash
python3 verify_resync_followup.py --rtpf /path/to/rtpf.bin \
  --rkof /path/to/rkof.bin --out verified --disassemble
```

Capstone is needed only for `--disassemble`. The verifier otherwise uses the
Python standard library. Outputs contain bounded disassembly, exact image and
region hashes, static anchors, bindings and explicit limits; no whole firmware
is included.
