! Experiment 165. Keep the current clear grid through a gradual approach.
! 3288 counts skipped replacements (0..8). -1 marks a reported screen
! point so its release cannot start a wait. A pending rise keeps age zero.
.set APPROACH_WAIT, 1
.set WAIT_AGE, 648
.ifndef LIFT_SIGNATURE
.set LIFT_SIGNATURE, 42
.endif

! Before the normal three-neighbor test, retain a looser median bound
! in the now unused strongest-neighbor register. An abrupt approach
! needs peak +64, two neighbors +32 and one unshifted neighbor +24.
.macro wait_limit
    sub %i6, 32, %i5
    cmp %i2, %i5
    bl,a wait_witness
    mov %i2, %i5
wait_witness:
    sub %i3, 24, %o0
    cmp %o0, %i5
    bl,a wait_ready
    mov %o0, %i5
wait_ready:
.endm

! Called only when rise_clear would overwrite 2c00. The normal pending
! flag is cleared even if we leave the grid in place.
.macro wait_clear
    ld [%l2 + WAIT_AGE], %o0
    cmp %o0, 8
    bgeu wait_replace            ! includes -1
    ld [%l2 + 580], %o1
    cmp %o1, 0
    be wait_replace              ! never paused
    cmp %l7, 116
    bl wait_replace
    sll %i4, 2, %o1
    ld [%l2 + %o1], %o1
    cmp %o1, 0
    be wait_replace              ! the winning cell must still be shifted
    cmp %o0, 0
    bne wait_keep
    cmp %l7, 180
    bl wait_keep
    nop
    call rise_median
    mov %i5, %i2
    cmp %o0, 0
    bl wait_replace
    mov 0, %o0
wait_keep:
    add %o0, 1, %o0
    ba rise_done
    st %o0, [%l2 + WAIT_AGE]
wait_replace:
    st %g0, [%l2 + WAIT_AGE]
.endm

.macro wait_hold
    mov 0, %o0
    cmp %i0, 180
    bge,a wait_state
    mov -1, %o0
wait_state:
    st %o0, [%l2 + WAIT_AGE]
.endm

.include "snapshot_support.s"
