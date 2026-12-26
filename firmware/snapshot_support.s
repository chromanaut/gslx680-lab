! Experiment 164. Check the older quiet grid only after a rejected
! corrected peak. The usual rise decision has already updated 2c00,
! the pending flag and the selected peak before the second walk.
.set SNAPSHOT_SUPPORT, 1
.ifndef LIFT_SIGNATURE
.set LIFT_SIGNATURE, 41
.endif
.set SUPPORT_REF, 644             ! 3284, just past the secondary limits
.set SUPPORT_WORD, -2036         ! 280c, fourth snapshot word relative to 3000

.macro support_init
    st %g0, [%l2 + SUPPORT_WORD]
    sethi %hi(0x2c00), %o0
    st %o0, [%l2 + SUPPORT_REF]
.ifdef CONFIRMED_RETRY
    retry_init
.endif
.endm

.macro support_finish
.ifdef CONFIRMED_RETRY
    ld [%l2 + RETRY_USES], %o0
    cmp %o0, 2
    be support_done
    nop
.endif
    ld [%l2 - 2048], %o0         ! negative phase is the age of a frozen grid
    cmp %o0, 0
    bge support_done
    cmp %l7, 180
    bl support_done
    cmp %i0, 180
    bge support_record           ! 1: current reference already passed
    mov 1, %o0

    ! Only the rejected path can return to rise_bounds. No point will
    ! use the scratch peak indices, secondary limits or alternate pointer.
    ld [%l2 - 2044], %o0
    add %l2, -2032, %o1          ! 2810 + oldest slot offset
    add %o1, %o0, %o1
    st %o1, [%l2 + SUPPORT_REF]
    mov 2, %o0
    ba rise_bounds
    st %o0, [%l2 + SUPPORT_WORD]

support_check:
    ! A single median bound includes the unshifted witness. Never
    ! enter rise_accept or update the ordinary pending state here.
    sub %i3, 24, %i3
    cmp %i3, %i2
    bl,a support_limit
    mov %i3, %i2
support_limit:
    call rise_median
    nop
    cmp %o0, 0
    bl support_done              ! 2: both failed
    mov 3, %o0                   ! 3: only the older grid passed
support_record:
    st %o0, [%l2 + SUPPORT_WORD]
.ifdef CONFIRMED_RETRY
    retry_record
.endif
support_done:
.ifdef RETRY_TRACE
    trace_retry
.endif
.endm

.include "snapshot_probe.s"
