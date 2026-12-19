! Time a fixed two-contact workload on top of the live bezel5 clear-scan path.
! The extra work is before acquisition so the normal index check covers it.
.set SCAN_BUDGET, 1
.include "bezel5.s"

! Preserve the scan loop, IRQ state and pending index in %l0.
budget_sample:
    add %l3, 1, %o0
    and %o0, 3, %o0
    cmp %l0, %o0
    bne stopped
    sub %l1, 72, %o0
    cmp %o0, -1
    bl budget_return
    sll %o0, 4, %o0
    sethi %hi(0x3800), %l6
    add %l6, %o0, %l6
    cmp %o7, 0                   ! an active report would also add an IRQ pulse
    bne stopped
    cmp %l1, 72
    bl budget_next
    nop
    st %l1, [%l6]
    st %l2, [%l6 + 4]           ! remaining polls at end of the measured interval
    cmp %l1, 215
    be budget_done
    nop
budget_next:
    add %l6, 16, %l6
    st %g0, [%l6 + 8]
    st %g0, [%l6 + 12]
    add %l1, 1, %o0
    cmp %o0, 200
    bl budget_phase
    sub %o0, 72, %o1
    ! Scans 200..215 calibrate a nearly empty wait with the same logging.
    mov %l0, %l3
    ba wait_index
    mov %o0, %l1
budget_done:
    st %g5, [%g4]
    st %l1, [%g1 + 52]
    add %g7, 11, %o0
    st %o0, [%g1 + 48]           ! 47534c40, log frozen
budget_idle:
    ba budget_idle
    nop

budget_phase:
    ! Rotate by one slot each group of four, covering every scan index.
    srl %o1, 2, %l7
    add %l7, %o1, %l7
    andcc %l7, 3, %l7
    be budget_return             ! 0: control, ordinary clear scan
    sethi %hi(0x2000), %g6

    ! Histogram of 140 signed words. Clamp tails into bins -64 and +64.
    mov 516, %o0
hist_clear:
    subcc %o0, 4, %o0
    bne hist_clear
    st %g0, [%g6 + %o0]
    mov 0, %o0
hist_fill:
    ld [%o0 + 0xc00], %o1
    add %o1, 64, %o1
    cmp %o1, 0
    bl,a hist_low
    mov 0, %o1
hist_low:
    cmp %o1, 128
    bg,a hist_high
    mov 128, %o1
hist_high:
    sll %o1, 2, %o1
    ld [%g6 + %o1], %o2
    add %o0, 4, %o0
    add %o2, 1, %o2
    cmp %o0, 560
    bl hist_fill
    st %o2, [%g6 + %o1]
    mov 0, %o0
    mov 70, %o1
hist_rank:
    ld [%g6 + %o0], %o2
    subcc %o1, %o2, %o1
    bg hist_rank
    add %o0, 4, %o0
    ! This fixture must have both middle ranks in the same bin.
    be stopped
    srl %o0, 2, %i6
    sub %i6, 65, %i6
    st %i6, [%l6 + 8]

    ! 28 alternating-column groups. The input and scratch grids are upright.
    sethi %hi(0x2400), %g6
    mov 0, %i0
    mov 0, %i5                   ! rolling check on the corrected values
quiet_group:
    mov %i0, %o0
    add %i0, 40, %o1
    mov 0, %o2
    mov 0, %o3
quiet_sum:
    ld [%o0 + 0xc00], %o4
    sub %o4, %i6, %o5
    add %o5, 16, %o5
    cmp %o5, 32
    bgu quiet_skip
    add %o0, 8, %o0
    add %o2, %o4, %o2
    add %o3, 1, %o3
quiet_skip:
    cmp %o0, %o1
    bl quiet_sum
    nop
    cmp %o3, 2
    bl quiet_write
    mov %i6, %o5
    ! All qualifying values in a given group are equal for this input.
    sra %o2, 31, %o4
    wr %o4, 0, %y
    nop
    nop
    nop
    sdiv %o2, %o3, %o5
quiet_write:
    mov %i0, %o0
quiet_cell:
    ld [%o0 + 0xc00], %o4
    sll %i5, 5, %o2
    sub %o4, %o5, %o4
    add %i5, %o2, %i5
    st %o4, [%g6 + %o0]
    add %o0, 8, %o0
    cmp %o0, %o1
    bl quiet_cell
    add %i5, %o4, %i5
    andcc %i0, 4, %g0
    be,a quiet_advance
    add %i0, 4, %i0
    add %i0, 36, %i0
