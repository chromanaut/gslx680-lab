! Raw two-peak centroids, independent Home, five-scan recovery and GPIO9.
.set COMBINED, 1
.set IRQ, 1
.set SEPARATE_BEZEL, 1
.set RECOVERY, 1
.set LIFT_SCANS, 5
.set LIFT_WINDOW, 1024
.set LIFT_JOIN, 1
.ifdef COMBINED_REPLAY
.ifdef OMIT_RELEASE_IRQ
.set LIFT_SIGNATURE, 20           ! 47534c49
.else
.set LIFT_SIGNATURE, 19           ! 47534c48
.endif
.else
.ifndef LIFT_SIGNATURE
.set LIFT_SIGNATURE, 18           ! 47534c47
.endif
.endif
.include "dual.s"

! %l0 holds the original active regions. Preserve these for the IRQ decision
! even when ambiguous screen IDs produce a cancellation instead of a point.
combined_report:
    ld [%l2 + 568], %i0
    ld [%l2 + 572], %i1
    ld [%g6 + 304], %o0
    ld [%g6 + 308], %o1
    ld [%g6 + 296], %o2
    call assign_ids
    srl %o2, 16, %o2
    st %i0, [%l2 + 568]
    st %i1, [%l2 + 572]
    srl %l0, 31, %o3
    call publish_multi
    mov %l1, %o4
.ifdef SECONDARY_TIMING
    ! The original centroids have been consumed. Save the assigned
    ! positions in ID order and the header just written by publish_multi.
    st %i0, [%g6 + 304]
    st %i1, [%g6 + 308]
    st %o1, [%g6 + 312]
    st %g0, [%g6 + 316]
.endif
    ! Calls overwrite %o7. Restore the preceding report for release pulses.
    ld [%l2 + 576], %o7
    ba combined_return
    st %l0, [%l2 + 576]

.include "tracking.inc"
.include "multi.inc"
