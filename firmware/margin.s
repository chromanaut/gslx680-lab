! Experiment 154. Only a paused search can promote weaker neighbors.
.ifndef LIFT_SIGNATURE
.set LIFT_SIGNATURE, 36          ! 47534c59
.endif
.set MARGIN_RECOVERY, 1

! Raw columns 0..4 are even on the glass and 5..9 are odd.
.macro physical_column channel, base, column
    sub \channel, \base, \column
    sll \column, 1, \column
    cmp \column, 10
    bge,a 1f
    sub \column, 9, \column
1:
.endm

! Reuse the five-sample stability check for at most three screen rows.
! %i6 is the negative threshold, %o6 the exclusive channel limit.
! Cache the high column in %o7. combined_report restores the IRQ history.
.macro margin_retry
    cmp %i6, -180
    bne margin_done             ! already checked neighbors
    cmp %i2, 1
    bne margin_done             ! paused follow-ups already have at least two
    ld [%l2 + 580], %o0
    cmp %o0, 0
    be margin_done
    ld [%i4 + 8], %o0           ! sole screen leader after Home filtering
    srl %o0, 16, %o1
    umul %o1, 205, %o0
    srl %o0, 11, %o0
    umul %o0, 10, %o0           ! first channel of leader's row
    physical_column %o1, %o0, %o7
    add %o7, 1, %o7
    subcc %o0, 10, %l6
    bl,a margin_low
    mov 0, %l6
margin_low:
    add %o0, 20, %o6
    cmp %o6, 140
    bg,a margin_high
    mov 140, %o6
margin_high:
    ba recovery_channel
    mov -116, %i6
margin_done:
.endm

.macro margin_adjust
    cmp %i6, -180
    be margin_strong
    ld [%l2 + 580], %o1
    ld [%i4 + 8], %o2
    srl %o2, 16, %o2
    cmp %l6, %o2
    be recovery_next            ! never count the leader twice
    umul %l6, 205, %o3
    srl %o3, 11, %o3
    umul %o3, 10, %o3
    physical_column %l6, %o3, %o4
    sub %o7, %o4, %o3
    cmp %o3, 2
    bgu recovery_next
    nop
margin_strong:
    cmp %o1, 0
    bne,a margin_adjusted
    add %o5, (64 - 18), %o5     ! also on strong next-scan additions
margin_adjusted:
.endm

.include "secondary.s"
