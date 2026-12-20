! Compare two four-sample halves of each bank during calibration only.
.set BASELINE_SHIFT, 3
.set PAIRED_BASELINE, 1
.set LIFT_SIGNATURE, 25          ! 47534c4e

! Save scans 1..8 as words at 0x3800..0x4bff (640-byte stride).
! Scans 9..16 revisit the same bank. If the readings disagree by more
! than 64, subtract |a-b| from the running sum: a+b becomes 2*min(a,b).
.macro paired_adjust
    sub %l1, 1, %o3
    and %o3, 7, %o3
    umul %o3, 640, %o3
    sethi %hi(0x3800), %o6
    add %o3, %o6, %o3
    sll %l6, 2, %o6
    cmp %l1, 8
    ble,a paired_done
    st %o4, [%o3 + %o6]
    ld [%o3 + %o6], %i2
    subcc %o4, %i2, %i2
    bl,a paired_abs
    sub %g0, %i2, %i2
paired_abs:
    cmp %i2, 64
    bg,a paired_done
    sub %o5, %i2, %o5
paired_done:
.endm
.include "boundary.s"
