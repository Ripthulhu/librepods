# Bounded RKOF disassembly

Tables and data are deliberately not decoded as instructions.

## control_dispatch_entry: 0x9640c–0x9643c (exclusive)

```text
0009640c f0b5       push     {r4, r5, r6, r7, lr}
0009640e 03af       add      r7, sp, #0xc
00096410 2de9000b   push.w   {r8, sb, fp}
00096414 a0b0       sub      sp, #0x80
00096416 0028       cmp      r0, #0
00096418 00f01a86   beq.w    #0x97050
0009641c 0446       mov      r4, r0
0009641e 8379       ldrb     r3, [r0, #6]
00096420 c068       ldr      r0, [r0, #0xc]
00096422 0321       movs     r1, #3
00096424 2246       mov      r2, r4
00096426 0090       str      r0, [sp]
00096428 b548       ldr      r0, [pc, #0x2d4] ; literal[0x96700]=0x34b5854b
0009642a 49f01ffa   bl       #0xdf86c
0009642e a079       ldrb     r0, [r4, #6]
00096430 411e       subs     r1, r0, #1
00096432 4129       cmp      r1, #0x41
00096434 00f20c86   bhi.w    #0x97050
00096438 dfe811f0   tbh      [pc, r1, lsl #1] ; literal[0x9643c]=0x60a0042
```

## control_dispatch_table: 0x9643c–0x964c0 (exclusive)

```text
42 00 0a 06 0a 06 42 00 d6 01 82 00 42 00 88 02 0a 06 42 00 6f 02 42 00 7b 02 0a 06 0a 06 0a 06 0a 06 8c 01 a2 01 42 00 42 00 42 00 42 00 42 00 0a 06 61 02 42 00 42 00 42 02 0a 06 59 01 82 00 0a 06 02 02 42 00 42 00 42 00 42 00 0a 06 a6 02 74 01 42 00 42 00 be 01 ec 02 e2 01 20 02 0b 03 22 03 3e 01 51 02 42 00 15 03 82 00 e9 00 0a 06 42 00 27 01 ce 01 0f 01 da 02 cd 02 0a 06 0a 06 0a 06 42 00
```

## control39_address_gate_value_load: 0x964c0–0x964d8 (exclusive)

```text
000964c0 39f1aaf8   bl       #0x1cf618
000964c4 0028       cmp      r0, #0
000964c6 40f0c385   bne.w    #0x97050
000964ca a079       ldrb     r0, [r4, #6]
000964cc e568       ldr      r5, [r4, #0xc]
000964ce 011f       subs     r1, r0, #4
000964d0 2729       cmp      r1, #0x27
000964d2 51d8       bhi      #0x96578
000964d4 dfe811f0   tbh      [pc, r1, lsl #1] ; literal[0x964d8]=0x5bc0028
```

## control39_mask_remap_and_peer_flags: 0x96578–0x9660e (exclusive)

```text
00096578 0128       cmp      r0, #1
0009657a 00f0f583   beq.w    #0x96d68
0009657e 3428       cmp      r0, #0x34
00096580 00f0e483   beq.w    #0x96d4c
00096584 3928       cmp      r0, #0x39
00096586 40f06385   bne.w    #0x97050
0009658a 37f1d8f8   bl       #0x1cd73e
0009658e 0028       cmp      r0, #0
00096590 00f15e85   bmi.w    #0x97050
00096594 0221       movs     r1, #2
00096596 01ea4501   and.w    r1, r1, r5, lsl #1
0009659a aa07       lsls     r2, r5, #0x1e
0009659c 0a46       mov      r2, r1
0009659e 48bf       it       mi
000965a0 0422       movmi    r2, #4
000965a2 1143       orrs     r1, r2
000965a4 6a07       lsls     r2, r5, #0x1d
000965a6 0a46       mov      r2, r1
000965a8 48bf       it       mi
000965aa 1022       movmi    r2, #0x10
000965ac 1143       orrs     r1, r2
000965ae 2a07       lsls     r2, r5, #0x1c
000965b0 0a46       mov      r2, r1
000965b2 48bf       it       mi
000965b4 0822       movmi    r2, #8
000965b6 1143       orrs     r1, r2
000965b8 ea06       lsls     r2, r5, #0x1b
000965ba 0a46       mov      r2, r1
000965bc 48bf       it       mi
000965be 2022       movmi    r2, #0x20
000965c0 1143       orrs     r1, r2
000965c2 aa06       lsls     r2, r5, #0x1a
000965c4 0a46       mov      r2, r1
000965c6 48bf       it       mi
000965c8 4022       movmi    r2, #0x40
000965ca 42ea0103   orr.w    r3, r2, r1
000965ce 4f49       ldr      r1, [pc, #0x13c] ; literal[0x9670c]=0x20071968
000965d0 9822       movs     r2, #0x98
000965d2 ddb2       uxtb     r5, r3
000965d4 10fb0214   smlabb   r4, r0, r2, r1
000965d8 002d       cmp      r5, #0
000965da 84f86330   strb.w   r3, [r4, #0x63]
000965de 18bf       it       ne
000965e0 0125       movne    r5, #1
000965e2 5043       muls     r0, r2, r0
000965e4 0022       movs     r2, #0
000965e6 1b06       lsls     r3, r3, #0x18
000965e8 84f86450   strb.w   r5, [r4, #0x64]
000965ec b2f5987f   cmp.w    r2, #0x130
000965f0 00f02e85   beq.w    #0x97050
000965f4 9042       cmp      r0, r2
000965f6 08d0       beq      #0x9660a
000965f8 0bb1       cbz      r3, #0x965fe
000965fa 0024       movs     r4, #0
000965fc 02e0       b        #0x96604
000965fe 8c18       adds     r4, r1, r2
00096600 94f86440   ldrb.w   r4, [r4, #0x64]
00096604 8d18       adds     r5, r1, r2
00096606 85f86440   strb.w   r4, [r5, #0x64]
0009660a 9832       adds     r2, #0x98
0009660c eee7       b        #0x965ec
```

## button_send_setter: 0x967e8–0x96800 (exclusive)

