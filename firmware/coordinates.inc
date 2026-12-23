! %l1 counts accepted index changes after warm-up. Average 2^BASELINE_SHIFT per
! buffer in two arrays of word sums, A at 4e80, B at 5100.
.ifdef RECOVERY
    sethi %hi(0x3000), %l2
    cmp %l1, 1
    bne recovery_ready
.ifdef COMBINED
    mov 580, %o0                 ! also clear both IDs and the previous IRQ state
.else
    mov 568, %o0
.endif
recovery_init:
    subcc %o0, 4, %o0
    bne recovery_init
    st %g0, [%l2 + %o0]
.ifdef PAUSE_RECOVERY
    pause_init
.endif
recovery_ready:
.endif
    mov 640, %o0
evict:
    subcc %o0, 32, %o0
    bne evict
    ld [%o0 + 0x780], %o1

    mov %l4, %o0
    andcc %l3, 1, %g0
    bne selected
    mov %g2, %o1
    mov %l5, %o0
    add %g2, 640, %o1
selected:
    and %l1, 7, %o2
    umul %o2, 320, %o2
    sethi %hi(0x5400), %g6       ! eight 320-byte verification slots
    add %g6, %o2, %g6
    st %g0, [%g6]                ! invalidate before reuse
    add %g6, 12, %o2
.ifdef DUAL_REPLAY
    ! Sixteen 284-byte grids at 0xc00. Scan 65 selects grid zero.
    sub %l1, 65, %l2
    and %l2, 15, %l2
    umul %l2, 284, %l2
    add %l2, 0xc00, %l2
.endif
.ifdef COMBINED_REPLAY
    ! Grid 0 once, grid 1 five times, then cycle through grids 2..17.
    ! Use %o6 so %l2 still points at the lift corrections.
    sub %l1, 71, %o6
    cmp %o6, 0
    bge combined_cycle
    cmp %l1, 65
    ble combined_grid
    mov 0, %o6
    ba combined_grid
    mov 1, %o6
combined_cycle:
    and %o6, 15, %o6
    add %o6, 2, %o6
combined_grid:
    umul %o6, 284, %o6
    add %o6, 0xc00, %o6
.endif
.ifdef FIXED_INPUT
    fixed_input
.endif
.ifdef SINGLE_RECOVERY
    ld [%l2 + 580], %l0
.endif
    mov 0, %l6                   ! channel
    mov 0, %l7                   ! signed sum
    mov 0, %i0                   ! strongest delta
    mov 0, %i1                   ! peak channel
channel:
    sll %l6, 1, %o3
    xor %o3, 2, %o3              ! low half of each word is the even channel
    lduh [%o0 + %o3], %o4
.ifdef BOUNDARY
    boundary_sample
.endif
    cmp %l1, 2
    ble accumulate
    mov 0, %o5
    ld [%o1], %o5
    cmp %l1, BASELINE_SCANS
    bg difference
    nop
accumulate:
.ifdef SECOND_BASELINE
    second_update
.else
    add %o5, %o4, %o5
.ifdef PAIRED_BASELINE
    paired_adjust
.endif
.endif
    ba advance
    st %o5, [%o1]
difference:
    add %o5, (1 << (BASELINE_SHIFT - 1)), %o5
    srl %o5, BASELINE_SHIFT, %o5
    sub %o4, %o5, %o4
.ifdef DUAL_REPLAY
    ldsh [%l2 + %o3], %o4
.endif
.ifdef COMBINED_REPLAY
    ldsh [%o6 + %o3], %o4
.endif
.ifdef FIXED_INPUT
    ldsh [%o6 + %o3], %o4
.endif
    ! Publish whole words. Halfword stores duplicated the last value on I2C.
    andcc %l6, 1, %g0
    be even
    sll %o4, 16, %i3
    or %i3, %i2, %i3
    st %i3, [%o2 + %o3]
even:
    srl %i3, 16, %i2             ! save low half for the next odd channel
