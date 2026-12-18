! Page zero after OEM processing stops. Reuse the sampler still at 0x4d80.
.text
    nop
    nop
    nop
    sethi %hi(0xff030000), %g1
    st %g0, [%g1 + 4]
    sethi %hi(0xffff), %g2
    or %g2, %lo(0xffff), %g2
    st %g2, [%g1 + 16]
    sethi %hi(0x4c00), %g3
    st %g0, [%g3 + 0x1fc]      ! discard the previous capture on each start
    sethi %hi(0xff060000), %g1
    sethi %hi(0x47534c33), %g4
    or %g4, %lo(0x47534c33), %g4
    st %g4, [%g1 + 48]
    mov 0, %g5
loop:
    add %g5, 1, %g5
    andcc %g5, %g2, %g0
    bne loop
    st %g5, [%g1 + 52]         ! B4 advances even after the sampler fills up
    jmpl %g3 + 0x180, %o7
    st %g5, [0x500]            ! reuse the frame counter for the heartbeat
    ba loop
    nop
