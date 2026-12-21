! Independent page-zero probe. No OEM image, stack, interrupts or ASI stores.
! Use the scan dimensions and slots from setup.s. Either log five reads or stream.
.ifdef COORDINATES
.ifndef BASELINE_SHIFT
.set BASELINE_SHIFT, 5
.endif
.set BASELINE_SCANS, (2 << BASELINE_SHIFT)
.endif
.text
    nop
    nop
    nop
.ifdef COMBINED
    ! On the marked A4, window 3 aliases %i0/%i1 with the scan pointers
    ! in %o0/%o1. Select window 0 before using any windowed register.
    rd %psr, %g2
    andn %g2, 31, %g2
    wr %g2, 0, %psr
    ! Three instructions before %l7. The two below the nop use globals.
    nop
.endif
    sethi %hi(0xff030000), %g1
    st %g0, [%g1 + 4]
    mov -1, %l7
    srl %l7, 16, %l7              ! 0xffff
    st %l7, [%g1 + 16]

    sethi %hi(0xff060000), %g1   ! host registers
    sethi %hi(0x4c00), %g2
    add %g2, 0x280, %g2          ! log at 0x4e80
    st %g0, [%g2 - 4]
    sethi %hi(0xff050000), %g3
    sethi %hi(0xff080000), %g4
    sethi %hi(0x80010000), %g6
    or %g6, 0x101, %g5           ! pre-start control word
    sethi %hi(0x47534c35), %g7
    or %g7, %lo(0x47534c35), %g7

    ld [%g3 + 0x40], %l0
    andn %l0, 2047, %l0
    or %l0, 75, %l0
    st %l0, [%g3 + 0x40]
    ld [%g3 + 4], %l0
    andn %l0, 31, %l0
    or %l0, 5, %l0
    st %l0, [%g3 + 4]
    sethi %hi(0x6000), %l4
    sub %l4, 128, %l4            ! buffer A
    add %l4, 320, %l5            ! buffer B
    st %l4, [%g3 + 0x80]
    st %l5, [%g3 + 0x84]
    st %l4, [%g3 + 0x88]
    st %l5, [%g3 + 0x8c]
    st %g5, [%g4]

.ifdef OMIT_MASK
    nop
.else
    st %l7, [%g3 + 0x58]
.endif
.ifdef SEQUENCE
.include "sequence.inc"
.endif
    sethi %hi(0x00197fff), %l0
    or %l0, %lo(0x00197fff), %l0
.ifdef OMIT_CONTROL
    nop
.else
    st %l0, [%g4 + 0x4c]
.endif

    sethi %hi(0xaaaaaaaa), %l6
    or %l6, %lo(0xaaaaaaaa), %l6
    mov 640, %l0
fill:
    subcc %l0, 4, %l0
    bne fill
    st %l6, [%l4 + %l0]

    mov -2, %l1                   ! ignore the first two index changes
    lduh [%g3 + 0x48], %l3
    st %l3, [%g1 + 56]           ! B8 holds the initial index
.ifdef IDLE
    nop
.else
    st %g6, [%g4]                ! release scan control, interrupts still masked
.endif
.ifdef IRQ
    sethi %hi(0xff000000), %i7
    st %g0, [%i7 + 0x20]         ! idle low
    mov 0, %o7                   ! previous report
.endif
wait_index:
    sethi %hi(65536), %l2
poll:
    lduh [%g3 + 0x48], %l0
    cmp %l0, %l3
    bne sampled
    nop
    subcc %l2, 1, %l2
    bne poll
    nop
sampled:
.ifdef LIVE_PEAKS
    ! Complete the previous slot before selecting the next one.
    cmp %l1, BASELINE_SCANS
    bg,a peak_timed
    st %l2, [%g6 + 300]
peak_timed:
.endif
.ifdef SCAN_BUDGET
    ba budget_sample
    nop
budget_return:
.endif
.ifdef STREAM
    add %l3, 1, %o0
    and %o0, 3, %o0
    cmp %l0, %o0                 ! also rejects a poll timeout (unchanged index)
    bne stopped
    mov %l0, %l3
    addcc %l1, 1, %l1
.ifdef BOOT_TIMING
    bl wait_index
    nop
    bne baseline
    nop
    st %g0, [%g1]                ! no usable report yet
    ba wait_index
    st %g7, [%g1 + 48]           ! B0 = 47534c35 after both warm-up intervals
baseline:
.else
    ble wait_index               ! skip the same two warm-up intervals
    nop
.endif
.ifdef COORDINATES
.include "coordinates.inc"
.else
    add %g7, 1, %o0              ! 47534c36 identifies continuous acquisition
    st %o0, [%g1 + 48]
    ba wait_index
    st %l1, [%g1 + 52]           ! B4 counts observed index changes after warm-up
.endif
stopped:
    st %g5, [%g4]
    ba stopped
    st %g0, [%g1 + 48]           ! invalidate the capture until reset
.else
    mov %l0, %l3
    addcc %l1, 1, %l1
    ble wait_index
    nop
    st %l2, [%g2 + 4]            ! polls remaining, zero on timeout
    mov 640, %o2
visit:
    subcc %o2, 32, %o2
    bne visit
    ld [%o2 + 0x780], %o5        ! one conflict read per 32-byte line
    mov 0, %o3
    mov 0, %o4
copy:
    ld [%l4 + %o4], %o0
    ld [%l5 + %o4], %o1
    add %o2, %o0, %o2
    add %o3, %o1, %o3
    add %g2, %o4, %o5
    st %o0, [%o5 + 16]
    st %o1, [%o5 + 316]
    add %o4, 4, %o4
    cmp %o4, 300
    bne copy
    nop
    std %o2, [%g2 + 8]
    lduh [%g3 + 0x48], %l0
    sll %l1, 16, %o0
    sll %l3, 8, %o1
    or %o0, %o1, %o0
    or %o0, %l0, %o0
    st %o0, [%g2]
    cmp %l1, 5
    bne wait_index
    add %g2, 616, %g2

    st %g5, [%g4]                ! return to the pre-start state before publishing
    mov 3080, %o0
    st %o0, [%g2 - 3084]
    st %g7, [%g1 + 48]
    mov 0, %l0
heartbeat:
    add %l0, 1, %l0
    ba heartbeat
    st %l0, [%g1 + 52]
.endif
