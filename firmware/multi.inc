! Publish one 24-byte report. %g1 = host registers, %i0/%i1 = positions by ID,
! %o2 = assign_ids result, %o3 = Home, %o4 = scan. Clobbers %o0..%o2, %o5.
! Invalidate the tail first. Publish the matching header last.
! Convert upright (across, down) to GSL (896 - down, across).
.macro multi_point position, id, skip
    cmp \position, 0
    be \skip
    mov 896, %o5
    and \position, 1023, %o1
    sub %o5, %o1, %o1
    sll %o1, 16, %o1
    sethi %hi(\id), %o5
    or %o5, %o1, %o1
    srl \position, 16, %o5
    or %o1, %o5, %o1
    st %o1, [%g1 + %o0]
    add %o0, 4, %o0
.endm

publish_multi:
    st %g0, [%g1 + 20]
    st %g0, [%g1]
    st %g0, [%g1 + 4]
    st %g0, [%g1 + 8]
    st %g0, [%g1 + 12]
    mov 4, %o0
    multi_point %i0, 0x10000000, multi_second
multi_second:
    multi_point %i1, 0x20000000, multi_home
multi_home:
    cmp %o3, 0
    be multi_header
    sethi %hi(0x03a01020), %o1
    or %o1, %lo(0x03a01020), %o1
    st %o1, [%g1 + %o0]
    add %o0, 4, %o0
multi_header:
    sub %o0, 4, %o0
    srl %o0, 2, %o0
    cmp %o2, 15
    bne multi_ready
    sethi %hi(0x8000), %o1
    or %o1, 256, %o1             ! cancel the gesture on unresolved screen IDs
multi_ready:
    or %o1, %o0, %o1
    sll %o4, 16, %o5
    or %o1, %o5, %o1
    st %o4, [%g1 + 16]
    st %o1, [%g1 + 20]
    retl
    st %o1, [%g1]