```text
000967e8 e568       ldr      r5, [r4, #0xc]
000967ea 36f1a8ff   bl       #0x1cd73e
000967ee 0028       cmp      r0, #0
000967f0 00f12e84   bmi.w    #0x97050
000967f4 c249       ldr      r1, [pc, #0x308] ; literal[0x96b00]=0x20071968
000967f6 37f141fe   bl       #0x1ce47c
000967fa 0561       str      r5, [r0, #0x10]
000967fc 00f028bc   b.w      #0x97050
```

## button_send_getter: 0x9463c–0x9465c (exclusive)

```text
0009463c 80b5       push     {r7, lr}
0009463e 6f46       mov      r7, sp
00094640 12f02efb   bl       #0xa6ca0
00094644 0028       cmp      r0, #0
00094646 07d4       bmi      #0x94658
00094648 0449       ldr      r1, [pc, #0x10] ; literal[0x9465c]=0x20071968
0009464a 39f117ff   bl       #0x1ce47c
0009464e 0069       ldr      r0, [r0, #0x10]
00094650 0028       cmp      r0, #0
00094652 18bf       it       ne
00094654 0120       movne    r0, #1
00094656 80bd       pop      {r7, pc}
00094658 0020       movs     r0, #0
0009465a 80bd       pop      {r7, pc}
```

## gesture_mask_getter: 0xa7d84–0xa7da0 (exclusive)

```text
000a7d84 80b5       push     {r7, lr}
000a7d86 6f46       mov      r7, sp
000a7d88 fef78aff   bl       #0xa6ca0
000a7d8c 0028       cmp      r0, #0
000a7d8e 05d4       bmi      #0xa7d9c
000a7d90 0349       ldr      r1, [pc, #0xc] ; literal[0xa7da0]=0x20071968
000a7d92 26f173fb   bl       #0x1ce47c
000a7d96 90f86300   ldrb.w   r0, [r0, #0x63]
000a7d9a 80bd       pop      {r7, pc}
000a7d9c 0020       movs     r0, #0
000a7d9e 80bd       pop      {r7, pc}
```

## peer_lookup_wrapper: 0x1cd73e–0x1cd744 (exclusive)

```text
001cd73e 2046       mov      r0, r4
001cd740 d9f6aeba   b.w      #0xa6ca0
```

## peer_stride_helper: 0x1ce47c–0x1ce484 (exclusive)

```text
001ce47c 9822       movs     r2, #0x98
001ce47e 10fb0210   smlabb   r0, r0, r2, r1
001ce482 7047       bx       lr
```

## general_gesture_context_and_no_peer_path: 0xe9514–0xe95aa (exclusive)

```text
000e9514 f0b5       push     {r4, r5, r6, r7, lr}
000e9516 03af       add      r7, sp, #0xc
000e9518 2de9000f   push.w   {r8, sb, sl, fp}
000e951c 97b0       sub      sp, #0x5c
000e951e 05ac       add      r4, sp, #0x14
000e9520 0021       movs     r1, #0
000e9522 1c22       movs     r2, #0x1c
000e9524 e3f0a7fa   bl       #0x1cca76
000e9528 2046       mov      r0, r4
000e952a a5f7b3fe   bl       #0x8f294
000e952e 8df81a00   strb.w   r0, [sp, #0x1a]
000e9532 c74e       ldr      r6, [pc, #0x31c] ; literal[0xe9850]=0x20114db0
000e9534 317f       ldrb     r1, [r6, #0x1c]
000e9536 0891       str      r1, [sp, #0x20]
000e9538 f8b1       cbz      r0, #0xe957a
000e953a 05ad       add      r5, sp, #0x14
000e953c 2846       mov      r0, r5
000e953e abf77df8   bl       #0x9463c
000e9542 0446       mov      r4, r0
000e9544 96f81d80   ldrb.w   r8, [r6, #0x1d]
000e9548 2846       mov      r0, r5
000e954a bef71bfc   bl       #0xa7d84
000e954e 8146       mov      sb, r0
000e9550 c048       ldr      r0, [pc, #0x300] ; literal[0xe9854]=0x20114760
000e9552 c068       ldr      r0, [r0, #0xc]
000e9554 0028       cmp      r0, #0
000e9556 00f04c82   beq.w    #0xe99f2
000e955a bf48       ldr      r0, [pc, #0x2fc] ; literal[0xe9858]=0x200ce740
000e955c b246       mov      sl, r6
000e955e 9df81a60   ldrb.w   r6, [sp, #0x1a]
000e9562 057c       ldrb     r5, [r0, #0x10]
000e9564 05a8       add      r0, sp, #0x14
000e9566 bdf79bfb   bl       #0xa6ca0
000e956a 0028       cmp      r0, #0
000e956c 1cd4       bmi      #0xe95a8
000e956e bb49       ldr      r1, [pc, #0x2ec] ; literal[0xe985c]=0x20071968
000e9570 e4f084ff   bl       #0x1ce47c
000e9574 90f86400   ldrb.w   r0, [r0, #0x64]
000e9578 17e0       b        #0xe95aa
000e957a 707f       ldrb     r0, [r6, #0x1d]
000e957c 7ff09af9   bl       #0x1688b4
000e9580 0528       cmp      r0, #5
000e9582 3bd1       bne      #0xe95fc
000e9584 0020       movs     r0, #0
000e9586 1521       movs     r1, #0x15
000e9588 0590       str      r0, [sp, #0x14]
000e958a 0791       str      r1, [sp, #0x1c]
000e958c adf81800   strh.w   r0, [sp, #0x18]
000e9590 0cac       add      r4, sp, #0x30
000e9592 e3f048f9   bl       #0x1cc826
000e9596 b248       ldr      r0, [pc, #0x2c8] ; literal[0xe9860]=0x2015f210
000e9598 e3f057f9   bl       #0x1cc84a
000e959c e7f0cefa   bl       #0x1d0b3c
000e95a0 05a8       add      r0, sp, #0x14
000e95a2 abf75df8   bl       #0x94660
000e95a6 31e0       b        #0xe960c
000e95a8 0020       movs     r0, #0
```

