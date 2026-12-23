! Experiment 129. Save tracked points, published header and GPIO decision
! in the last four words of each fixed-grid verification slot.
.set SECONDARY_TIMING, 1
.set LIFT_SIGNATURE, 34          ! 47534c57
.include "fixed_input.inc"
.include "secondary.s"
