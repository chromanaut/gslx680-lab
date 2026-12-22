! Experiment 91. Keep the usual two-contact scan and five-scan correction.
! The padded exclusion grid at 2c00 mirrors the detector's grid at 2000.
! The last screen report is at 3000 + 580, just past the IRQ state.
.set DISTANT, 1
.set PAUSE_RECOVERY, 1
.ifdef FIXED_INPUT
.set LIFT_SIGNATURE, 29          ! 47534c52
.else
.set LIFT_SIGNATURE, 28          ! 47534c51
.endif

.macro pause_init
    st %g0, [%l2 + 580]
    sethi %hi(0x2c00), %o0
    mov 768, %o1
distant_clear:
    subcc %o1, 4, %o1
    bne distant_clear
    st %g0, [%o0 + %o1]
.endm

! %l0 is the original report. Home sets the sign bit, even with a point.
! Keep the original deadline. A screen report restarts only the quiet run.
.macro pause_wait
    cmp %l1, (BASELINE_SCANS + LIFT_WINDOW)
    bg recovery_close
    cmp %l0, 0
    bl recovery_close
    nop
    bg,a recovery_end
    st %l1, [%l2 + 580]
    ld [%l2 + 580], %o0
    sub %l1, %o0, %o0
    cmp %o0, LIFT_SCANS
    bl recovery_end
    nop
.endm

! Mark every above-threshold cell, including non-maxima. The one-cell
! border absorbs edge writes. Marks after a decision are never consulted.
.macro distant_mark
    add %o0, %o4, %o6
    add %o6, 0xc00, %o6
    st %o5, [%o6 - 52]
    st %o5, [%o6 - 48]
    st %o5, [%o6 - 44]
    st %o5, [%o6 - 4]
    st %o5, [%o6]
    st %o5, [%o6 + 4]
    st %o5, [%o6 + 44]
    st %o5, [%o6 + 48]
    st %o5, [%o6 + 52]
.endm

! Compact only new proposals, after checking the unfiltered twelve-entry
! cap. Preserve the initial group on the follow-up. When a screen was
! active, exclude Home and the marked physical neighborhoods.
.macro pause_filter
    ld [%l2 + 580], %o0
    cmp %o0, 0
    be distant_ready
    mov %i5, %i3
    mov %i5, %i6
    add %i4, 8, %o0
    sethi %hi(0x2c00), %o1
    add %o1, 52, %o1
distant_loop:
    cmp %i3, %i2
    bge distant_done
    sll %i3, 2, %o2
    ld [%o0 + %o2], %o3
    srl %o3, 16, %o4
    cmp %o4, 140
    be distant_next
    umul %o4, 205, %o5
    srl %o5, 11, %o5            ! floor(channel / 10) for 0..139
    umul %o5, 10, %o2
    sub %o4, %o2, %o4
    sll %o4, 3, %o4
    cmp %o4, 40                 ! columns 5..9 interleave with 0..4
    bge,a distant_column
    sub %o4, 36, %o4
distant_column:
    umul %o5, 48, %o5
    add %o4, %o5, %o4
    ld [%o1 + %o4], %o4
    cmp %o4, 0
    bne distant_next
    sll %i6, 2, %o2
    st %o3, [%o0 + %o2]
    add %i6, 1, %i6
distant_next:
    ba distant_loop
    add %i3, 1, %i3
distant_done:
    mov %i6, %i2
distant_ready:
.endm

.include "second.inc"
.include "combined.s"
