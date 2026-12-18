! %l2 points to 141 positive corrections at 3000. Word 141 is zero
! while looking for a lift, the commit scan on success, or -1 if closed.
! Keep the original signed differences in all eight verification slots.
    ld [%l2 + 564], %i1
    cmp %i1, 0
    bne recovery_end
    cmp %l0, 0
    bne recovery_close           ! never adjust after a reported contact
    cmp %l1, (BASELINE_SCANS + LIFT_WINDOW)
    bg recovery_close
    cmp %l1, (BASELINE_SCANS + LIFT_SCANS)
    bl recovery_end              ! need a complete post-baseline history
    nop

    mov 0, %i2                   ! number of qualifying channels
    mov 0, %l6
recovery_channel:
    sll %l6, 1, %o0
    xor %o0, 2, %o0
    add %o0, 12, %o0
    ldsh [%g6 + %o0], %o1
    cmp %o1, -180
    bg recovery_next
    sethi %hi(0x5400), %o2
    add %o2, %o0, %o2
    mov LIFT_SCANS, %o3
    mov %o1, %o4                 ! minimum
    mov %o1, %o5                 ! maximum
recovery_sample:
.if LIFT_SCANS == 8
    ldsh [%o2], %o1
.else
    ! Slot zero is not necessarily the oldest. Visit scan - 5 through
    ! scan, wrapping at eight slots and skipping the two stale entries.
    add %l1, 1, %i3
    sub %i3, %o3, %i3
    and %i3, 7, %i3
    umul %i3, 320, %i3
    ldsh [%o2 + %i3], %o1
.endif
    cmp %o1, -180
    bg recovery_next
    cmp %o1, -1536
    bl recovery_next
    cmp %o1, %o4
    bl,a recovery_min
    mov %o1, %o4
recovery_min:
    cmp %o1, %o5
    bg,a recovery_max
    mov %o1, %o5
recovery_max:
    subcc %o3, 1, %o3
    bne recovery_sample
.if LIFT_SCANS == 8
    add %o2, 320, %o2
.else
    nop
.endif

    sub %o5, %o4, %o0
    cmp %o0, 64
    bg recovery_next
    sll %l6, 2, %o0
    sub %g0, %o5, %o5
    sub %o5, 64, %o5             ! leave a noise margin
    st %o5, [%l2 + %o0]
    add %i2, 1, %i2
recovery_next:
    add %l6, 1, %l6
    cmp %l6, 141
    bl recovery_channel
    nop

    cmp %i2, 0
    be recovery_end
    cmp %i2, 1
    be recovery_clear            ! isolated channel, keep looking
    cmp %i2, 12
    ble,a recovery_commit
    mov %l1, %i1
    mov -1, %i1                  ! reject a widespread drop
recovery_clear:
    mov 564, %o0
recovery_zero:
    subcc %o0, 4, %o0
    bne recovery_zero
    st %g0, [%l2 + %o0]
    ba recovery_commit
    nop
recovery_close:
    mov -1, %i1
recovery_commit:
    st %i1, [%l2 + 564]
recovery_end:
    sll %i1, 16, %l7             ! replace slot sum with state and peak
    or %l7, %i0, %l7
