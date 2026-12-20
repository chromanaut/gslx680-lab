! Keep all 64 reports and threshold masks in a block, plus the largest
! positive difference for each channel in each buffer. Four blocks rotate
! through 1000, 2000, 3000 and 4000. Start after both means are ready.
    sub %l1, (BASELINE_SCANS + 1), %i6
    srl %i6, 6, %i5
    and %i5, 3, %i5
    add %i5, 1, %i5
    sll %i5, 12, %i5             ! block base
    andcc %i6, 63, %i6
    bne drift_row
    sll %i6, 5, %i4
    st %g0, [%i5]                ! invalidate before clearing the maxima
    mov 1136, %o3
drift_clear:
    subcc %o3, 4, %o3
    bne drift_clear
    st %g0, [%i5 + %o3]

drift_row:
    add %i5, %i4, %i4
    add %i4, 1136, %i4           ! 2 header words and 2 x 141 maxima
    st %l0, [%i4]
    add %i4, 12, %o2             ! five words for 141 threshold bits
    andcc %l3, 1, %g0
    bne drift_begin
    add %i5, 8, %o1              ! odd index selects A, as in coordinates.inc
    add %o1, 564, %o1
drift_begin:
    add %g6, 12, %o0             ! signed differences in the verification slot
    mov 0, %l6
    mov 0, %i0                   ! screen peak
    mov 0, %i1                   ! screen channel
    mov 0, %i2                   ! mask word
drift_channel:
    sll %l6, 1, %o3
    xor %o3, 2, %o3
    ldsh [%o0 + %o3], %o4
    sub %l7, %o4, %l7            ! check the sum against the original differences
    cmp %o4, 0
    ble drift_next
    ld [%o1], %o5
    cmp %o4, %o5
    ble drift_mask
    nop
    st %o4, [%o1]
drift_mask:
    cmp %o4, 180
    bl drift_peak
    mov 1, %o5
    sll %o5, %l6, %o5            ! SPARC uses the low five bits
    or %i2, %o5, %i2
drift_peak:
    cmp %l6, 140
    be drift_next
    cmp %o4, %i0
    ble drift_next
    nop
    mov %o4, %i0
    mov %l6, %i1
drift_next:
    add %o1, 4, %o1
    add %l6, 1, %l6
    andcc %l6, 31, %g0
    bne drift_more
    cmp %l6, 141
    st %i2, [%o2]
    add %o2, 4, %o2
    mov 0, %i2
drift_more:
    bl drift_channel
    cmp %l7, 0
    bne stopped
    st %i2, [%o2]
    sll %i1, 16, %i1
    or %i1, %i0, %i1
    st %i1, [%i4 + 4]
    sll %o4, 16, %o4             ! signed bezel difference and hardware index
    or %o4, %l3, %o4
    st %o4, [%i4 + 8]
    cmp %i6, 63
    bne drift_done
    mov 3184, %o3

    ! Checksum the body and commit the final scan number last.
    mov %l1, %i0
drift_sum:
    sub %o3, 4, %o3
    ld [%i5 + %o3], %o4
    cmp %o3, 8
    bg drift_sum
    add %i0, %o4, %i0
    st %i0, [%i5 + 4]
    st %l1, [%i5]
drift_done:
