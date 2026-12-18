! Called by the OEM dispatcher or by restart.s at 0x4d80.
! Save 16 records in 0x4e00..0x4fff. The last word of this page is the byte count.
.text
    sethi %hi(0x4c00), %o0
    ld [%o0 + 0x1fc], %o1
    cmp %o1, 512
    bgeu done
    add %o0, %o1, %o2
    ld [0x500], %o4             ! OEM frame or independent heartbeat
    st %o4, [%o2 + 0x200]
    sethi %hi(0xff050000), %o3
    lduh [%o3 + 0x48], %o4     ! index, read at the width used by routine 1304
    st %o4, [%o2 + 0x204]
    ld [%o3 + 0x04], %o4
    st %o4, [%o2 + 0x208]
    ld [%o3 + 0x40], %o4
    st %o4, [%o2 + 0x20c]
    sethi %hi(0xff080000), %o3
    ld [%o3 + 0x08], %o4
    st %o4, [%o2 + 0x210]
    ld [%o3 + 0x54], %o4
    st %o4, [%o2 + 0x214]
    ld [%o3 + 0x7c], %o4
    st %o4, [%o2 + 0x218]
    ld [%o3 + 0x80], %o4
    st %o4, [%o2 + 0x21c]
    add %o1, 32, %o1
    st %o1, [%o0 + 0x1fc]
done:
    retl
    nop
