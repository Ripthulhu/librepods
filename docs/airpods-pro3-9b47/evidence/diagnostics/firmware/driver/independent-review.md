# Independent bounded review

A second reviewer independently followed allocation regions C1/C5/C6/C10–C15 and ring-direction regions G4/G5/G6/R7/R10. No blocker was found.

Confirmed: transport budget `1001−h`; actual allocation `996−h`; provider output begins at allocation+5; remaining storage `991−h`. For every conservative header-size case 0 through 5, 24 records (961 bytes including ID) fit and 25 (1001 bytes) do not. GET81 ignores the nominal size passed to it, which itself exceeds remaining storage by five bytes.

Confirmed GET83 order: first RTP→RKOF (RKOF global+8, mailbox index0), then RKOF→RTP (global+4, index1). The committed-cursor and high-water update code support the labels. The reviewer reran the read-only verifier successfully: two images, 63 regions, eight normal registration calls, all capacity cases.

A caption ambiguity was corrected by spelling out direction endpoints in the RTPF excerpt titles; byte ranges and findings were unchanged. The parent reviewer also independently ran the verifier and read FINDINGS.md. No app, repository, firmware or hardware changes were performed for either review. Runtime internal-node count and live GET83 values remain unverified.