## general_gate_emit_exit_alternate_peer_and_click_drop: 0xe95aa–0xe9656 (exclusive)

```text
000e95aa 2db9       cbnz     r5, #0xe95b8
000e95ac 711f       subs     r1, r6, #5
000e95ae e6f041fb   bl       #0x1cfc34
000e95b2 0843       orrs     r0, r1
000e95b4 c007       lsls     r0, r0, #0x1f
000e95b6 2ed0       beq      #0xe9616
000e95b8 5646       mov      r6, sl
000e95ba 707f       ldrb     r0, [r6, #0x1d]
000e95bc 1cb9       cbnz     r4, #0xe95c6
000e95be 29fa00f1   lsr.w    r1, sb, r0
000e95c2 c907       lsls     r1, r1, #0x1f
000e95c4 40d0       beq      #0xe9648
000e95c6 0138       subs     r0, #1
000e95c8 c0b2       uxtb     r0, r0
000e95ca 0528       cmp      r0, #5
000e95cc 9abf       itte     ls
000e95ce a549       ldrls    r1, [pc, #0x294] ; literal[0xe9864]=0x24266c
000e95d0 0c5c       ldrbls   r4, [r1, r0]
000e95d2 0024       movhi    r4, #0
000e95d4 05ad       add      r5, sp, #0x14
000e95d6 2846       mov      r0, r5
000e95d8 e8f086fc   bl       #0x1d1ee8
000e95dc 327f       ldrb     r2, [r6, #0x1c]
000e95de 2846       mov      r0, r5
000e95e0 2146       mov      r1, r4
000e95e2 acf73dfe   bl       #0x96260
000e95e6 0cac       add      r4, sp, #0x30
000e95e8 e3f01df9   bl       #0x1cc826
000e95ec 9e48       ldr      r0, [pc, #0x278] ; literal[0xe9868]=0x2015f1bd
000e95ee e3f02cf9   bl       #0x1cc84a
000e95f2 0798       ldr      r0, [sp, #0x1c]
000e95f4 50b1       cbz      r0, #0xe960c
000e95f6 e7f0a1fa   bl       #0x1d0b3c
000e95fa 07e0       b        #0xe960c
000e95fc 0cac       add      r4, sp, #0x30
000e95fe e3f012f9   bl       #0x1cc826
000e9602 9a48       ldr      r0, [pc, #0x268] ; literal[0xe986c]=0x2015f233
000e9604 e3f021f9   bl       #0x1cc84a
000e9608 bef73eff   bl       #0xa8488
000e960c 0020       movs     r0, #0
000e960e f077       strb     r0, [r6, #0x1f]
000e9610 17b0       add      sp, #0x5c
000e9612 e3f036b9   b.w      #0x1cc882
000e9616 0020       movs     r0, #0
000e9618 adf83400   strh.w   r0, [sp, #0x34]
000e961c 0c90       str      r0, [sp, #0x30]
000e961e 0ca8       add      r0, sp, #0x30
000e9620 bef782f9   bl       #0xa7928
000e9624 0028       cmp      r0, #0
000e9626 5646       mov      r6, sl
000e9628 c7d0       beq      #0xe95ba
000e962a 0ca8       add      r0, sp, #0x30
000e962c bef7aafb   bl       #0xa7d84
000e9630 20fa08f1   lsr.w    r1, r0, r8
000e9634 c907       lsls     r1, r1, #0x1f
000e9636 c0d0       beq      #0xe95ba
000e9638 bdf83410   ldrh.w   r1, [sp, #0x34]
000e963c 8146       mov      sb, r0
000e963e adf81810   strh.w   r1, [sp, #0x18]
000e9642 0c99       ldr      r1, [sp, #0x30]
000e9644 0591       str      r1, [sp, #0x14]
000e9646 b8e7       b        #0xe95ba
000e9648 5fea8971   lsls.w   r1, sb, #0x1e
000e964c 03d5       bpl      #0xe9656
000e964e 0228       cmp      r0, #2
000e9650 dcd0       beq      #0xe960c
000e9652 0428       cmp      r0, #4
000e9654 dad0       beq      #0xe960c
```

## general_native_context_selection: 0xe9656–0xe96ee (exclusive)

```text
000e9656 05a8       add      r0, sp, #0x14
000e9658 52f7eafc   bl       #0x3c030
000e965c 10b1       cbz      r0, #0xe9664
000e965e 8448       ldr      r0, [pc, #0x210] ; literal[0xe9870]=0x200612cc
000e9660 856b       ldr      r5, [r0, #0x38]
000e9662 03e0       b        #0xe966c
000e9664 05a8       add      r0, sp, #0x14
000e9666 bef72df9   bl       #0xa78c4
000e966a 0546       mov      r5, r0
000e966c 317f       ldrb     r1, [r6, #0x1c]
000e966e 707f       ldrb     r0, [r6, #0x1d]
000e9670 7ff020f9   bl       #0x1688b4
000e9674 8046       mov      r8, r0
000e9676 0cac       add      r4, sp, #0x30
000e9678 2946       mov      r1, r5
000e967a 2046       mov      r0, r4
000e967c 4246       mov      r2, r8
000e967e 3cf731fb   bl       #0x25ce4
000e9682 7c48       ldr      r0, [pc, #0x1f0] ; literal[0xe9874]=0x2015f26a
000e9684 e3f0e1f8   bl       #0x1cc84a
000e9688 0df13009   add.w    sb, sp, #0x30
000e968c 4846       mov      r0, sb
000e968e a5f7d1fd   bl       #0x8f234
000e9692 38b1       cbz      r0, #0xe96a4
000e9694 0ca8       add      r0, sp, #0x30
000e9696 bef7d3f8   bl       #0xa7840
000e969a 0446       mov      r4, r0
000e969c 0007       lsls     r0, r0, #0x1c
000e969e 03d4       bmi      #0xe96a8
000e96a0 0020       movs     r0, #0
000e96a2 0ae0       b        #0xe96ba
000e96a4 0020       movs     r0, #0
000e96a6 0ce0       b        #0xe96c2
000e96a8 a007       lsls     r0, r4, #0x1e
000e96aa 05d4       bmi      #0xe96b8
000e96ac 0ca8       add      r0, sp, #0x30
000e96ae bff7b3ff   bl       #0xa9618
000e96b2 c0f38000   ubfx     r0, r0, #2, #1
000e96b6 00e0       b        #0xe96ba
000e96b8 0120       movs     r0, #1
000e96ba 04f04001   and      r1, r4, #0x40
000e96be 40ea9110   orr.w    r0, r0, r1, lsr #6
000e96c2 b8f1010f   cmp.w    r8, #1
000e96c6 08bf       it       eq
000e96c8 0028       cmpeq    r0, #0
000e96ca 0bd1       bne      #0xe96e4
000e96cc 317f       ldrb     r1, [r6, #0x1c]
000e96ce 707f       ldrb     r0, [r6, #0x1d]
000e96d0 7ff008f9   bl       #0x1688e4
000e96d4 8046       mov      r8, r0
000e96d6 0cac       add      r4, sp, #0x30
000e96d8 2046       mov      r0, r4
000e96da eaf0a0f9   bl       #0x1d3a1e
000e96de cb48       ldr      r0, [pc, #0x32c] ; literal[0xe9a0c]=0x2015f2a5
000e96e0 e3f0b3f8   bl       #0x1cc84a
000e96e4 0e2d       cmp      r5, #0xe
000e96e6 00f26881   bhi.w    #0xe99ba
000e96ea dfe815f0   tbh      [pc, r5, lsl #1] ; literal[0xe96ec]=0x5ef015
```

