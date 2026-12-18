! Independent scan setup. No interrupts, stack, analog writes or scan trigger.
! Record the baseline, 14 readbacks and the restored state in 0x4e00..0x4fff.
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
    sethi %hi(0x47534c34), %g3
    or %g3, %lo(0x47534c34), %g3
    st %g3, [%g1 + 48]
    sethi %hi(0xff050000), %g3
    sethi %hi(0x4c00), %g4
    st %g0, [%g4 + 0x1fc]
    mov 0, %g5                  ! heartbeat
    mov 0, %g6                  ! bytes recorded
loop:
    add %g5, 1, %g5
    andcc %g5, %g2, %g0
    bne loop
    st %g5, [%g1 + 52]
    cmp %g6, 512
    bgeu loop
    add %g4, %g6, %g7

    st %g5, [%g7 + 0x200]
    lduh [%g3 + 0x48], %o0
    st %o0, [%g7 + 0x204]
    ld [%g3 + 0x04], %l0
    ld [%g3 + 0x40], %l1
    ld [%g3 + 0x80], %l2
    ld [%g3 + 0x84], %l3
    ld [%g3 + 0x88], %l4
    ld [%g3 + 0x8c], %l5
    ! Use paired transfers only in aligned RAM, never on peripheral registers.
    std %l0, [%g7 + 0x208]
    std %l2, [%g7 + 0x210]
    std %l4, [%g7 + 0x218]
    add %g6, 32, %g6
    st %g6, [%g4 + 0x1fc]
    cmp %g6, 480
    be restore_words
    cmp %g6, 32
    bne loop
    nop

    ! After the first record, preserve every bit outside the two size fields.
    andn %l0, 31, %l0
    or %l0, 5, %l0
    andn %l1, 2047, %l1
    or %l1, 75, %l1
    sethi %hi(0x6000), %l2
    add %l2, 192, %l3
    sub %l2, 128, %l2
    mov %l2, %l4
    ba write_words
    mov %l3, %l5
restore_words:
    ! After record 15, restore the words saved in record 1.
    ldd [%g4 + 0x208], %l0
    ldd [%g4 + 0x210], %l2
    ldd [%g4 + 0x218], %l4
write_words:
    st %l0, [%g3 + 0x04]
    st %l1, [%g3 + 0x40]
    st %l2, [%g3 + 0x80]
    st %l3, [%g3 + 0x84]
    st %l4, [%g3 + 0x88]
    ba loop
    st %l5, [%g3 + 0x8c]
