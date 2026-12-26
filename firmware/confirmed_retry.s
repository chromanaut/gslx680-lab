! Experiment 166. An older-only pass installs the quiet grid, but leaves
! the raw report alone. Only a following pass can publish the contact.
.set CONFIRMED_RETRY, 1
.ifndef LIFT_SIGNATURE
.set LIFT_SIGNATURE, 43
.endif
.set RETRY_USES, 652             ! 328c, 0/1 attempts used or 2 retired

.macro retry_init
    ld [%l2 - 2048], %o0
    cmp %o0, 0
    bge,a retry_ready            ! reset with the frozen source
    st %g0, [%l2 + RETRY_USES]
retry_ready:
.endm

.macro retry_record
    cmp %o0, 1
    be,a retry_store             ! a current pass retires both attempts
    mov 2, %o0

    ! Preserve the original source age. If the next scan fails, the
    ! normal release path replaces 2c00 and one retry may remain.
    ld [%l2 + SUPPORT_REF], %o0
    sethi %hi(0x2c00), %o1
    mov 280, %o2
retry_copy:
    subcc %o2, 4, %o2
    ld [%o0 + %o2], %o3
    bne retry_copy
    st %o3, [%o1 + %o2]
    mov -1, %o0
    st %o0, [%l2 + WAIT_AGE]
    mov 1, %o0
    st %o0, [%l2 + 584]
    ld [%l2 + RETRY_USES], %o0
    add %o0, 1, %o0
retry_store:
    st %o0, [%l2 + RETRY_USES]
.endm

.include "approach_wait.s"
