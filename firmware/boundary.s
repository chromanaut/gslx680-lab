! Add a fixed scan-by-scan signal to a single electrode before calibration.
.set BOUNDARY, 1
.ifdef PAIRED_BASELINE
.set LIFT_SIGNATURE, 25          ! 47534c4e, paired eight samples
.else
.ifdef BASELINE_SHIFT
.set LIFT_SIGNATURE, 24          ! 47534c4d, eight samples
.else
.set LIFT_SIGNATURE, 23          ! 47534c4c, 32 samples
.endif
.endif

! Page 24 has one word for each of the last four calibration scans
! and the first 24 reports. Invert each word once consumed for readback.
.macro boundary_sample
    cmp %l6, 67
    bne boundary_done
    sub %l1, (BASELINE_SCANS - 3), %o5
    cmp %o5, 28
    bgeu boundary_done
    sll %o5, 2, %o5
    ld [%o5 + 0xc00], %o6
    add %o4, %o6, %o4
    xnor %o6, %g0, %o6
    st %o6, [%o5 + 0xc00]
boundary_done:
.endm
.include "combined.s"
