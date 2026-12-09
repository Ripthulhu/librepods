# Independent calendar-sync observation

The previously supplied Tahoe 26.7.3 / 25G342 capture contains one outgoing
calendar-clock message at packaged frame **2926**. It is the same pinned
3,337,232-byte pcapng used in the existing audio-transport research, SHA-256
`7399ceda2b62d7224ffdc2462bd5534d1ec84afe05d5297aaa9909ec787123d2`.

| Field | Observed value |
| --- | --- |
| Opcode | `0x001B` |
| Numeric seconds | `1796463691` |
| Numeric microseconds | `461338` |
| Calendar text | `2026-12-05T10:41:31+01:00` |
| Equivalent UTC | `2026-12-05T09:41:31+00:00` |
| Complete AACP message length | 41 bytes |

The numeric value is Unix time, while the text includes the local offset.
The separate firmware replay confirms that the DEOC clock uses the numeric
UTC base, rather than adding that offset.

This capture contains **no `0x59` message**. It independently confirms clock
encoding, not a captured Charge to Full Now action or a charging result.

```bash
python3 verify_clock_capture.py --capture /path/to/tahoe-25G342-fast-connect-off.pcapng --out /path/to/calendar-evidence.json
```

The script reuses the repository's existing strict USB/ACL/L2CAP decoder and
verifies the captured AACP channel negotiation. It exports no Bluetooth
addresses, keys, audio data or full capture. No device requests were sent.
