.set FIXED_INPUT, 1
.macro fixed_input
    ! Fourteen complete input grids at 1000. Repeat the final grid.
    sub %l1, (BASELINE_SCANS + 1), %o6
    cmp %o6, 13
    bgu,a fixed_last
    mov 13, %o6
fixed_last:
    umul %o6, 284, %o6
    sethi %hi(0x1000), %o5
    add %o5, %o6, %o6
.endm
