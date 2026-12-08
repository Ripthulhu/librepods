# RTPF initialized-DATA mapping: explicit footer proof

## Result

The mapping **file `0x38000` ↔ RAM `0x20a00000` is explicitly declared by the supplied RTPF image's `fwsg` segment footer**. It is not inferred solely from plausible pointers or table contents. The initialized, file-backed span is:

```text
RAM  [0x20a00000, 0x20a021ec)
file [0x00038000, 0x0003a1ec)
file_offset = 0x38000 + (RAM_address - 0x20a00000)
```

The full DATA memory extent ends at `0x20a56bf0`. Addresses beyond the initialized span must not be translated by blindly applying that delta: they have no DATA payload in the raw image. In particular, a BSS pointer is not a file offset.

## Source and segment metadata

Source: `rtpf.bin`, 238,176 bytes (`0x3a260`), SHA-256:

`5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb`

The last 32 bytes, at `0x3a240`, contain `fwsg`, little-endian version 1, table offset `0x3a200`, and count 2. The remaining 16 footer bytes are zero. Two 32-byte entries occupy exactly the range from the table pointer to the footer. The decoded layout is little-endian `<QIIII8s>`: virtual address, file offset, file size, memory span, raw flags, name.

| Entry offset | Name | Virtual start | File start | File bytes | Memory span | Raw flags |
|---|---|---:|---:|---:|---:|---:|
| `0x3a200` | `__TEXT` | `0x0` | `0x0` | `0x36b06` | `0x36b06` | `4` |
| `0x3a220` | `__DATA` | `0x20a00000` | `0x38000` | `0x21ec` | `0x56bf0` | `0` |

Exact DATA descriptor:

```text
0000a0200000000000800300ec210000f06b0500000000005f5f444154410000
```

Exact footer:

```text
667773670100000000a203000200000000000000000000000000000000000000
```

Raw flags are retained without assigning undocumented meanings.

## Independent startup and object cross-checks

These checks use the footer-derived mapping, and agree with independently encoded code literals and pointer objects:

| Check | Evidence |
|---|---|
| Reset path | Vector word at file `0x4` is Thumb entry `0x109`; the handler at `0x108` loads RAM `0x20a00190` through literal `0x174`. Its direct branch at `0x170` reaches startup `0x8338`. |
| Startup memory boundary | `0x833c` loads `0x20a02200`; `0x833e` loads `0x20a56bf0`. The following code clears memory in bounded ranges, excluding its two stack areas. Its upper bound exactly matches footer DATA start plus memory span. This is corroboration, not a claim that every memory-only byte is zeroed. |
| Other startup segment literals | `0x83a0` loads TEXT end `0x36b06`; `0x83a2` loads DATA start `0x20a00000`; `0x83ae` loads DATA memory end `0x20a56bf0`. Literal words `0x84dc` and `0x84e0` both equal initialized DATA end `0x20a021ec`. |
| IED service registration | Actual Thumb literal load at `0x2e100` uses pool word `0x2e19c = 0x20a01fc0`. Translation yields file `0x39fc0`. Its words at `+0x14/+0x18/+0x1c` are handler `0x221c9`, descriptor `0x31cd8`, length 41. The descriptor SHA-256 matches `47121bd57a15da27cd92be6dd17403cdb672eaf830ea43c2b75efdac67f4a74e`. |
| IED core-object chain | RAM `0x20a013a8` maps to file `0x393a8`, containing `0x20a01310`. That maps to file `0x39310`, whose first word is vtable `0x31d30`. The first four entries are valid Thumb TEXT targets `0x22035`, `0x221f9`, `0x2220d`, `0x22281`. |
| Sampling-policy regions | RAM `0x20a001a0` and `0x20a001f0` map to files `0x381a0` and `0x381f0`, inside initialized DATA. The receipt pins the respective `0x50`- and `0x78`-byte regions; behavioral interpretation belongs to the separate sampling trace. |

## Reproducibility and boundaries

`verify_mapping.py` requires only Python's standard library for verification. It locates the footer from the image end, parses its own table pointer and count, validates file/memory bounds, checks actual Thumb literal-load encodings, checks the initialized pointer chains, and rejects representative memory-only addresses. It writes `mapping-evidence.json`, including exact bounded-region hashes and bytes.

```bash
python verify_mapping.py --rtpf /path/to/rtpf.bin --out /fresh/output
```

Optional `--disassemble` generates `bounded-proof.txt` using Capstone in Thumb/M-class mode. This run used Capstone 5.0.7. `--capstone-path` can identify a local dependency directory.

The recorded run passed. This proves the **image-declared mapping** and its consistency with startup and initialized objects. It does not observe an external loader executing, prove live RAM values, establish policy semantics from table shape, or imply that RAM beyond the file-backed span exists as bytes elsewhere in this file. No firmware, app, repository, or older evidence was changed.
