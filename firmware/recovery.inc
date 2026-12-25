! %l2 points to 141 positive corrections at 3000. Word 141 is zero
! while looking for a lift, the commit scan on success, or -1 if closed.
! Keep the original signed differences in all eight verification slots.
    ld [%l2 + 564], %i1
    cmp %i1, 0
.ifdef LIFT_JOIN
    sethi %hi(0x3400), %i4       ! initial count, final count, 12 packed changes
    be recovery_first
    mov 0, %i5                   ! size of the group already applied
    add %i1, 1, %o0
    cmp %l1, %o0
    bne recovery_end             ! only the very next scan can add channels
    cmp %l0, 0
    bne recovery_end             ! freeze on contact
    cmp %l1, (BASELINE_SCANS + LIFT_WINDOW)
    bg recovery_end
    nop
.ifdef SINGLE_RECOVERY
    cmp %l7, 180
    bge recovery_end
    nop
.endif
    ld [%i4], %i5
    ba recovery_channels
    mov %i5, %i2
recovery_first:
.ifdef PAUSE_RECOVERY
    pause_wait
.endif
    cmp %l0, 0
.else
    bne recovery_end
    cmp %l0, 0
.endif
    bne recovery_close           ! never adjust after a reported contact
    cmp %l1, (BASELINE_SCANS + LIFT_WINDOW)
    bg recovery_close
    cmp %l1, (BASELINE_SCANS + LIFT_SCANS)
    bl recovery_end              ! need a complete post-baseline history
    nop

    mov 0, %i2                   ! number of qualifying channels
recovery_channels:
.ifdef MARGIN_RECOVERY
    mov -180, %i6
    mov 141, %o6
.endif
    mov 0, %l6
recovery_channel:
    sll %l6, 1, %o0
    xor %o0, 2, %o0
    add %o0, 12, %o0
    ldsh [%g6 + %o0], %o1
.ifdef MARGIN_RECOVERY
    cmp %o1, %i6
.else
    cmp %o1, -180
.endif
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
    ! Visit the newest LIFT_SCANS entries in order, wrapping at eight
    ! slots. Skip the older entries even when the history wraps.
    add %l1, 1, %i3
    sub %i3, %o3, %i3
    and %i3, 7, %i3
    umul %i3, 320, %i3
    ldsh [%o2 + %i3], %o1
.endif
.ifdef MARGIN_RECOVERY
    cmp %o1, %i6
.else
    cmp %o1, -180
.endif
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
.ifdef MARGIN_RECOVERY
    margin_adjust
.endif
.ifdef LIFT_JOIN
    ld [%l2 + %o0], %o1
    cmp %o1, 0
    bne recovery_next            ! never replace an applied correction
    cmp %i2, 12
    be join_overflow             ! cap the union before changing any shifts
    sll %l6, 16, %o1
    or %o1, %o5, %o1
    sll %i2, 2, %o0
    add %i4, 8, %o2
    st %o1, [%o2 + %o0]
.else
    st %o5, [%l2 + %o0]
.endif
    add %i2, 1, %i2
recovery_next:
    add %l6, 1, %l6
.ifdef MARGIN_RECOVERY
    cmp %l6, %o6
.else
    cmp %l6, 141
.endif
    bl recovery_channel
    nop

.ifdef LIFT_JOIN
.ifdef PAUSE_RECOVERY
    pause_filter
.ifdef MARGIN_RECOVERY
    margin_retry
.endif
.endif
    cmp %i2, 2
.ifdef SEPARATE_BEZEL
    bge group_ready
    nop
    cmp %i2, 1
    bne recovery_end
    nop
    ld [%i4 + 8], %o0
    srl %o0, 16, %o0
    cmp %o0, 140                 ! the bezel has only one electrode
    bne recovery_end
    nop
group_ready:
.else
    bl recovery_end              ! keep waiting on an isolated drop
.endif
    cmp %i2, %i5
    be recovery_end              ! no additions
    cmp %i5, 0
    bne join_apply
    st %i2, [%i4 + 4]            ! final count defaults to the initial count
    st %i2, [%i4]
    mov %l1, %i1
join_apply:
    sll %i5, 2, %o0
    add %i4, 8, %o2
    ld [%o2 + %o0], %o1
    srl %o1, 16, %o0
    sll %o0, 2, %o0
    and %o1, 2047, %o1           ! even 1536 - 18 fits in 11 bits
    st %o1, [%l2 + %o0]
    add %i5, 1, %i5
    cmp %i5, %i2
    bl join_apply
    nop
    ba recovery_commit
    nop
join_overflow:
    cmp %i5, 0
    mov 13, %o0
    bne,a recovery_end           ! discard all additions, preserve initial group
    st %o0, [%i4 + 4]            ! 13 marks overflow on the follow-up scan
.else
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
.endif
recovery_close:
    mov -1, %i1
recovery_commit:
    st %i1, [%l2 + 564]
recovery_end:
    sll %i1, 16, %l7             ! replace slot sum with state and peak
    or %l7, %i0, %l7
