! Assign IDs to strength-ordered screen points, as in tracking.assign.
! %i0, %i1 = last positions of ID 1 and ID 2, initially zero, updated here.
! %o0, %o1 = x << 16 | y or zero. %o2 = total peaks, then 4*first ID + second ID.
! Zero is clear, 15 is unresolved. Clobbers %o3..%o5 and %i2.
.macro distance_cost point, previous, op
    srl \point, 16, %o3
    srl \previous, 16, %o4
    sub %o3, %o4, %o3
    umul %o3, %o3, %o3
    and \point, 1023, %o4
    and \previous, 1023, %o5
    sub %o4, %o5, %o4
    umul %o4, %o4, %o4
    add %o3, %o4, %o3
    \op %i2, %o3, %i2
.endm

assign_ids:
    cmp %o2, 0
    be ids_reset
    cmp %o2, 2
    bg ids_unresolved
    cmp %o0, %o1
    be ids_unresolved
    orcc %i0, %i1, %g0
    bne ids_match
    cmp %o1, 0
    ! New gesture. Packed word order sorts by x, then y.
    be ids_direct
    cmp %o0, %o1
    bg ids_swapped
    nop
ids_direct:
    mov %o0, %i0
    mov %o1, %i1
    cmp %o1, 0
    bne ids_return
    mov 6, %o2                    ! 1, 2
    mov 4, %o2                    ! 1
ids_return:
    retl
    nop
ids_swapped:
    mov %o1, %i0
    mov %o0, %i1
    cmp %o1, 0
    bne ids_return
    mov 9, %o2                    ! 2, 1
    ba ids_return
    mov 8, %o2                    ! 2

ids_match:
    ! A lone survivor keeps its ID even if it moves far away.
    bne ids_cost
    cmp %i0, 0
    be ids_swapped
    cmp %i1, 0
    be ids_direct
    nop
ids_cost:
    ! Accumulate direct minus swapped cost, skipping missing contacts.
    cmp %i0, 0
    be ids_second
    mov 0, %i2
    distance_cost %o0, %i0, add
    cmp %o1, 0
    be ids_second
    nop
    distance_cost %o1, %i0, sub
ids_second:
    cmp %i1, 0
    be ids_choose
    nop
    distance_cost %o0, %i1, sub
    cmp %o1, 0
    be ids_choose
    nop
    distance_cost %o1, %i1, add
ids_choose:
    cmp %i2, 0
    bl ids_direct
    nop
    bg ids_swapped
    nop
ids_unresolved:
    mov 15, %o2
ids_reset:
    mov 0, %i0
    retl
    mov 0, %i1