## general_context_dispatch_table: 0xe96ee–0xe970c (exclusive)

```text
5e 00 61 00 49 00 85 00 0f 00 0f 00 7b 00 80 00 66 01 35 00 35 00 66 01 66 01 41 00 56 00
```

## general_native_completion: 0xe99b8–0xe99d8 (exclusive)

```text
000e99b8 0790       str      r0, [sp, #0x1c]
000e99ba 05a8       add      r0, sp, #0x14
000e99bc e8f094fa   bl       #0x1d1ee8
000e99c0 0799       ldr      r1, [sp, #0x1c]
000e99c2 0cac       add      r4, sp, #0x30
000e99c4 e2f05aff   bl       #0x1cc87c
000e99c8 1e48       ldr      r0, [pc, #0x78] ; literal[0xe9a44]=0x2015f1dd
000e99ca e2f03eff   bl       #0x1cc84a
000e99ce 0798       ldr      r0, [sp, #0x1c]
000e99d0 0028       cmp      r0, #0
000e99d2 7ff4e3ad   bne.w    #0xe959c
000e99d6 19e6       b        #0xe960c
```

## context5_predicate_helper: 0x1cfc34–0x1cfc3c (exclusive)

```text
001cfc34 b1fa81f1   clz      r1, r1
001cfc38 4909       lsrs     r1, r1, #5
001cfc3a 7047       bx       lr
```

## classified_bud_serializer: 0x96260–0x96270 (exclusive)

```text
00096260 0223       movs     r3, #2
00096262 022a       cmp      r2, #2
00096264 08bf       it       eq
00096266 0123       moveq    r3, #1
00096268 1a46       mov      r2, r3
0009626a e4f7dbbc   b.w      #0x7ac24
0009626e 00bf       nop      
```

## classified_opcode19_serializer: 0x7ac24–0x7aca4 (exclusive)

```text
0007ac24 f0b5       push     {r4, r5, r6, r7, lr}
0007ac26 03af       add      r7, sp, #0xc
0007ac28 2de9f007   push.w   {r4, r5, r6, r7, r8, sb, sl}
0007ac2c 1546       mov      r5, r2
0007ac2e 0e46       mov      r6, r1
0007ac30 fef7b8f8   bl       #0x78da4
0007ac34 98b3       cbz      r0, #0x7ac9e
0007ac36 0446       mov      r4, r0
0007ac38 5ffa86f9   uxtb.w   sb, r6
0007ac3c 5ffa85f8   uxtb.w   r8, r5
0007ac40 1848       ldr      r0, [pc, #0x60] ; literal[0x7aca4]=0x34058050
0007ac42 4ff0000a   mov.w    sl, #0
0007ac46 0423       movs     r3, #4
0007ac48 4946       mov      r1, sb
0007ac4a 4246       mov      r2, r8
0007ac4c cdf80ca0   str.w    sl, [sp, #0xc]
0007ac50 c1f7e0fc   bl       #0x3c614
0007ac54 59f1abf8   bl       #0x1d3dae
0007ac58 0546       mov      r5, r0
0007ac5a 4ff00410   mov.w    r0, #0x40004
0007ac5e 8df80fa0   strb.w   sl, [sp, #0xf]
0007ac62 0221       movs     r1, #2
0007ac64 cde90150   strd     r5, r0, [sp, #4]
0007ac68 01ae       add      r6, sp, #4
0007ac6a 54f16dfc   bl       #0x1cf548
0007ac6e 3046       mov      r0, r6
0007ac70 1921       movs     r1, #0x19
0007ac72 51f1ebff   bl       #0x1ccc4c
0007ac76 3046       mov      r0, r6
0007ac78 4946       mov      r1, sb
0007ac7a f4f7acf8   bl       #0x6edd6
0007ac7e 3046       mov      r0, r6
0007ac80 4146       mov      r1, r8
0007ac82 f4f7a8f8   bl       #0x6edd6
0007ac86 c6f711fe   bl       #0x418ac
0007ac8a 2046       mov      r0, r4
0007ac8c 2946       mov      r1, r5
0007ac8e 0422       movs     r2, #4
0007ac90 1923       movs     r3, #0x19
0007ac92 fff721fe   bl       #0x7a8d8
0007ac96 52f1e0f8   bl       #0x1cce5a
0007ac9a 2046       mov      r0, r4
0007ac9c 00e0       b        #0x7aca0
0007ac9e 7a20       movs     r0, #0x7a
0007aca0 4ff143ba   b.w      #0x1ca12a
```

