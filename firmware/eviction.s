! All variants perform 20 loads per pass. Keep the branch delay slot in both pairs.
.set COUNTER_TEST, 1
.set EVICTION, 1

.macro eviction_pass
    ! Check the timeout first to fit the extra loop in two pages.
poll:
    subcc %l2, 1, %l2
    be resume
    lduh [%l5 + 0x48], %l0
    cmp %l0, %l3
    be poll
    mov %l0, %l3                  ! unchanged on retry, new index otherwise
    addcc %l1, 1, %l1
    ble wait_index                ! allow both buffers to fill
    cmp %l1, 1
    be,a read_buffers
.ifdef SKIP_INITIAL
    nop
.else
    sta %l7, [%g0] 2              ! first recorded transition only
.endif
    mov -1, %o7                   ! counter sentinel for subsequent rows
.ifdef REPEAT_STORE
    sta %l7, [%g0] 2
.else
    nop
.endif
read_buffers:
    st %o7, [%o0 + 4]
    mov 640, %o2                  ! two 320-byte buffers
visit:
    subcc %o2, 32, %o2
    bne visit
.ifdef FIXED_LOAD
    ld [0x600], %o5               ! same non-overlapping line in every iteration
.else
    ld [%o2 + 0x780], %o5         ! 0x9e0 down to 0x780, including the final delay slot
.endif
    sub %o1, 128, %o4             ! point to A with %o2 already zero
.endm

.include "word_map.s"
