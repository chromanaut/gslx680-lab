! Log the screen point and channel 140 independently in each drift block.
.set SEPARATE_BEZEL, 1
.ifndef BEZEL_SIGNATURE
.set BEZEL_SIGNATURE, 9           ! 47534c3e
.endif
.include "drift.s"
