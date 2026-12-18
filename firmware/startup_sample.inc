! Shared prefix for the startup and visibility probes.
! %l0 holds marker bits, %l1 counts records and %l2 counts index changes.
! Branch to sample for a normal interval or to poll with %o2 set for a shorter one.
    sethi %hi(0x4c00), %l4
    add %l4, 0x280, %o0         ! log at 0x4e80, byte count at 0x4e7c starts at zero
    sethi %hi(0x6000), %o1
    add %o1, 188, %l4           ! last word in buffer A, 0x60bc
    sethi %hi(0xaaaaaaaa), %o7
    or %o7, %lo(0xaaaaaaaa), %o7
    mov 0, %l0
    mov 0, %l1                  ! record number
    mov 0, %l2                  ! cumulative observed index transitions
    lduh [%l5 + 0x48], %l3
sample:
    sethi %hi(8192), %o2
poll:
    lduh [%l5 + 0x48], %o3
    cmp %o3, %l3
    bne,a changed
    add %l2, 1, %l2
changed:
    subcc %o2, 1, %o2
    bne poll
    mov %o3, %l3
    add %l1, 1, %l1
    or %l0, %l1, %o4
    st %o4, [%o0]
    st %l3, [%o0 + 4]
    st %l2, [%o0 + 8]
    ld [0x500], %o4
    st %o4, [%o0 + 12]

    ! Count words different from the startup fill across both 320-byte buffers.
    sub %o1, 128, %o4
    mov 0, %o2
    mov 0, %o3
buffers:
    ld [%o4], %o5
    cmp %o5, %o7
    bne,a check_b
    add %o2, 1, %o2
check_b:
    ld [%o4 + 320], %o5
    cmp %o5, %o7
    bne,a advance
    add %o3, 1, %o3
advance:
    cmp %o4, %l4
    bne buffers
    add %o4, 4, %o4
    std %o2, [%o0 + 16]
    add %o0, 24, %o0
