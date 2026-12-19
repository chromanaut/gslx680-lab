! Replay coordinates in sequence without starting the scan engine.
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
    mov 0, %i0
    mov 0, %i1
    mov 0x800, %l0                ! 134 pages of 16 frames each
    mov 2144, %l1
next_frame:
    ld [%l0], %o0
    ld [%l0 + 4], %o1
    srl %o0, 28, %o2              ! total peak count, even if more than two
    sll %o0, 4, %o0
    call assign_ids
    srl %o0, 4, %o0
    sll %o2, 28, %o2
    or %o1, %o2, %o1              ! keep both input coordinates for verification
    st %o1, [%l0 + 4]
    subcc %l1, 1, %l1
    bne next_frame
    add %l0, 8, %l0

    mov 2144, %l1
    st %l1, [%g1 + 52]
    sethi %hi(0x47534c45), %l1
    or %l1, %lo(0x47534c45), %l1
    st %l1, [%g1 + 48]            ! publish only after the last store
done:
    ba done
    nop

.include "tracking.inc"
