! Experiment 124. One lift history, with extra reports still disabled.
.set SINGLE_RECOVERY, 1
.set PAUSE_RECOVERY, 1
.ifdef RISE
.set RAW_SELECTOR, 588
.else
.set RAW_SELECTOR, 580
.set LIFT_SIGNATURE, 30          ! 47534c53
.endif
.include "fixed_input.inc"

.macro pause_init
    st %g0, [%l2 + 580]         ! last contact while searching, zero until paused
.endm

.macro pause_wait
    cmp %l1, (BASELINE_SCANS + LIFT_WINDOW)
    bg recovery_close
    cmp %l0, 0
    bne,a recovery_end          ! screen, Home or both restart the quiet run
    st %l1, [%l2 + 580]
    ld [%l2 + 580], %o0
    sub %l1, %o0, %o0
    cmp %o0, LIFT_SCANS
    bl recovery_end
    nop
.endm

! Count Home toward both overflow limits. After a pause remove it only
! from new proposals. Ascending channel order always puts Home last.
.macro pause_filter
    ld [%l2 + 580], %o0
    cmp %o0, 0
    be single_ready
    cmp %i2, %i5
    be single_ready
    sll %i2, 2, %o0
    add %o0, 4, %o0
    ld [%i4 + %o0], %o1
    srl %o1, 16, %o1
    cmp %o1, 140
    be,a single_ready
    sub %i2, 1, %i2
single_ready:
.endm

.include "second.inc"
.include "combined.s"
