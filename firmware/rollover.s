! Alternate across the Lite's failed carry without running the scan engine.
.text
    nop
    nop
    nop
    sethi %hi(0xff030000), %g1
    st %g0, [%g1 + 4]
    sethi %hi(0xffff), %g2
    or %g2, %lo(0xffff), %g2
    st %g2, [%g1 + 16]

    sethi %hi(0xff060000), %g1
    sethi %hi(0x47534c42), %g2
    or %g2, %lo(0x47534c42), %g2
    st %g2, [%g1 + 48]
    sethi %hi(0xa3ff), %g2
    or %g2, %lo(0xa3ff), %g2
loop:
    st %g2, [%g1 + 52]           ! B4 only ever receives A3FF or A400
    sethi %hi(65536), %g3
delay:
    subcc %g3, 1, %g3
    bne delay
    nop
    ba loop
    xor %g2, 0x7ff, %g2
