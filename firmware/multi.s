! Cycle through 32 fixed frames with normal tracking and no scan engine.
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
    mov -64, %l1                 ! cross the 32-bit carry early in the test
multi_next:
    and %l1, 31, %l0
    sll %l0, 3, %l0
    add %l0, 0x800, %l0
    ld [%l0], %o0
    ld [%l0 + 4], %o1
    srl %o1, 31, %l2             ! independent Home input
    sll %o1, 1, %o1
    srl %o1, 1, %o1
    srl %o0, 28, %o2
    sll %o0, 4, %o0
    call assign_ids
    srl %o0, 4, %o0
    mov %l2, %o3
    call publish_multi
    mov %l1, %o4
    st %l1, [%g1 + 52]
    sethi %hi(0x47534c46), %l3
    or %l3, %lo(0x47534c46), %l3
    st %l3, [%g1 + 48]
    sethi %hi(65536), %l3
multi_delay:
    subcc %l3, 1, %l3
    bne multi_delay
    nop
    ba multi_next
    add %l1, 1, %l1

.include "tracking.inc"
.include "multi.inc"
