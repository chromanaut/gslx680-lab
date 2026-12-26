! QEMU only, inserted at wait_index. Keep the prefilled sensor buffers
! constant and advance the scan index once per iteration.
    cmp %l1, BASELINE_SCANS
    ble fake_index
    nop
.ifdef RISE
.ifndef FIXED_INPUT
    ! Save the shifts for the next scan before publishing this report.
    ! This catches early or transient changes even if the last table agrees.
    sethi %hi(0x300000), %o0
    umul %l1, 564, %o1
    add %o0, %o1, %o0
    sethi %hi(0x3000), %o1
    mov 564, %o2
save_shift:
    subcc %o2, 4, %o2
    ld [%o1 + %o2], %o3
    bne save_shift
    st %o3, [%o0 + %o2]
.endif
.endif
.ifdef SNAPSHOT_SUPPORT
    ! Verify the active reference and its hold flag after the extra walk.
    sethi %hi(0x500000), %o0
.ifdef APPROACH_WAIT
.ifdef CONFIRMED_RETRY
    umul %l1, 292, %o1
.else
    umul %l1, 288, %o1
.endif
.else
    umul %l1, 284, %o1
.endif
    add %o0, %o1, %o0
    sethi %hi(0x3000), %o1
    ld [%o1 + 584], %o2
    st %o2, [%o0 + 280]
.ifdef APPROACH_WAIT
    ld [%o1 + WAIT_AGE], %o2
    st %o2, [%o0 + 284]
.ifdef CONFIRMED_RETRY
    ld [%o1 + RETRY_USES], %o2
    st %o2, [%o0 + 288]
.endif
.endif
    sethi %hi(0x2c00), %o1
    mov 280, %o2
save_active:
    subcc %o2, 4, %o2
    ld [%o1 + %o2], %o3
    bne save_active
    st %o3, [%o0 + %o2]
.endif
.ifdef SNAPSHOTS
    ! QEMU only. Save phase, selector, shift count and both full grids.
    sethi %hi(0x400000), %o0
    umul %l1, 576, %o1
    add %o0, %o1, %o0
    sethi %hi(0x2800), %o1
    mov 576, %o2
save_snapshot:
    subcc %o2, 4, %o2
    ld [%o1 + %o2], %o3
    bne save_snapshot
    st %o3, [%o0 + %o2]
.endif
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
