! Experiment 166. Expand fourteen input grids to 36 measured scans.
.set SECONDARY_TIMING, 1
.set LIFT_SIGNATURE, 44
.set RETRY_TABLE, 0x3600

.macro retry_index
    cmp %o6, 0
    be retry_mapped              ! Home
    cmp %o6, 15
    ble,a retry_mapped           ! fifteen quiet scans
    mov 1, %o6
    cmp %o6, 24
    ble,a retry_mapped           ! nine approach scans
    mov 2, %o6
    sub %o6, 22, %o6             ! eleven individual scans
retry_mapped:
.endm

.include "fixed_input.inc"
.include "confirmed_retry.s"