## internal_to_wire_gestures: 0x24266c–0x242672 (exclusive)

```text
05 06 08 07 03 04
```

## native_action_dispatch_entry: 0x94660–0x9467c (exclusive)

```text
00094660 b0b5       push     {r4, r5, r7, lr}
00094662 02af       add      r7, sp, #8
00094664 86b0       sub      sp, #0x18
00094666 8568       ldr      r5, [r0, #8]
00094668 0446       mov      r4, r0
0009466a d348       ldr      r0, [pc, #0x34c] ; literal[0x949b8]=0x2448dc37
0009466c 34f151ff   bl       #0x1c9512
00094670 681e       subs     r0, r5, #1
00094672 1b28       cmp      r0, #0x1b
00094674 00f29081   bhi.w    #0x94998
00094678 dfe810f0   tbh      [pc, r0, lsl #1] ; literal[0x9467c]=0xe400ba
```

## native_action_dispatch_table: 0x9467c–0x946b4 (exclusive)

```text
ba 00 e4 00 92 00 da 00 98 00 b0 00 11 01 1b 01 1c 00 1c 00 1c 00 50 01 3e 01 a4 00 59 01 69 01 4d 00 73 01 54 00 37 01 32 00 5b 00 04 01 9e 00 8e 01 47 01 72 00 29 00
```

## native_next_action: 0x947c4–0x947dc (exclusive)

```text
000947c4 7d48       ldr      r0, [pc, #0x1f4] ; literal[0x949bc]=0x448dc38
000947c6 3ff13ff8   bl       #0x1d3848
000947ca adf76ff8   bl       #0x418ac
000947ce 3af126ff   bl       #0x1cf61e
000947d2 0028       cmp      r0, #0
000947d4 00f0b680   beq.w    #0x94944
000947d8 4b21       movs     r1, #0x4b
000947da b1e0       b        #0x94940
```

## native_previous_action: 0x9492e–0x9494e (exclusive)

```text
0009492e 2348       ldr      r0, [pc, #0x8c] ; literal[0x949bc]=0x448dc38
00094930 3df13efa   bl       #0x1d1db0
00094934 acf7baff   bl       #0x418ac
00094938 3af171fe   bl       #0x1cf61e
0009493c 10b1       cbz      r0, #0x94944
0009493e 4c21       movs     r1, #0x4c
00094940 e7f7aefe   bl       #0x7c6a0
00094944 06b0       add      sp, #0x18
00094946 bde8b040   pop.w    {r4, r5, r7, lr}
0009494a adf721b8   b.w      #0x41990
```

## native_play_action: 0x9491c–0x9492e (exclusive)

```text
0009491c 2748       ldr      r0, [pc, #0x9c] ; literal[0x949bc]=0x448dc38
0009491e 3ef1d5fe   bl       #0x1d36cc
00094922 2046       mov      r0, r4
00094924 06b0       add      sp, #0x18
00094926 bde8b040   pop.w    {r4, r5, r7, lr}
0009492a e7f7dabf   b.w      #0x7c8e2
```

## native_pause_action: 0x948f8–0x9490a (exclusive)

```text
000948f8 3048       ldr      r0, [pc, #0xc0] ; literal[0x949bc]=0x448dc38
000948fa 3bf1cdfa   bl       #0x1cfe98
000948fe 2046       mov      r0, r4
00094900 06b0       add      sp, #0x18
00094902 bde8b040   pop.w    {r4, r5, r7, lr}
00094906 e7f7fabf   b.w      #0x7c8fe
```

## native_play_pause_operations: 0x7c8e2–0x7c91a (exclusive)

```text
0007c8e2 d0b5       push     {r4, r6, r7, lr}
0007c8e4 02af       add      r7, sp, #8
0007c8e6 50f15bfa   bl       #0x1ccda0
0007c8ea 52f198fe   bl       #0x1cf61e
0007c8ee 10b1       cbz      r0, #0x7c8f6
0007c8f0 4421       movs     r1, #0x44
0007c8f2 fff7d5fe   bl       #0x7c6a0
0007c8f6 bde8d040   pop.w    {r4, r6, r7, lr}
0007c8fa c5f749b8   b.w      #0x41990
0007c8fe d0b5       push     {r4, r6, r7, lr}
0007c900 02af       add      r7, sp, #8
0007c902 50f14dfa   bl       #0x1ccda0
0007c906 52f18afe   bl       #0x1cf61e
0007c90a 10b1       cbz      r0, #0x7c912
0007c90c 4621       movs     r1, #0x46
0007c90e fff7c7fe   bl       #0x7c6a0
0007c912 bde8d040   pop.w    {r4, r6, r7, lr}
0007c916 c5f73bb8   b.w      #0x41990
```

## native_operation_press_release: 0x7c6a0–0x7c6e2 (exclusive)

```text
0007c6a0 f0b5       push     {r4, r5, r6, r7, lr}
0007c6a2 03af       add      r7, sp, #0xc
0007c6a4 4df804bd   str      fp, [sp, #-0x4]!
0007c6a8 82b0       sub      sp, #8
0007c6aa 0c46       mov      r4, r1
0007c6ac a7f11101   sub.w    r1, r7, #0x11
0007c6b0 0646       mov      r6, r0
0007c6b2 2246       mov      r2, r4
0007c6b4 d5f7d2f9   bl       #0x51a5c
0007c6b8 10b1       cbz      r0, #0x7c6c0
0007c6ba 0546       mov      r5, r0
0007c6bc 0948       ldr      r0, [pc, #0x24] ; literal[0x7c6e4]=0x25048017
0007c6be 0ae0       b        #0x7c6d6
0007c6c0 44f08002   orr      r2, r4, #0x80
0007c6c4 a7f11101   sub.w    r1, r7, #0x11
0007c6c8 3046       mov      r0, r6
0007c6ca d5f7c7f9   bl       #0x51a5c
0007c6ce 30b1       cbz      r0, #0x7c6de
0007c6d0 0546       mov      r5, r0
0007c6d2 0448       ldr      r0, [pc, #0x10] ; literal[0x7c6e4]=0x25048017
0007c6d4 0130       adds     r0, #1
0007c6d6 50f10cfd   bl       #0x1cd0f2
0007c6da 4cf174bf   b.w      #0x1c95c6
0007c6de 0025       movs     r5, #0
0007c6e0 fbe7       b        #0x7c6da
```

