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
    .include "startup_sample.inc"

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
