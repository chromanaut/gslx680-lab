.macro check_rise
.ifdef SNAPSHOTS
    snapshot_step
.endif
.ifdef SNAPSHOT_SUPPORT
    support_init
.endif
! Experiment 125. Ordinary points keep their raw weights after a pause.
! Only a confirmed extra point can use the resumed shifts. Both the
! centroid and second-peak search consult the same selector at 3000+588.
! Input: %i0/%i1 ordinary peak/channel, %l7/%i4 corrected screen peak/channel.
! Preserve %l6 (Home) and %l7 (also used to veto the follow-up).
.ifdef SECONDARY
    mov -1, %o0
    st %o0, [%l2 + 592]
.endif
    ld [%l2 + 580], %o0
    cmp %i0, 180
    bge rise_hold
    st %o0, [%l2 + 588]
    cmp %l7, 180
    bl rise_clear
    nop

    ! A resumed shift requires five preceding clear scans, so the
    ! reference at 2c00 is initialized before any corrected proposal.
    ! Compute the physical 3x3 bounds around the corrected peak.
rise_bounds:
    umul %i4, 205, %o2
    srl %o2, 11, %o2
    umul %o2, 10, %o3
    sub %i4, %o3, %o3
    sll %o3, 1, %o3
    cmp %o3, 10
    bge,a rise_column
    sub %o3, 9, %o3
rise_column:
    sub %o2, 1, %o0
    add %o2, 1, %o2
    add %o3, 1, %o3
    sethi %hi(0xfffe0000), %i3  ! strongest unshifted neighbor
    mov %i3, %i5                 ! three strongest neighbors
    mov %i3, %i6
    mov %i3, %i1
.ifdef SECONDARY
    cmp %i0, 0
    bl rise_row
    nop
    st %o2, [%l2 + 596]
    st %o3, [%l2 + 600]
.endif
rise_row:
    cmp %o0, 14
    bgeu rise_next_row
    sub %o3, 2, %o1
rise_cell:
    cmp %o1, 10
    bgeu rise_next
    srl %o1, 1, %o4
    andcc %o1, 1, %g0
    bne,a rise_odd
    add %o4, 5, %o4
rise_odd:
    umul %o0, 10, %o5
    add %o4, %o5, %o4
    sll %o4, 1, %o5
    xor %o5, 2, %o5
    add %g6, 12, %o6
    ldsh [%o6 + %o5], %l0
.ifdef SNAPSHOT_SUPPORT
    ld [%l2 + SUPPORT_REF], %o6
.else
    sethi %hi(0x2c00), %o6
.endif
    ldsh [%o6 + %o5], %o6
    sub %l0, %o6, %l0
    cmp %o4, %i4
    be,a rise_next
    sub %l0, 64, %i2             ! peak's upper bound on shared drift
    sll %o4, 2, %o5
    ld [%l2 + %o5], %o5
    cmp %o5, 0
    bne rise_insert
    cmp %l0, %i3
    bg,a rise_insert
    mov %l0, %i3
rise_insert:
.ifdef SECONDARY
    secondary_neighbor
.endif
    cmp %l0, %i5
    ble rise_second
    mov %i5, %o5
    mov %l0, %i5
    mov %o5, %l0
rise_second:
    cmp %l0, %i6
    ble rise_third
    mov %i6, %o5
    mov %l0, %i6
    mov %o5, %l0
rise_third:
    cmp %l0, %i1
    bg,a rise_next
    mov %l0, %i1
rise_next:
    cmp %o1, %o3
    bl rise_cell
    add %o1, 1, %o1
rise_next_row:
    cmp %o0, %o2
    bl rise_row
    add %o0, 1, %o0

.ifdef APPROACH_WAIT
    wait_limit
.endif
    ! Peak and two neighbors must rise by 64, a third by 32.
    sub %i6, 64, %i6
    cmp %i6, %i2
    bl,a rise_limit
    mov %i6, %i2
rise_limit:
    sub %i1, 32, %i1
    cmp %i1, %i2
    bl,a rise_check
    mov %i1, %i2
rise_check:
.ifdef SECONDARY
    cmp %i0, 0
    bl secondary_check
    nop
.endif
.ifdef SNAPSHOT_SUPPORT
    ld [%l2 + SUPPORT_WORD], %o0
    cmp %o0, 2
    be support_check
    nop
.endif
    call rise_median
    sub %i3, 24, %i3
    cmp %o0, 0
    bl rise_clear                ! no partial retry
    cmp %i3, %i2
    bge rise_accept              ! unshifted neighbor already qualifies
    nop
    call rise_median
    mov %i3, %i2
    cmp %o0, 0
    bge rise_accept
    nop
    ! A full rise without independent support gets one more scan using
    ! the same reference, only if the last scan was neither active nor pending.
    ld [%l2 + 584], %o0
    cmp %o0, 0
    be rise_hold
    nop
rise_clear:
    st %g0, [%l2 + 584]
.ifdef APPROACH_WAIT
    wait_clear
.endif
    add %g6, 12, %o0
    sethi %hi(0x2c00), %o1
    mov 280, %o2
rise_copy:
    subcc %o2, 4, %o2
    ld [%o0 + %o2], %o3
    bne rise_copy
    st %o3, [%o1 + %o2]
    ba rise_done
    nop
rise_accept:
.ifdef SECONDARY
    st %i4, [%l2 + 592]
    st %i2, [%l2 + 636]          ! known passing limit for this scan
    sethi %hi(0xfffe0000), %o0
    st %o0, [%l2 + 640]          ! below every possible median
.endif
    mov %l7, %i0
    mov %i4, %i1
    st %g0, [%l2 + 588]
rise_hold:
.ifdef APPROACH_WAIT
    wait_hold
.endif
    mov 1, %o0
    ba rise_done
    st %o0, [%l2 + 584]

! Return nonnegative iff median(raw - reference) <= %i2. Count the
! 140 screen differences at or below the bound. Only a 70/70 split
! needs the mean of the two middle values. Keep their sum exact.
rise_median:
    mov -70, %o0
    sethi %hi(0xfffe0000), %o1   ! largest at or below
    sethi %hi(0x20000), %o2      ! smallest above
    add %g6, 12, %o3
.ifdef SNAPSHOT_SUPPORT
    ld [%l2 + SUPPORT_REF], %o4
.else
    sethi %hi(0x2c00), %o4
.endif
    mov 280, %o5
rise_count:
    sub %o5, 2, %o5
    ldsh [%o3 + %o5], %o6
    ldsh [%o4 + %o5], %l0
    sub %o6, %l0, %o6
    cmp %o6, %i2
    bg rise_above
    cmp %o6, %o1
    bg,a rise_below
    mov %o6, %o1
rise_below:
    ba rise_more
    add %o0, 1, %o0
rise_above:
    cmp %o6, %o2
    bl,a rise_more
    mov %o6, %o2
rise_more:
    cmp %o5, 0
    bne rise_count
    nop
    cmp %o0, 0
    bne rise_return
    add %o1, %o2, %o1
    add %i2, %i2, %o0
    sub %o0, %o1, %o0
rise_return:
    retl
    nop
rise_done:
.ifdef SNAPSHOT_SUPPORT
    support_finish
.endif
    add %g6, 12, %o2
.endm
