.set FIXED_INPUT, 1
.macro fixed_input
    ! Fourteen complete input grids at 1000 by default. Repeat the final grid.
    sub %l1, (BASELINE_SCANS + 1), %o6
.ifdef RETRY_TABLE
    retry_index
.endif
    cmp %o6, 13
    bgu,a fixed_last
    mov 13, %o6
fixed_last:
    umul %o6, 284, %o6
.ifdef SNAPSHOT_TABLE
.set INPUT_TABLE, SNAPSHOT_TABLE
.endif
.ifdef RETRY_TABLE
.set INPUT_TABLE, RETRY_TABLE
.endif
.ifdef INPUT_TABLE
    sethi %hi(INPUT_TABLE), %o5
    or %o5, %lo(INPUT_TABLE), %o5
.else
    sethi %hi(0x1000), %o5
.endif
    add %o5, %o6, %o6
.endm