quiet_advance:
    cmp %i0, 560
    bl quiet_group
    nop
    cmp %l7, 1
    be budget_return             ! 1: local correction only
    st %i5, [%l6 + 12]

    ! Fixed peaks and four eligible centers per peak. No search or tracking.
    ! %i0,%i1 top-left column,row. %i2 top strength minus 64.
    mov 5, %i0
    mov 9, %i1
    mov 380, %o0
    mov 8, %o6                   ! result offset
budget_point:
    ld [%g6 + %o0], %i2
    mov 0, %i3                   ! votes
    mov 0, %i4                   ! weighted x
    mov 0, %i5                   ! weighted y
    mov 0, %i6                   ! center 0..3
    sub %i2, 64, %i2
budget_window:
    and %i6, 1, %o0
    add %o0, %i0, %o0
    srl %i6, 1, %o1
    add %o1, %i1, %o1
    umul %o1, 10, %o2
    add %o2, %o0, %o2
    sll %o2, 2, %o2
    ld [%g6 + %o2], %l2
    sub %l2, %i2, %l2
    add %o2, %g6, %o2
    sub %o0, 1, %o0
    sub %o1, 1, %o1
    mov 0, %o3                   ! total
    mov 0, %o4                   ! x moment
    mov 0, %o5                   ! y moment
    ! Walk three rows. Use absolute cell indices to include edge offsets.
    mov 3, %l3                   ! restore previous scan index before returning
budget_row:
    mov 3, %l4                   ! restore buffer A before returning
budget_column:
    ld [%o2 - 44], %l5
    subcc %l5, 64, %l5
    ble budget_skip
    add %o2, 4, %o2
    add %o3, %l5, %o3
    umul %l5, %o0, %g6
    umul %l5, %o1, %l5
    add %o4, %g6, %o4
    add %o5, %l5, %o5
budget_skip:
    subcc %l4, 1, %l4
    bne budget_column
    add %o0, 1, %o0
    sub %o0, 3, %o0
    add %o2, 28, %o2
    subcc %l3, 1, %l3
    bne budget_row
    add %o1, 1, %o1
    sethi %hi(0x2400), %g6
    wr %g0, %g0, %y
    srl %o3, 1, %o0
    sll %o4, 6, %o4
    sll %o5, 6, %o5
    add %o4, %o0, %o4
    add %o5, %o0, %o5
    udiv %o4, %o3, %o4
    wr %g0, %g0, %y
    add %o4, 32, %o4
    cmp %l7, 2
    nop
    udiv %o5, %o3, %o5
    be budget_pack               ! 2: one centroid per contact
    add %o5, 32, %o5
    umul %o4, %l2, %o4
    umul %o5, %l2, %o5
    add %i3, %l2, %i3
    add %i4, %o4, %i4
    add %i5, %o5, %i5
    add %i6, 1, %i6
    cmp %i6, 4
    bl budget_window
    nop
    ! 3: blend four windows per contact. No half ties in this fixture.
    wr %g0, %g0, %y
    srl %i3, 1, %o0
    add %i4, %o0, %i4
    add %i5, %o0, %i5
    udiv %i4, %i3, %o4
    wr %g0, %g0, %y
    nop
    nop
    nop
    udiv %i5, %i3, %o5
budget_pack:
    sll %o4, 16, %o4
    or %o4, %o5, %o4
    st %o4, [%l6 + %o6]
    cmp %o6, 12
    be budget_restore
    mov 12, %o6
    mov 3, %i0
    mov 3, %i1
    ba budget_point
    mov 132, %o0
budget_restore:
    sub %l0, 1, %l3
    and %l3, 3, %l3
    sethi %hi(0x6000), %l4
    sub %l4, 128, %l4
    ba budget_return
    add %l4, 320, %l5

    .org 0xc00
    .rept 2
    .word 6,-5,6,-5,6,-5,6,-5,6,-5
    .endr
    .word 6,-5,  6,125,166,-5,6,-5,6,-5
    .word 6,-5,106,504,488,88,6,-5,6,-5
    .word 6,-5, 86,478,470,80,6,-5,6,-5
    .word 6,-5,  6, 90,110,-5,6,-5,6,-5
    .rept 2
    .word 6,-5,6,-5,6,-5,6,-5,6,-5
    .endr
    .word 6,-5,6,-5,  6,130, 81, -5,6,-5
    .word 6,-5,6,-5,160,600,584, 95,6,-5
    .word 6,-5,6,-5,126,590,570,115,6,-5
    .word 6,-5,6,-5,  6, 90, 99, -5,6,-5
    .rept 2
    .word 6,-5,6,-5,6,-5,6,-5,6,-5
    .endr
