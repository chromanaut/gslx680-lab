! Enter from 0x1bcc in the OEM startup window. Keep the original %i7 for ret.
! %i3 = interrupt mask address, %l6 = control address, %i2 = final control word.
! %l5 = scan bank. No calls and no global register dependencies across interrupts.
.text
mask_first:
    ba begin
    mov 0x100, %l7
control_first:
    mov 0x200, %l7
begin:
    sethi %hi(0x4c00), %l4
    add %l4, 0x280, %o0         ! log at 0x4e80, byte count at 0x4e7c starts at zero
    sethi %hi(0x6000), %o1
    add %o1, 188, %l4           ! last word in buffer A, 0x60bc
    sethi %hi(0xaaaaaaaa), %o7
    or %o7, %lo(0xaaaaaaaa), %o7
    mov 0, %l0                  ! bit 8 = mask written, bit 9 = control written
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

    cmp %l1, 4
    be write_one
    cmp %l1, 12
    be,a write_one
    xor %l7, 0x300, %l7
    cmp %l1, 16
    bne sample
    mov 384, %o4
    st %o4, [%o0 - 388]         ! 0x5000 - 384 bytes - 4 = 0x4e7c
    ret
    restore
write_one:
    or %l0, %l7, %l0
    cmp %l7, 0x100
    bne,a sample
    st %i2, [%l6]
    mov -1, %o4
    ba sample
    st %o4, [%i3]
