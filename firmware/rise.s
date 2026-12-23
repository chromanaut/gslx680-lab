! Guarded single-history recovery with second-lowest calibration.
.set RISE, 1
.set RAW_SELECTOR, 588
.ifndef LIFT_SIGNATURE
.ifdef FIXED_INPUT
.set LIFT_SIGNATURE, 31          ! 47534c54
.else
.set LIFT_SIGNATURE, 32          ! 47534c55
.endif
.endif
.include "rise.inc"
.include "single.inc"
