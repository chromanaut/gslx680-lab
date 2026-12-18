! Enter after an OEM start and a soft halt. Read the acquisition registers without configuring them.
! Do not enable interrupts or use a stack.
.text
    nop
    nop
    nop
    sethi %hi(0xff030000), %g1
    st %g0, [%g1 + 4]
    sethi %hi(0xffff), %g2
    or %g2, %lo(0xffff), %g2
    st %g2, [%g1 + 16]
    sethi %hi(0xff060000), %g1   ! host window
    mov 1, %g4
    st %g4, [%g1 + 48]
    sethi %hi(0xff050000), %g2   ! acquisition registers
    sethi %hi(0x6000), %g3
    ! Snapshot the four address slots once, before publishing the signature.
    ld [%g2 + 128], %g4
    st %g4, [%g1]
    ld [%g2 + 132], %g4
    st %g4, [%g1 + 4]
    ld [%g2 + 136], %g4
    st %g4, [%g1 + 8]
    ld [%g2 + 140], %g4
    st %g4, [%g1 + 12]
    sethi %hi(0x47534c32), %g4
    or %g4, %lo(0x47534c32), %g4
    st %g4, [%g1 + 48]
    mov 0, %g5
    mov 0, %g6
    lduh [%g2 + 72], %g7
loop:
    ! Keep sampling the original buffer addresses regardless of the slot values.
    lduh [%g2 + 72], %l0
    cmp %l0, %g7
    be same
    add %g5, 1, %g5
    add %g6, 1, %g6
    mov %l0, %g7
same:
    st %g7, [%g1 + 16]
    ld [%g3 - 128], %l1        ! 0x5f80, channels 0 and 1
    st %l1, [%g1 + 20]
    ld [%g3 + 192], %l2        ! 0x60c0, channels 0 and 1
    st %l2, [%g1 + 24]
    st %g6, [%g1 + 56]         ! B8 counts changes in the index
    ba loop
    st %g5, [%g1 + 52]         ! B4 proves the CPU is running even if the index stops