## native_ATA_action: 0x947f0–0x94830 (exclusive)

```text
000947f0 7248       ldr      r0, [pc, #0x1c8] ; literal[0x949bc]=0x448dc38
000947f2 3af1b3fd   bl       #0x1cf35c
000947f6 adf759f8   bl       #0x418ac
000947fa 3af1f3fc   bl       #0x1cf1e4
000947fe 0028       cmp      r0, #0
00094800 00f0a080   beq.w    #0x94944
00094804 c488       ldrh     r4, [r0, #6]
00094806 3df156fa   bl       #0x1d1cb6
0009480a 00f09b80   beq.w    #0x94944
0009480e 37f1d1f9   bl       #0x1cbbb4
00094812 00f09780   beq.w    #0x94944
00094816 3bf1cdff   bl       #0x1d07b4
0009481a 40f09380   bne.w    #0x94944
0009481e 734d       ldr      r5, [pc, #0x1cc] ; literal[0x949ec]=0x24d6fa
00094820 38f1c0ff   bl       #0x1cd7a4
00094824 0121       movs     r1, #1
00094826 83b2       uxth     r3, r0
00094828 3af1e8fd   bl       #0x1cf3fc
0009482c 7049       ldr      r1, [pc, #0x1c0] ; literal[0x949f0]=0x7e61d
0009482e 24e0       b        #0x9487a
```

## native_CHUP_action: 0x94844–0x94884 (exclusive)

```text
00094844 5d48       ldr      r0, [pc, #0x174] ; literal[0x949bc]=0x448dc38
00094846 38f1dbfd   bl       #0x1cd400
0009484a adf72ff8   bl       #0x418ac
0009484e 3af1c9fc   bl       #0x1cf1e4
00094852 0028       cmp      r0, #0
00094854 76d0       beq      #0x94944
00094856 c488       ldrh     r4, [r0, #6]
00094858 3df12dfa   bl       #0x1d1cb6
0009485c 72d0       beq      #0x94944
0009485e 37f1a9f9   bl       #0x1cbbb4
00094862 6fd0       beq      #0x94944
00094864 3bf1a6ff   bl       #0x1d07b4
00094868 6cd1       bne      #0x94944
0009486a 5e4d       ldr      r5, [pc, #0x178] ; literal[0x949e4]=0x24d6ff
0009486c 38f19aff   bl       #0x1cd7a4
00094870 0821       movs     r1, #8
00094872 83b2       uxth     r3, r0
00094874 3af1c2fd   bl       #0x1cf3fc
00094878 5b49       ldr      r1, [pc, #0x16c] ; literal[0x949e8]=0x7e669
0009487a 2046       mov      r0, r4
0009487c 2a46       mov      r2, r5
0009487e c0f7aff9   bl       #0x54be0
00094882 5fe0       b        #0x94944
```

## native_call_command_strings: 0x24d6fa–0x24d708 (exclusive)

```text
41 54 41 0d 00 41 54 2b 43 48 55 50 0d 00
```

## native_volume_action6: 0x947dc–0x947f0 (exclusive)

```text
000947dc 7748       ldr      r0, [pc, #0x1dc] ; literal[0x949bc]=0x448dc38
000947de 3cf1f3fa   bl       #0x1d0dc8
000947e2 217c       ldrb     r1, [r4, #0x10]
000947e4 2046       mov      r0, r4
000947e6 06b0       add      sp, #0x18
000947e8 bde8b040   pop.w    {r4, r5, r7, lr}
000947ec eaf746b9   b.w      #0x7ea7c
```

## native_volume_action16: 0x9494e–0x94962 (exclusive)

```text
0009494e 1b48       ldr      r0, [pc, #0x6c] ; literal[0x949bc]=0x448dc38
00094950 3ef155fc   bl       #0x1d31fe
00094954 217c       ldrb     r1, [r4, #0x10]
00094956 2046       mov      r0, r4
00094958 06b0       add      sp, #0x18
0009495a bde8b040   pop.w    {r4, r5, r7, lr}
0009495e e7f7edbf   b.w      #0x7c93c
```

## native_float_action23: 0x94884–0x9489e (exclusive)

```text
00094884 4d48       ldr      r0, [pc, #0x134] ; literal[0x949bc]=0x448dc38
00094886 1430       adds     r0, #0x14
00094888 4af0d0ff   bl       #0xdf82c
0009488c 94ed050a   vldr     s0, [r4, #0x14]
00094890 d4ed060a   vldr     s1, [r4, #0x18]
00094894 06b0       add      sp, #0x18
00094896 bde8b040   pop.w    {r4, r5, r7, lr}
0009489a 27f0ffbd   b.w      #0xbc49c
```

## swipe_button_send_gate_and_emit: 0x16bae8–0x16bb76 (exclusive)

