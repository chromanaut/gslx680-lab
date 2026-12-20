! QEMU only, inserted at wait_index. Keep the prefilled sensor buffers
! constant and advance the scan index once per iteration.
    cmp %l1, BASELINE_SCANS
    ble fake_index
    nop
    sethi %hi(0x100000), %o0
    sll %l1, 5, %o1
    add %o0, %o1, %o0
    ! Save the host report, recovery/peak word and latched GPIO assertion.
.irp offset, 0, 4, 8, 12, 16, 20
    ld [%g1 + \offset], %o1
    st %o1, [%o0 + \offset]
.endr
    ld [%g6 + 8], %o1
    st %o1, [%o0 + 24]
    ld [%i7 + 36], %o1
    st %o1, [%o0 + 28]
    st %g0, [%i7 + 36]
    cmp %l1, BASELINE_SCANS + 24
    be sim_done
    nop
fake_index:
    add %l3, 1, %o0
    and %o0, 3, %o0
    sth %o0, [%g3 + 0x48]
