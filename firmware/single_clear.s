! Experiment 190. After calibration and eight clear scans, repeat a
! three-scan press, one clear, one tap and three clear scans.
.set FIXED_INPUT, 1
.ifdef OMIT_RELEASE_IRQ
.set LIFT_SIGNATURE, 47           ! 47534c64
.else
.set LIFT_SIGNATURE, 46           ! 47534c63
.endif

.macro fixed_input
    sethi %hi(0x1300), %o6
    or %o6, %lo(0x1300), %o6     ! empty grid
    cmp %l1, 25
    bl grid_ready
    sub %l1, 25, %o5
    and %o5, 7, %o5
    cmp %o5, 2
    ble,a grid_ready
    add %o6, 284, %o6
    cmp %o5, 4
    be,a grid_ready
    add %o6, 284, %o6
grid_ready:
.endm

.include "confirmed_retry.s"

    .org 0x1300
    .skip 284
    .skip 104
    .word 254                    ! electrode 52 in the low halfword
    .skip 176
