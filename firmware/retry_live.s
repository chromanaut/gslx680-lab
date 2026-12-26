! Experiment 167. Live confirmed retry with the decision in the high
! half of the Home word. Preserve the signed sample in the low half.
.set SECONDARY_TIMING, 1
.set LIFT_SIGNATURE, 45          ! 47534c62
.set RETRY_TRACE, 1

.macro trace_retry
    ld [%l2 + RETRY_USES], %o0
    ld [%l2 + SUPPORT_WORD], %o1
    sll %o0, 4, %o0
    or %o0, %o1, %o0
    or %o0, 0x100, %o0           ! distinguish a skipped check from missing data
    ! Halfword stores duplicate both halves on the controller's I2C port.
    ld [%g6 + 292], %o1          ! upper half was zeroed with the sample
    sll %o0, 16, %o0
    or %o0, %o1, %o0
    st %o0, [%g6 + 292]
.endm

.include "confirmed_retry.s"
