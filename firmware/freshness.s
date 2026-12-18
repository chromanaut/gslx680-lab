! Enter at 0x4d80 in the startup window. Observe consecutive index transitions
! with the OEM frame handler masked. %l5 is the scan bank, %i3 the mask address.
.text
.ifdef WORD_MAP
    ! Five records, each with four header words and 75 data words per buffer.
    .set ROWS, 5
    .set ADVANCE, 75 * 4        ! %o0 advances by 75 words inside sum
    .set STRIDE, 16 + 2 * ADVANCE
.else
    .set ROWS, 16
    .set STRIDE, 24
    .set ADVANCE, 0
.endif
    sethi %hi(0x4c00), %l4
    add %l4, 0x280, %o0          ! log begins at 0x4e80
    sethi %hi(0x6000), %o1
    add %o1, 168, %l4            ! 0x5f80 + 74*4, last data word in A
    sethi %hi(0x0041000f), %l7
    or %l7, %lo(0x0041000f), %l7
    mov -2, %l1                  ! allow both buffers to fill before recording
    lduh [%l5 + 0x48], %l3
    st %i2, [%l6]                ! start scanning with the OEM control word
wait_index:
    sethi %hi(65536), %l2
poll:
    lduh [%l5 + 0x48], %l0
    cmp %l0, %l3
    bne changed
    subcc %l2, 1, %l2
    bne poll
    nop
    ba resume                    ! timeout leaves the byte count at zero
    nop
changed:
    mov %l0, %l3
    addcc %l1, 1, %l1
    ble wait_index
    cmp %l1, 1
    be,a read_buffers
    sta %l7, [%g0] 2             ! both variants on the first recorded transition
.ifdef ONCE
    nop
.else
    sta %l7, [%g0] 2             ! only the repeated variant on later transitions
.endif
read_buffers:
    nop
    ld [0x500], %o4
    st %o4, [%o0 + 4]
    ! Keep the first-word loads in both experiments so the read order matches.
    ld [%o1 - 128], %o4
.ifndef WORD_MAP
    st %o4, [%o0 + 8]
.endif
    ld [%o1 + 192], %o4
.ifndef WORD_MAP
    st %o4, [%o0 + 12]
.endif
    sub %o1, 128, %o4
    mov 0, %o2
    mov 0, %o3
sum:
    ld [%o4], %o5
    add %o2, %o5, %o2
.ifdef WORD_MAP
    st %o5, [%o0 + 16]           ! save the same value used in the sum
.endif
    ld [%o4 + 320], %o5
    add %o3, %o5, %o3
.ifdef WORD_MAP
    st %o5, [%o0 + 16 + ADVANCE]
    add %o0, 4, %o0
.endif
    cmp %o4, %l4
    bne sum
    add %o4, 4, %o4
.ifdef WORD_MAP
    std %o2, [%o0 + 8 - ADVANCE]
.else
    std %o2, [%o0 + 16]
.endif
    lduh [%l5 + 0x48], %o4
    sll %l1, 16, %o5             ! record number, index before, index after
    sll %l3, 8, %o3
    or %o5, %o3, %o5
    or %o5, %o4, %o5
.ifdef WORD_MAP
    st %o5, [%o0 - ADVANCE]
.else
    st %o5, [%o0]
.endif
    cmp %l1, ROWS
    bne wait_index
    add %o0, STRIDE - ADVANCE, %o0
    mov ROWS * STRIDE, %o4
    st %o4, [%o0 - (ROWS * STRIDE + 4)]  ! publish at 0x4e7c
resume:
    mov -1, %o4
    st %o4, [%i3]
    ! Stay in this window while the pending frame interrupt is serviced.
    sethi %hi(65536), %l2
settle:
    subcc %l2, 1, %l2
    bne settle
    nop
    ret
    restore
