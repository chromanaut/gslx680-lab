! Experiment 128. Validate each extra local maximum before counting contacts.
.set SECONDARY, 1
.ifdef SECONDARY_TIMING
.set LIFT_SIGNATURE, 34          ! 47534c57
.else
.set LIFT_SIGNATURE, 33          ! 47534c56
.endif

! After a pause only an accepted return sets a leader (3000+592).
! Its inclusive high row and column are at +596 and +600. During a
! secondary check %i0 is negative and %l6 is free after the plateau walk.
.macro secondary_neighbor
    cmp %i0, 0
    bge secondary_inside
    ld [%l2 + 596], %o5
    sub %o5, %o0, %o5
    cmp %o5, 2
    bgu secondary_outside
    ld [%l2 + 600], %o5
    sub %o5, %o1, %o5
    cmp %o5, 2
    bleu secondary_inside
    nop
secondary_outside:
    cmp %l0, %l6
    bg,a secondary_inside
    mov %l0, %l6
secondary_inside:
.endm

.macro secondary_filter
    sethi %hi(0x3000), %l2
    ld [%l2 + 592], %o0
    cmp %o0, 0
    bl secondary_keep
    and %i6, 255, %o1
    xor %o1, 255, %o1           ! plateau representative, ties by raw channel
    cmp %o1, %o0
    be secondary_keep
    nop

    ! Reuse the primary neighborhood walk without changing its reference,
    ! retry state or centroid. The queue and peak grid stay in place.
    st %l0, [%l2 + 604]
.irp reg, 0, 1, 2, 3, 4, 5, 6
    st %i\reg, [%l2 + 608 + 4 * \reg]
.endr
    mov %o1, %i4
    mov -1, %i0
    ba rise_bounds
    sethi %hi(0xfffe0000), %l6

secondary_check:
    ! The unshifted and outside witnesses can be different cells.
    ! Both must rise by 24. Fold them into the same median limit.
    cmp %l6, %i3
    bl,a secondary_min
    mov %l6, %i3
secondary_min:
    sub %i3, 24, %i3
    cmp %i3, %i2
    bl,a secondary_median
    mov %i3, %i2
secondary_median:
    ! All peaks use the same raw scan and clear reference. Scan the 140
    ! differences only for limits strictly between known failures and
    ! successes. This also preserves the exact half-step comparison.
    ld [%l2 + 636], %o1
    cmp %i2, %o1
    bge secondary_restore
    mov 0, %o0
    ld [%l2 + 640], %o1
    cmp %i2, %o1
    ble secondary_restore
    mov -1, %o0
    call rise_median
    nop
    cmp %o0, 0
    bl,a secondary_restore
    st %i2, [%l2 + 640]
    st %i2, [%l2 + 636]
secondary_restore:
    ld [%l2 + 604], %l0
.irp reg, 0, 1, 2, 3, 4, 5, 6
    ld [%l2 + 608 + 4 * \reg], %i\reg
.endr
    cmp %o0, 0
    bl peak_advance
    nop
secondary_keep:
    cmp %i6, %i0
.endm

.include "rise.s"
