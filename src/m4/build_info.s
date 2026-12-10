@ build_info.s - HX Edit's editor service gets command CMD (tools/usb_commands.py): what this build has. Its reply's result is the
@ map tools/features/build_info.py packs when it builds the firmware, {0: version, 1: [features], 2: NAM A2 Lite's slots,
@ 3: {setting: value}, 4: {setting: [ID, max]}}, with each setting's value read now, through HXTRA_SETTING_GET, into its uint32.
@ Params nil read it. Params {ID: value, ...} first set those settings, as the unit's own knob would (HXTRA_SETTING_SET), then
@ read it: an ID that is not one of this build's HXtra settings, a value above its max, or anything else gets the error reply,
@ and no stock setting is ever set. tools/features/build_info.py chains build_info_register after the editor's registrations at boot.
.syntax unified
.thumb
.include "hxtra.inc"
.include "usb.inc"                  @ CMD: this feature's line in tools/usb_commands.py
.equ USB_REGISTER, 0x28e165f1       @ (command, &{first, then, 0}): the editor service's command table
.equ USB_NO_PARAMS, 0x28e19205      @ () -> 0: the commands' second step, unused
.equ USB_REPLY, 0x28e15b31          @ (stream, seq, status, result, [sp] its bytes): a whole reply
.equ USB_BAD, -3                    @ a handler's answer that gets the editor service's error reply

build_info_register:                @ after the editor registers its commands at boot: CMD too
    push {r4, lr}
    sub sp, #16
    adr.w r0, build_info_cmd
    orr r0, r0, #1
    ldr r1, =USB_NO_PARAMS
    movs r2, #0
    str r0, [sp, #4]
    str r1, [sp, #8]
    str r2, [sp, #12]
    movs r0, #CMD
    add r1, sp, #4
    ldr r3, =USB_REGISTER
    blx r3
    add sp, #16
    pop {r4, pc}

build_info_cmd:                     @ r0 the editor's stream, r1 the request {+0 bytes, +4 count, +8 the params' offset, +0xc seq}
    push {r4-r10, lr}
    sub sp, #8                      @ [sp] the reply's bytes
    mov r4, r0
    mov r5, r1
    ldr r6, [r5]
    ldr r7, [r5, #4]
    add r7, r6                      @ the end
    ldr r0, [r5, #8]
    add r6, r0                      @ the params
    cmp r6, r7
    bhs 6f                          @ none: read
    ldrb r0, [r6]
    cmp r0, #0xc0
    beq 6f                          @ nil: read
    adds r6, #1
    and r1, r0, #0xf0
    cmp r1, #0x80
    bne 9f                          @ not a fixmap
    and r10, r0, #0xf               @ its entries
3:  cmp r10, #0
    beq 6f
    bl bi_uint
    cbnz r1, 9f
    mov r8, r0                      @ the ID
    bl bi_uint
    cbnz r1, 9f
    mov r9, r0                      @ the value
    adr.w r2, build_info_slots
    ldr r3, =SLOTS
4:  cmp r3, #0
    beq 9f                          @ not one of this build's settings
    ldr r0, [r2, #4]
    cmp r0, r8
    beq 5f
    adds r2, #16
    subs r3, #1
    b 4b
5:  ldr r0, [r2, #8]
    cmp r9, r0
    bhi 9f                          @ above its max
    mov r0, r8
    mov r1, r9
    bl hxtra_setting_set
    sub r10, r10, #1
    b 3b
9:  mvn r0, #2                      @ USB_BAD
    add sp, #8
    pop {r4-r10, pc}
6:  adr.w r6, build_info_slots
    adr.w r7, build_info_reply
    ldr r8, =SLOTS                  @ info.inc comes last, so its numbers come from the pool
1:  cmp r8, #0
    beq 2f
    ldmia r6!, {r0-r3}              @ offset, ID, max, default
    mov r9, r0
    mov r0, r1
    mov r1, r2
    mov r2, r3
    bl hxtra_setting_get
    rev r0, r0                      @ a uint32 is big-endian
    str r0, [r7, r9]                @ unaligned: the M4 takes it
    sub r8, r8, #1
    b 1b
2:  ldr r0, =REPLY_LEN
    str r0, [sp]
    mov r0, r4
    ldrh r1, [r5, #0xc]
    movs r2, #0
    mov r3, r7
    ldr r12, =USB_REPLY
    blx r12
    add sp, #8
    pop {r4-r10, pc}

bi_uint:                            @ the unsigned int at r6 (r7 the end), fixint, uint8 or uint16: r0 it, r6 past it, r1 0; else r1 1
    movs r1, #1
    cmp r6, r7
    bhs 2f
    ldrb r0, [r6], #1
    cmp r0, #0x80
    blo 1f
    cmp r0, #0xcc
    bne 3f
    cmp r6, r7
    bhs 2f
    ldrb r0, [r6], #1
    b 1f
3:  cmp r0, #0xcd
    bne 2f
    adds r2, r6, #2
    cmp r2, r7
    bhi 2f
    ldrb r0, [r6], #1
    ldrb r2, [r6], #1
    orr r0, r2, r0, lsl #8
1:  movs r1, #0
2:  bx lr

.ltorg
HXTRA_SETTING_GET
HXTRA_SETTING_SET
.include "info.inc"
