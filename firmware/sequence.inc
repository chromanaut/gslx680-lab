! Build 16 scan settings from two descending five-bit fields.
! SEQUENCE specifies how many stores to issue. Keep both loops in every probe.
! Entries 0-6 lower bits 4:0 from 25 to 19. Set bit 13 after the first entry.
    mov (15 * 32 + 25), %l0
.if SEQUENCE >= 1
    st %l0, [%g4 + 0xa0]
.else
    nop
.endif
    sethi %hi(0x2000), %l1
    or %l0, %l1, %l0
    add %g4, 0xa4, %l2
    mov 6, %l3
low_field:
    sub %l0, 1, %l0
.if SEQUENCE >= 7
    st %l0, [%l2]
.else
    nop
.endif
    subcc %l3, 1, %l3
    bne low_field
    add %l2, 4, %l2

! Entries 7-13 lower bits 9:5 from 26 to 20.
    sethi %hi(0x4000), %l0
    or %l0, (26 * 32 + 15), %l0
    mov 7, %l3
high_field:
.if SEQUENCE >= 14
    st %l0, [%l2]
.else
    nop
.endif
    sub %l0, 32, %l0
    subcc %l3, 1, %l3
    bne high_field
    add %l2, 4, %l2

! Entries 14 and 15 use the two remaining endpoints.
    sethi %hi(0x7000), %l0
    or %l0, (15 * 32 + 26), %l0
.if SEQUENCE >= 15
    st %l0, [%g4 + 0xd8]
.else
    nop
.endif
    mov (19 * 32 + 15), %l0
.if SEQUENCE >= 16
    st %l0, [%g4 + 0xdc]
.else
    nop
.endif
