! Experiment 162. Observe two earlier quiet grids without changing reports.
! 2800: phase 1..12 while collecting, negative source age when frozen.
! 2804: next destination offset (oldest when full), 2808: shift count.
! 2810 and 2928: two 280-byte screen snapshots. Home is excluded.
.set SNAPSHOTS, 1
.ifndef LIFT_SIGNATURE
.set LIFT_SIGNATURE, 39
.endif

! At check_rise entry %l2 = 3000. Preserve both peaks, Home and %o7.
.macro snapshot_step
    sethi %hi(0x2800), %o0
.ifdef SNAPSHOT_TABLE
    ! The bridge seeds the last measured scan. Leave the observer stable
    ! for readback while normal reporting and poll counting continue.
    ld [%o0 + 12], %o1
    cmp %l1, %o1
    bgu snap_skip
    nop
.endif
    ld [%l2 + 580], %o1
    cmp %o1, 0
    be snap_reset                ! never paused
    ld [%l2 + 564], %o1
    cmp %o1, 0
    ble snap_reset               ! pending or closed without shifts
    cmp %i0, 180
    bge snap_reset
    cmp %l6, 0
    bne snap_reset               ! raw screen or Home
    ld [%l2 + 1028], %o2
    cmp %o2, 13
    be,a snap_count
    ld [%l2 + 1024], %o2         ! overflow kept the initial group
snap_count:
    ld [%o0 + 8], %o3
    cmp %o2, %o3
    bne,a snap_restart           ! a successful join changed the shifts
    mov 0, %o1
    ld [%o0], %o1
snap_restart:
    cmp %l7, 116
    bl snap_quiet
    cmp %o1, 0
    bl snap_frozen
    cmp %o1, 10
    bl snap_reset                ! need two complete snapshots
    cmp %l7, 180
    bge snap_reset               ! abrupt return
    sll %i4, 2, %o3
    ld [%l2 + %o3], %o3
    cmp %o3, 0
    be snap_reset                ! approach must start on a shifted cell
    sub %g0, %o1, %o1            ! phase already equals age at approach
    ba snap_done
    st %o1, [%o0]
snap_frozen:
    cmp %o1, -32
    ble snap_reset
    sub %o1, 1, %o1
    ba snap_done
    st %o1, [%o0]

snap_quiet:
    st %o2, [%o0 + 8]
    cmp %o1, 0
    bg snap_advance
    nop
    mov 0, %o1
    st %g0, [%o0 + 4]
snap_advance:
    add %o1, 1, %o1
    cmp %o1, 13
    be,a snap_phase
    mov 10, %o1
snap_phase:
    st %o1, [%o0]
    cmp %o1, 7
    be snap_copy
    cmp %o1, 10
    bne snap_done
    nop
snap_copy:
    ! Six scans back in the eight-slot ring. Read only offsets 12..291.
    sub %l1, 6, %o2
    and %o2, 7, %o2
    umul %o2, 320, %o2
    sethi %hi(0x5400), %o3
    add %o3, 12, %o3
    add %o3, %o2, %o3
    ld [%o0 + 4], %o2
    add %o0, 16, %o4
    add %o4, %o2, %o4
    xor %o2, 280, %o2
    st %o2, [%o0 + 4]
    mov 280, %o5
snap_word:
    subcc %o5, 4, %o5
    ld [%o3 + %o5], %o6
    bne snap_word
    st %o6, [%o4 + %o5]
    ba snap_done
    nop
snap_reset:
    st %g0, [%o0]
    st %g0, [%o0 + 4]
    st %g0, [%o0 + 8]
snap_done:
.ifdef SNAPSHOT_TABLE
    ! Phase after scans 17..54 at 2a40..2ad7, clear of both grids.
    ld [%o0], %o1
    sll %l1, 2, %o2
    add %o0, 576 - 17 * 4, %o3
    st %o1, [%o3 + %o2]
snap_skip:
.endif
.endm

.include "margin.s"