.ifdef RECOVERY
    sll %l6, 2, %o3
    ld [%l2 + %o3], %o5
.ifdef SINGLE_RECOVERY
    ! Even a suppressed corrected peak vetoes the one-scan follow-up.
    add %o4, %o5, %o5
.ifdef RISE
    cmp %l6, 140
    be single_max
    cmp %o5, %l7
    ble single_max
    nop
    mov %l6, %i4
    mov %o5, %l7
.else
    cmp %o5, %l7
    bg,a single_max
    mov %o5, %l7
.endif
single_max:
    cmp %l0, 0
    be,a single_level
    mov %o5, %o4
single_level:
.else
    add %o4, %o5, %o4
.endif
.else
    add %l7, %o4, %l7
.endif
.ifdef SEPARATE_BEZEL
    cmp %l6, 140                 ! leave the last delta in %o4, outside the screen peak
    be advance
    nop
.endif
    cmp %o4, %i0
    ble advance                  ! first maximum in raw channel order
    nop
    mov %o4, %i0
    mov %l6, %i1
advance:
    add %o1, 4, %o1
    add %l6, 1, %l6
    cmp %l6, 141
    bl channel
    nop

    lduh [%g3 + 0x48], %l0
    cmp %l0, %l3
    bne stopped
    nop
    cmp %l1, BASELINE_SCANS
.ifdef BOOT_TIMING
    bl wait_index
    add %g7, 4, %o0
    be,a wait_index
    st %o0, [%g1 + 48]           ! B0 = 47534c39 after the last baseline sample
.else
    ble wait_index
    nop
.endif

    st %i2, [%o2 + 280]          ! channel 140 and zero padding
.ifdef SEPARATE_BEZEL
    cmp %o4, 180
    bl bezel_ready
    mov 0, %l6
    sethi %hi(0x80000000), %l6   ! keep the flag across the centroid calculation
bezel_ready:
.endif
.ifdef RISE
    check_rise
.endif
    cmp %i0, 180
    bl publish
    mov 0, %l0                   ! clear
.ifndef SEPARATE_BEZEL
    cmp %o4, %i0                 ! channel 140 wins ties
    be publish
    mov -1, %l0                  ! bezel
.endif

.ifdef DUAL
    call centroid
    nop
    ba publish
    nop
centroid:
.endif
    ! Convert the peak index to a bottom-up row and an interleaved column.
    wr %g0, %g0, %y
    mov 0, %i2                   ! weight
    mov 0, %i3                   ! horizontal moment
    mov 0, %i4                   ! vertical moment
    udiv %i1, 10, %i5
    umul %i5, 10, %o0
    sub %i1, %o0, %i6
    sll %i6, 1, %i6
    cmp %i6, 10
    bl columns_ready
    nop
    sub %i6, 9, %i6
columns_ready:
    sub %i5, 1, %o0
row:
    cmp %o0, 14
    bgeu next_row                ! also skips -1
    sub %i6, 1, %o1
column:
    cmp %o1, 10
    bgeu next_column
    srl %o1, 1, %o3
    andcc %o1, 1, %g0
    be offset
    umul %o0, 10, %o5
    add %o3, 5, %o3
offset:
    add %o5, %o3, %o3
    sll %o3, 1, %o3
    xor %o3, 2, %o3
    ldsh [%o2 + %o3], %o4
.ifdef RECOVERY
.ifdef SINGLE_RECOVERY
    ld [%l2 + RAW_SELECTOR], %o5
    cmp %o5, 0
    bne single_weight
    nop
.endif
    xor %o3, 2, %o3
    sll %o3, 1, %o3
    ld [%l2 + %o3], %o5
    add %o4, %o5, %o4
.endif
.ifdef SINGLE_RECOVERY
single_weight:
.endif
    subcc %o4, 64, %o4
    ble next_column
    mov 13, %o5
    sub %o5, %o0, %o5            ! down from the top
    umul %o4, %o1, %o3
    umul %o4, %o5, %o5
    add %i2, %o4, %i2
    add %i3, %o3, %i3
    add %i4, %o5, %i4
