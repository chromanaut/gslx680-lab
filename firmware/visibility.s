! Enter at 0x4d80 with the same register window as startup.s.
! Keep interrupts masked through record 12. Repeat the buffer count immediately
! after record 8, changing only the ASI 2 store between the two builds.
.text
    .include "startup_sample.inc"

    cmp %l1, 4
    be,a sample
    st %i2, [%l6]               ! issue the original scan control write
    cmp %l1, 8
    be,a compare
    sethi %hi(0x0041000f), %l7
    cmp %l1, 12
    be,a sample
    st %l7, [%i3]               ! restore the OEM interrupt mask
    cmp %l1, 16
    bne sample
    mov 384, %o4
    st %o4, [%o0 - 388]         ! publish at 0x4e7c
    ret
    restore
compare:
    or %l7, %lo(0x0041000f), %l7
.ifdef NO_STORE
    nop
.else
    sta %l7, [%g0] 2           ! operation from the OEM frame prologue at 0x0dc4
.endif
    nop
    mov -1, %l7
    mov 0x400, %l0              ! records 9..16 follow the operation
    ba poll
    mov 1, %o2                  ! one index read before the second buffer count
