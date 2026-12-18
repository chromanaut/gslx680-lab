! Boot without a stack, traps, or the analog front end.
.text
    nop
    nop
    nop
    sethi %hi(0xff030000), %g1
    st %g0, [%g1 + 4]
    sethi %hi(0xffff), %g2
    or %g2, %lo(0xffff), %g2
    st %g2, [%g1 + 16]

! The host sees the signature at B0 and the count at B4.
    sethi %hi(0xff060000), %g1
    sethi %hi(0x47534c31), %g2
    or %g2, %lo(0x47534c31), %g2
    st %g2, [%g1 + 48]
    mov 0, %g2
loop:
    add %g2, 1, %g2
    st %g2, [%g1 + 52]
    ba loop
    nop
