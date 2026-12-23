! Find independent maxima on real scans, keeping the single-point report intact.
.set LIVE_PEAKS, 1
.ifndef PEAK_SIGNATURE
.set PEAK_SIGNATURE, 12           ! 47534c41
.endif
.include "independent_coordinates.s"

! Preserve %l0 (report), %l1, %l3..%l5, %l7 (sum) and the global registers.
! The 14 by 10 grid at 2000 has a one-cell zero border and a 12-word stride.
peak_scan:
    mov 0, %i0                   ! best two keys and total peak count
    mov 0, %i1
    mov 0, %i2
    cmp %l0, 0                   ! clear implies every channel is below 180
    be peak_done
    sethi %hi(0x2000), %i3
    mov 768, %o0
peak_clear:
    subcc %o0, 4, %o0
    bne peak_clear
    st %g0, [%i3 + %o0]

    ! Fill bottom up. Raw offsets 0..4 and 5..9 occupy alternating columns.
    add %i3, 52, %o0
    add %g6, 12, %o1
    mov 0, %o2                   ! channel
peak_row:
    mov 0, %o3
peak_cell:
    sll %o2, 1, %o4
    xor %o4, 2, %o4
    ldsh [%o1 + %o4], %o5
.ifdef COMBINED
.ifdef SINGLE_RECOVERY
    ld [%l2 + RAW_SELECTOR], %o6
    cmp %o6, 0
    bne single_cell
    nop
.endif
    sll %o2, 2, %o6
    ld [%l2 + %o6], %o6
    add %o5, %o6, %o5
.endif
.ifdef SINGLE_RECOVERY
single_cell:
.endif
    cmp %o5, 180
    bl peak_next
    sll %o3, 3, %o4
    cmp %o3, 5
    bge,a peak_odd
    sub %o4, 36, %o4
peak_odd:
    ! Larger key wins. Equal strengths prefer the lower raw channel.
    sll %o5, 16, %o5
    xor %o2, 255, %i4
    or %o5, %i4, %o5
    st %o5, [%o0 + %o4]
.ifdef DISTANT
    distant_mark
.endif
peak_next:
    add %o2, 1, %o2
    add %o3, 1, %o3
    cmp %o3, 10
    bl peak_cell
    nop
    cmp %o2, 140
    bl peak_row
    add %o0, 48, %o0

    ! Flood each equal-height plateau once. Mark on enqueue (bit 8).
    add %i3, 716, %i4            ! one past the final interior cell
    add %i3, 52, %i3
    sethi %hi(0x2400), %i5       ! queue of at most 140 cell addresses
peak_seed:
    ld [%i3], %i6
    cmp %i6, 0
    be peak_advance
    andcc %i6, 256, %g0
    bne peak_advance
    or %i6, 256, %o0
    st %o0, [%i3]
    st %i3, [%i5]
    mov %i5, %o0                 ! queue head
    add %i5, 4, %o1              ! tail
    srl %i6, 16, %o2             ! strength
    mov 0, %o3                   ! any higher neighbor disqualifies the plateau
peak_visit:
    ld [%o0], %o4
    add %o0, 4, %o0
    sub %o4, 52, %o4
    mov 3, %o5
peak_neighbors:
    mov 3, %l2
peak_neighbor:
    ld [%o4], %l6
    srl %l6, 16, %o6
    cmp %o6, %o2
    bg,a peak_skip
    mov 1, %o3
    bne peak_skip
    andcc %l6, 256, %g0
    bne peak_skip
    cmp %l6, %i6
    bg,a peak_better
    mov %l6, %i6
peak_better:
    or %l6, 256, %l6
    st %l6, [%o4]
    st %o4, [%o1]
    add %o1, 4, %o1
peak_skip:
    subcc %l2, 1, %l2
    bne peak_neighbor
    add %o4, 4, %o4
    subcc %o5, 1, %o5
    bne peak_neighbors
    add %o4, 36, %o4
    cmp %o0, %o1
    bl peak_visit
    nop
    cmp %o3, 0
    bne peak_advance
    cmp %i6, %i0
.ifdef SECONDARY
    secondary_filter
.endif
    ble peak_second
    add %i2, 1, %i2
    mov %i0, %i1
    ba peak_advance
    mov %i6, %i0
peak_second:
    cmp %i6, %i1
    bg,a peak_advance
    mov %i6, %i1
peak_advance:
    add %i3, 4, %i3
    cmp %i3, %i4
    bl peak_seed
    nop
peak_done:
.ifdef COMBINED
    sethi %hi(0x3000), %l2       ! restore corrections after the neighbor walk
.endif
    sll %i2, 16, %i2
    and %i0, 255, %i0
    sll %i0, 8, %i0
    or %i2, %i0, %i2
    and %i1, 255, %i1
    or %i2, %i1, %i2
    st %i2, [%g6 + 296]
.ifdef DUAL
    ! %l0 normally already holds the first centroid. A winning bezel
    ! suppresses it in the single-point report, but not in the two slots.
    mov %l0, %l6
    st %g0, [%g6 + 304]
    st %g0, [%g6 + 308]
    cmp %i0, 0
    be dual_done
    cmp %l6, -1
    bne dual_first
    add %g6, 12, %o2
    srl %i0, 8, %i1
    call centroid
    xor %i1, 255, %i1
dual_first:
    st %l0, [%g6 + 304]
    ld [%g6 + 296], %i1
    andcc %i1, 255, %i1
    be dual_done
    nop
    call centroid
    xor %i1, 255, %i1
    st %l0, [%g6 + 308]
dual_done:
    mov %l6, %l0
.endif
    ba peak_return
    st %g0, [%g6 + 300]          ! next index change fills the poll counter
