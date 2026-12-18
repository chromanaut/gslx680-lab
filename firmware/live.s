! Called first or last in the OEM frame loop. Only use caller-saved outputs.
! One code page at 0x4d80, with a byte count at 0x4dfc. Keep the first 16
! completed calls in 0x4e00..0x4fff so slow I2C reads cannot mix frames.
.text
    sethi %hi(0x4c00), %o0
    ld [%o0 + 0x1fc], %o1
    cmp %o1, 512
    bgeu done
    add %o0, %o1, %o2
    sethi %hi(0xff050000), %o3
    ld [0x500], %o4
    st %o4, [%o2 + 0x200]
    lduh [%o3 + 0x48], %o4
    st %o4, [%o2 + 0x204]
    ld [%o3 + 0x80], %o4
    st %o4, [%o2 + 0x208]
    ld [%o3 + 0x84], %o4
    st %o4, [%o2 + 0x20c]
    ld [%o3 + 0x88], %o4
    st %o4, [%o2 + 0x210]
    ld [%o3 + 0x8c], %o4
    st %o4, [%o2 + 0x214]
    sethi %hi(0x6000), %o3
    ld [%o3 - 128], %o4
    st %o4, [%o2 + 0x218]
    ld [%o3 + 192], %o4
    st %o4, [%o2 + 0x21c]
    add %o1, 32, %o1
    st %o1, [%o0 + 0x1fc]
done:
    retl
    nop