```text
0016bae8 b17f       ldrb     r1, [r6, #0x1e]
0016baea 1929       cmp      r1, #0x19
0016baec 02d0       beq      #0x16baf4
0016baee 0d29       cmp      r1, #0xd
0016baf0 40f0d980   bne.w    #0x16bca6
0016baf4 0cac       add      r4, sp, #0x30
0016baf6 60f096fe   bl       #0x1cc826
0016bafa b548       ldr      r0, [pc, #0x2d4] ; literal[0x16bdd0]=0x2015ee76
0016bafc 60f0a5fe   bl       #0x1cc84a
0016bb00 0cac       add      r4, sp, #0x30
0016bb02 60f090fe   bl       #0x1cc826
0016bb06 b348       ldr      r0, [pc, #0x2cc] ; literal[0x16bdd4]=0x2015f3a6
0016bb08 60f09ffe   bl       #0x1cc84a
0016bb0c 747f       ldrb     r4, [r6, #0x1d]
0016bb0e 601f       subs     r0, r4, #5
0016bb10 c0b2       uxtb     r0, r0
0016bb12 0128       cmp      r0, #1
0016bb14 49d8       bhi      #0x16bbaa
0016bb16 0ca8       add      r0, sp, #0x30
0016bb18 5ff0c9fe   bl       #0x1cb8ae
0016bb1c 686a       ldr      r0, [r5, #0x24]
0016bb1e 18b1       cbz      r0, #0x16bb28
0016bb20 ad48       ldr      r0, [pc, #0x2b4] ; literal[0x16bdd8]=0x2005f910
0016bb22 406b       ldr      r0, [r0, #0x34]
0016bb24 0128       cmp      r0, #1
0016bb26 05d0       beq      #0x16bb34
0016bb28 fcf74efd   bl       #0x1685c8
0016bb2c 0028       cmp      r0, #0
0016bb2e 00f0cc80   beq.w    #0x16bcca
0016bb32 747f       ldrb     r4, [r6, #0x1d]
0016bb34 2046       mov      r0, r4
0016bb36 fcf74dfe   bl       #0x1687d4
0016bb3a 0ca8       add      r0, sp, #0x30
0016bb3c 23f77afb   bl       #0x8f234
0016bb40 98b3       cbz      r0, #0x16bbaa
0016bb42 0ca8       add      r0, sp, #0x30
0016bb44 28f77afd   bl       #0x9463c
0016bb48 0028       cmp      r0, #0
0016bb4a 00f0dc80   beq.w    #0x16bd06
0016bb4e 707f       ldrb     r0, [r6, #0x1d]
0016bb50 3246       mov      r2, r6
0016bb52 1646       mov      r6, r2
0016bb54 0138       subs     r0, #1
0016bb56 c0b2       uxtb     r0, r0
0016bb58 0528       cmp      r0, #5
0016bb5a 9abf       itte     ls
0016bb5c 9f49       ldrls    r1, [pc, #0x27c] ; literal[0x16bddc]=0x24266c
0016bb5e 095c       ldrbls   r1, [r1, r0]
0016bb60 0021       movhi    r1, #0
0016bb62 127f       ldrb     r2, [r2, #0x1c]
0016bb64 0ca8       add      r0, sp, #0x30
0016bb66 2af77bfb   bl       #0x96260
0016bb6a 5ff058fa   bl       #0x1cb01e
0016bb6e 9c48       ldr      r0, [pc, #0x270] ; literal[0x16bde0]=0x2015f3c6
0016bb70 60f06bfe   bl       #0x1cc84a
0016bb74 19e0       b        #0x16bbaa
```

## swipe_alternate_mode_recheck: 0x16bcca–0x16bcfc (exclusive)

```text
0016bcca 5ff0a8f9   bl       #0x1cb01e
0016bcce 4848       ldr      r0, [pc, #0x120] ; literal[0x16bdf0]=0x2015f44c
0016bcd0 60f0bbfd   bl       #0x1cc84a
0016bcd4 fcf778fc   bl       #0x1685c8
0016bcd8 0028       cmp      r0, #0
0016bcda 3ff466af   beq.w    #0x16bbaa
0016bcde f169       ldr      r1, [r6, #0x1c]
0016bce0 4048       ldr      r0, [pc, #0x100] ; literal[0x16bde4]=0x200612cc
0016bce2 806b       ldr      r0, [r0, #0x38]
0016bce4 0cac       add      r4, sp, #0x30
0016bce6 2246       mov      r2, r4
0016bce8 fcf718fe   bl       #0x16891c
0016bcec a7f13805   sub.w    r5, r7, #0x38
0016bcf0 0146       mov      r1, r0
0016bcf2 0e90       str      r0, [sp, #0x38]
0016bcf4 60f0bcfd   bl       #0x1cc870
0016bcf8 3e48       ldr      r0, [pc, #0xf8] ; literal[0x16bdf4]=0x2015f3e5
0016bcfa 19e0       b        #0x16bd30
```

## swipe_native_fallback: 0x16bd06–0x16bd3c (exclusive)

```text
0016bd06 f169       ldr      r1, [r6, #0x1c]
0016bd08 3648       ldr      r0, [pc, #0xd8] ; literal[0x16bde4]=0x200612cc
0016bd0a 806b       ldr      r0, [r0, #0x38]
0016bd0c 0cac       add      r4, sp, #0x30
0016bd0e 2246       mov      r2, r4
0016bd10 fcf704fe   bl       #0x16891c
0016bd14 a7f13805   sub.w    r5, r7, #0x38
0016bd18 0146       mov      r1, r0
0016bd1a 0e90       str      r0, [sp, #0x38]
0016bd1c 60f0a8fd   bl       #0x1cc870
0016bd20 3148       ldr      r0, [pc, #0xc4] ; literal[0x16bde8]=0x2015f3e5
0016bd22 60f0c0fd   bl       #0x1cc8a6
0016bd26 bdf84010   ldrh.w   r1, [sp, #0x40]
0016bd2a 60f0a1fd   bl       #0x1cc870
0016bd2e 2f48       ldr      r0, [pc, #0xbc] ; literal[0x16bdec]=0x2015f41b
0016bd30 60f0b9fd   bl       #0x1cc8a6
0016bd34 2046       mov      r0, r4
0016bd36 28f793fc   bl       #0x94660
0016bd3a 36e7       b        #0x16bbaa
```

## swipe_native_action_builder: 0x16891c–0x1689fe (exclusive)