next_column:
    cmp %o1, %i6
    ble column
    add %o1, 1, %o1
next_row:
    cmp %o0, %i5
    ble row
    add %o0, 1, %o0

    ! An accepted peak contributes positive weight. Fail closed on a bad read.
    cmp %i2, 0
    be stopped
    nop
    ! Round to the nearest sensor unit, then add half a cell.
    wr %g0, %g0, %y
    srl %i2, 1, %o3
    sll %i3, 6, %i3
    sll %i4, 6, %i4
    add %i3, %o3, %i3
    add %i4, %o3, %i4
    udiv %i3, %i2, %i3
    ! Reset the high dividend and separate the two divides.
    wr %g0, %g0, %y
    nop
    nop
    nop
    udiv %i4, %i2, %i4
    add %i3, 32, %i3
    add %i4, 32, %i4
    sll %i3, 16, %l0
    or %l0, %i4, %l0
.ifdef DUAL
    retl
    nop
.endif

publish:
.ifdef SEPARATE_BEZEL
    or %l0, %l6, %l0
.endif
.ifdef RECOVERY
.include "recovery.inc"
.endif
.ifdef MISSING_RELEASE
    ! Replace the calculated point for this test only. Scans 0..3 of
    ! each group report (320, 448), then the report stays clear.
    andcc %l1, 28, %g0
    bne synthetic_done
    mov 0, %l0
    sethi %hi(0x014001c0), %l0
    or %l0, %lo(0x014001c0), %l0
synthetic_done:
.endif
.ifdef LIVE_PEAKS
.ifdef COMBINED
    st %l0, [%g6 + 4]
    ! Peak detection only sees the glass. Keep Home in the original slot.
    sll %l0, 1, %l0
    srl %l0, 1, %l0
.endif
    ba peak_scan
    nop
peak_return:
.ifdef COMBINED
    ld [%g6 + 4], %l0
.endif
.endif
    st %l7, [%g6 + 8]
    st %l0, [%g6 + 4]
    st %l1, [%g6]
.ifdef DRIFT
.include "drift.inc"
.endif
.ifdef COMBINED
    ba combined_report
    nop
combined_return:
.else
    st %g0, [%g1]                ! invalidate the host pair while updating
    st %l0, [%g1 + 4]
    st %l1, [%g1]
.endif
.ifdef DRIFT
.ifdef SEPARATE_BEZEL
    add %g7, BEZEL_SIGNATURE, %o0
.else
    add %g7, 3, %o0              ! 47534c38
.endif
.else
.ifdef RECOVERY
    add %g7, LIFT_SIGNATURE, %o0
.else
.ifdef LIVE_PEAKS
    add %g7, PEAK_SIGNATURE, %o0
.else
    add %g7, 2, %o0              ! 47534c37
.endif
.endif
.endif
    st %o0, [%g1 + 48]
.ifdef IRQ
    st %l1, [%g1 + 52]
.ifdef PERIODIC
    andcc %l1, 7, %g0
    bne wait_index
    nop
.else
.ifdef MISSING_RELEASE
.set OMIT_RELEASE_IRQ, 1
.endif
.ifdef OMIT_RELEASE_IRQ
    orcc %l0, %g0, %g0           ! omit the first clear pulse
.else
    orcc %l0, %o7, %g0           ! include one release after a contact
.endif
    be wait_index
    mov %l0, %o7
.endif
    mov 1, %o0
    st %o0, [%i7 + 0x20]
.ifdef SECONDARY_TIMING
    st %o0, [%g6 + 316]
.endif
    mov 3508, %o0                ! about 1 ms on the Lite
pulse:
    subcc %o0, 1, %o0
    bne pulse
    nop
    ba wait_index
    st %g0, [%i7 + 0x20]
.else
    ba wait_index
    st %l1, [%g1 + 52]
.endif
