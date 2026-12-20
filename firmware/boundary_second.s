! Second-lowest of eight readings per electrode per bank.
.set BASELINE_SHIFT, 3
.set SECOND_BASELINE, 1
.set LIFT_SIGNATURE, 26          ! 47534c4f

! Keep the minimum 0x800 bytes below the ordinary sum (0x4680, 0x4900).
! Store both values scaled by eight so the report path is unchanged.
.macro second_update
    cmp %l1, 2
    bg second_more
    sll %o4, 3, %o4
    st %o4, [%o1 - 0x800]
    ba second_done
    mov -1, %o5                 ! unsigned sentinel for the first visit
second_more:
    ld [%o1 - 0x800], %o3
    cmp %o4, %o3
    bgeu second_try
    nop
    st %o4, [%o1 - 0x800]
    mov %o3, %o4                ! former minimum becomes the candidate
second_try:
    cmp %o4, %o5
    blu,a second_done
    mov %o4, %o5
second_done:
.endm
.include "boundary.s"