```text
0016891c f0b5       push     {r4, r5, r6, r7, lr}
0016891e 03af       add      r7, sp, #0xc
00168920 4df8048d   str      r8, [sp, #-0x4]!
00168924 84b0       sub      sp, #0x10
00168926 0546       mov      r5, r0
00168928 02ac       add      r4, sp, #8
0016892a 0e46       mov      r6, r1
0016892c 9046       mov      r8, r2
0016892e 63f041fa   bl       #0x1cbdb4
00168932 3348       ldr      r0, [pc, #0xcc] ; literal[0x168a00]=0x2015f461
00168934 63f089ff   bl       #0x1cc84a
00168938 360c       lsrs     r6, r6, #0x10
0016893a fff745fe   bl       #0x1685c8
0016893e 78b1       cbz      r0, #0x168960
00168940 60f0b4fe   bl       #0x1c96ac
00168944 2f48       ldr      r0, [pc, #0xbc] ; literal[0x168a04]=0x2015f486
00168946 63f080ff   bl       #0x1cc84a
0016894a f0b2       uxtb     r0, r6
0016894c 0d28       cmp      r0, #0xd
0016894e 27d0       beq      #0x1689a0
00168950 1928       cmp      r0, #0x19
00168952 49d1       bne      #0x1689e8
00168954 08f11401   add.w    r1, r8, #0x14
00168958 08f11802   add.w    r2, r8, #0x18
0016895c 0120       movs     r0, #1
0016895e 24e0       b        #0x1689aa
00168960 2948       ldr      r0, [pc, #0xa4] ; literal[0x168a08]=0x20114668
00168962 416a       ldr      r1, [r0, #0x24]
00168964 0020       movs     r0, #0
00168966 0029       cmp      r1, #0
00168968 47d0       beq      #0x1689fa
0016896a 2849       ldr      r1, [pc, #0xa0] ; literal[0x168a0c]=0x2005f910
0016896c 496b       ldr      r1, [r1, #0x34]
0016896e 0129       cmp      r1, #1
00168970 43d1       bne      #0x1689fa
00168972 0e2d       cmp      r5, #0xe
00168974 41d8       bhi      #0x1689fa
00168976 0121       movs     r1, #1
00168978 a940       lsls     r1, r5
0016897a 11f0f80f   tst.w    r1, #0xf8
0016897e 26d1       bne      #0x1689ce
00168980 46f20622   movw     r2, #0x6206
00168984 1142       tst      r1, r2
00168986 1cd0       beq      #0x1689c2
00168988 60f052fe   bl       #0x1c9630
0016898c 2148       ldr      r0, [pc, #0x84] ; literal[0x168a14]=0x2015f4ae
0016898e 63f05cff   bl       #0x1cc84a
00168992 f0b2       uxtb     r0, r6
00168994 0d28       cmp      r0, #0xd
00168996 0cd0       beq      #0x1689b2
00168998 1928       cmp      r0, #0x19
0016899a 25d1       bne      #0x1689e8
0016899c 0120       movs     r0, #1
0016899e 09e0       b        #0x1689b4
001689a0 08f11401   add.w    r1, r8, #0x14
001689a4 08f11802   add.w    r2, r8, #0x18
001689a8 0020       movs     r0, #0
001689aa 00f035f8   bl       #0x168a18
001689ae 1720       movs     r0, #0x17
001689b0 23e0       b        #0x1689fa
001689b2 0020       movs     r0, #0
001689b4 4146       mov      r1, r8
001689b6 00f0adf8   bl       #0x168b14
001689ba a8f81000   strh.w   r0, [r8, #0x10]
001689be 1020       movs     r0, #0x10
001689c0 1be0       b        #0x1689fa
001689c2 0a2d       cmp      r5, #0xa
001689c4 19d1       bne      #0x1689fa
001689c6 2cf743fa   bl       #0x94e50
001689ca 0328       cmp      r0, #3
001689cc dcd1       bne      #0x168988
001689ce 01ac       add      r4, sp, #4
001689d0 63f029ff   bl       #0x1cc826
001689d4 0e48       ldr      r0, [pc, #0x38] ; literal[0x168a10]=0x2015f49a
001689d6 63f038ff   bl       #0x1cc84a
001689da f0b2       uxtb     r0, r6
001689dc 0d28       cmp      r0, #0xd
001689de 05d0       beq      #0x1689ec
001689e0 1928       cmp      r0, #0x19
001689e2 01d1       bne      #0x1689e8
001689e4 0120       movs     r0, #1
001689e6 02e0       b        #0x1689ee
001689e8 0020       movs     r0, #0
001689ea 06e0       b        #0x1689fa
001689ec 0020       movs     r0, #0
001689ee 4146       mov      r1, r8
001689f0 00f068f8   bl       #0x168ac4
001689f4 a8f81000   strh.w   r0, [r8, #0x10]
001689f8 0620       movs     r0, #6
001689fa 61f0bab9   b.w      #0x1c9d72
```

## general_consumer_registration: 0x180032–0x180066 (exclusive)

```text
00180032 a948       ldr      r0, [pc, #0x2a4] ; literal[0x1802d8]=0x243004
00180034 0830       adds     r0, #8
00180036 45f8100f   str      r0, [r5, #0x10]!
0018003a cde90088   strd     r8, r8, [sp]
0018003e a74e       ldr      r6, [pc, #0x29c] ; literal[0x1802dc]=0x200ce6e0
00180040 a74a       ldr      r2, [pc, #0x29c] ; literal[0x1802e0]=0x234bc4
00180042 329c       ldr      r4, [sp, #0xc8]
00180044 469b       ldr      r3, [sp, #0x118]
00180046 3046       mov      r0, r6
00180048 2146       mov      r1, r4
0018004a 00f71bfb   bl       #0x80684
0018004e a548       ldr      r0, [pc, #0x294] ; literal[0x1802e4]=0x2301a0
00180050 4946       mov      r1, sb
00180052 3246       mov      r2, r6
00180054 0830       adds     r0, #8
00180056 3060       str      r0, [r6]
00180058 06f13000   add.w    r0, r6, #0x30
0018005c 33f7b0fd   bl       #0xb3bc0
00180060 ddf814b1   ldr.w    fp, [sp, #0x114]
00180064 3565       str      r5, [r6, #0x50]
```

## general_consumer_vtable: 0x243004–0x243024 (exclusive)

```text
00 00 00 00 00 00 00 00 01 95 0e 00 03 95 0e 00 09 95 0e 00 15 95 0e 00 4d 9a 0e 00 95 9a 0e 00
```
