# Inside the Eegoread A4 touch controller

[Lab overview](README.md) · [Experiment index](docs/experiments/README.md) · [Findings](FINDINGS.md)

The ESP32-S3 loads a program into the touch controller over I²C.
That program configures the sensor, processes scans and publishes contacts.
The [counter](firmware/counter.s) exercises the processor independently.
The [recordings](FINDINGS.md) cover both OEM and independent probes on one A4 Lite.

**Measured** means we checked the image bytes or observed the device.
**Inferred** means the instructions and data support the interpretation.
**Hypothesis** marks an explanation that still needs a hardware test.
All addresses below are hexadecimal.

- **Hardware** · [Memory map](#image-and-memory-map) · [Processor](#processor-and-interrupts) · [Host interface](#host-interface)
- **Scan engine** · [OEM processing](#from-scan-to-report) · [Registers](#scan-registers) · [Buffer visibility](#buffer-visibility) · [Independent scans](#independent-scan-acquisition)
- **Single touch** · [Coordinates](#controller-coordinate-reports) · [Interrupts](#touch-interrupt-on-gpio9) · [Bezel](#independent-bezel-report) · [Lift recovery](#one-correction-after-lift)
- **Multi-touch** · [Report format](#multi-touch-report) · [Timing](#combined-scan-timing) · [Gestures](#continuous-gesture-recording) · [Interrupts](#interrupt-driven-multi-touch-reads) · [Resets](#multi-touch-reset-trials)

## Image and memory map

**Measured.** The A4 and A4 Lite V1.1.7 flash backups each contain one identical 36,696-byte table at offset `0x21C90C`.
[The extractor](tools/images.py) identifies it by SHA-256 so it can also find it at other offsets.

Each of 139 pages starts with one register/value pair selecting the page at `F0`, followed by 32 pairs writing offsets `00, 04, …, 7C`.
Both fields are little-endian 32-bit integers.
The bridge packs each page into one page byte and 128 data bytes.
That gives 17,931 packed bytes and 17,792 bytes of controller RAM.

To reconstruct memory, place each word at `page × 0x80 + offset`.
Decode the little-endian integer first, then present each instruction to a SPARC disassembler in big-endian order.
The upload order in decimal is 2–9, 30–31, 0–1, 26–29 and 32–154.

| CPU address | Contents inferred from the OEM program |
|---|---|
| `0000–00FF` | Reset entry and markers |
| `0100–04FF` | Panel settings, including a register/value list at `0480` |
| `0500–0CFF` | Unloaded workspace. Counter at `0500`, report header at `0514`, contacts at `0710`, stack descending from `0CF8` |
| `0D00–0EFF` | Startup and utility routines |
| `0F00–0FFF` | Function tables and exclusive program end at `0FF8` |
| `1000–4C93` | Trap handler and main program |
| `4C94–4CFF` | Zero padding |
| `4D00–4D7F` | Identification block, including `1688` and a September 2019 build date |
| `5F80–60BF`, `60C0–61FF` | Two 320-byte scan buffers observed during operation |

## Processor and interrupts

**Measured.** The controller ran our SPARC instructions from page zero.
The OEM code uses SPARC V8 multiply and divide instructions, register windows and branch delay slots.

**Inferred.** Reset sets up the stack and calls `0D00`.
Startup sets the trap base to `1000`, initializes peripherals through `1A18` and loops on a write to `%asr19`.
The trap handler dispatches on the trap type in `%tbr`.
It handles register window overflow and underflow, division by zero and interrupt levels 5 and 8.
Level 5 calls the frame routine at `23D4`.
The two interrupt paths write different bits to `FF030010`, consistent with interrupt acknowledgement.

**Hypothesis.** Cache-control writes through ASI 2, `%asr17 = 0x2342` and the apparent idle loop suggest a LEON-compatible core.
The precise implementation remains unknown.
The ID register returned `B4820000` on our Lite, so the image's `1688` marker alone is insufficient to identify the silicon.

### Startup register window

**Measured on the marked A4.** After a power-on failure, the v0.2.0
program matched all 22 uploaded pages before execution. After startup,
422 bytes differed across the first four pages. No signature or scan
count appeared. The status register read `F3902FC3` in a separate probe.
In window 3, writing `333` and `444` to `%i0` and `%i1` also changed
`%o0` and `%o1` from `111` and `222` to those values (hex).
In window 0 the two pairs kept distinct values.

This explains how clearing the peak and channel registers in
[coordinates.inc](firmware/coordinates.inc) zeroed the scan and sum
pointers. The next calibration stores could then overwrite code.
We do not know why the chip entered window 3.

[Combined startup](firmware/independent.s) clears only the five current
window bits of `%psr`. A nop and two instructions using global registers
allow the write to take effect before the first use of `%l7`.
All combined variants share this entry. Earlier standalone probes can
still inherit the starting window.

A RAM test set the window with a separate program, then checked the
register pairs before loading the unmodified candidate. Four starts
began in window 3, including two with a GPIO3 reset after selection.
Two controls began in window 0. All six ended in window 0, matched
all 22 pages before and after execution, and returned 25 clear reports
each with the counter advancing from 65 to 104. An earlier diagnostic
stopped during the initial control with a read error and did not establish
its cause. These tests used USB power on one A4.

Run `python3 -m tools.boundary_sim` with LLVM and `qemu-system-sparc`
to start in window 3, check the status change and verify 24 quiet
reports. The simulator checks the window selection independently of
the hardware alias.

## Host interface

The [bridge](bridge/main/probe.c) uses address `40`, GPIO2 for SDA, GPIO1 for SCL, GPIO3 for reset and GPIO9 for IRQ.
It holds reset low for 20 ms, releases it for 50 ms, probes `F0` and runs the A4 reset sequence.
It writes each page in two 64-byte bursts while the core is stopped, then starts, clears and restarts the core.

| I²C register | Function |
|---|---|
| `00–7F`, `F0` | Window into RAM and its page selector |
| `80` | The host writes 3 before startup. The running OEM program publishes the report header here. |
| `84` onward | Four bytes per contact, little-endian Y then X. The low 12 bits of each word hold the coordinate. The upper nibbles hold the key flag and track ID respectively. |
| `B0`, `B4` | OEM self-check result and frame counter. Our counter uses these for its signature and heartbeat. |
| `B8`, `BC` | Startup state and status flags. An unexpected trap writes `5A5A00tt` to `BC`, where `tt` is the trap type. Read it before reset clears it. |
| `E0`, `E4` | Write `88` to `E0` to stop and `00` to start. The bridge writes `04` to the clock register `E4`. |
| `FC` | Four-byte chip ID |

**Inferred.** Host register `80` maps to CPU address `FF060000`.
In the routine at `4A4C`, the store at `4A90` copies contacts before `4BC0` writes the header.
Byte 0 holds the count.
Some paths skip inserting the frame counter into bytes 2–3.
A reader can still catch an old header with new coordinates unless the hardware latches the report.
The datasheet recommends using IRQ or requiring two matching reads when polling.

## OEM self-check

**Measured.** Reconstruct the image and add its 32-bit words modulo 2³² over the half-open ranges `[0000, 0500)` and `[0D00, 4C94)`.
Omit the words at `01FC` and `0200`.
Both backups give `5A5A5A5A`, the value observed at `B0`.

**Inferred.** Routine `2314` reads the upper bound from `0FF8`.
It skips the calculation if `0180` already holds `5A5A5A5A`.
That word is `AB8C3BBA` here.
The sum excludes the identification block and cannot establish that scanning is live.
The extractor independently checks the entire OEM table by SHA-256.

## From scan to report

**Inferred.** Startup writes alternating addresses `5F80` and `60C0` into four slots at `FF050080–FF05008C`.
Routine `1304` reads a halfword at `FF050048` and selects slot `(index + 3) & 3`.
The first 41 counter values take a startup path that includes accumulating and scaling samples.
After that, the loop at `23F4` walks up to 24 processing routines starting at the pointer table at `0F04`.
Entry 23 publishes the report.
After each call the dispatcher checks `0584` and can exit early.

**Measured.** Each buffer holds 160 halfwords.
The [sweeps and bezel tests](FINDINGS.md) map 140 channels to the screen and channel 140 to the bottom-center sensor.
The final ten halfwords stayed at `AAAA`.

**Measured.** [Live samples](FINDINGS.md#4-which-buffer-changes-during-live-acquisition) confirmed the alternating slot addresses.
At the start of processing, the first word of the buffer selected by routine `1304` changed on every observed frame transition.
At the end we saw only every fourth frame, consistent with early exits.
The interval between these calls does not establish the touch report rate.

[The startup test](#startup-write-order) isolates the write that starts the index advancing.

The [startup reference](#oem-startup-reference) is subtracted during normal processing.
Writes to `FF080000` and nearby registers appear to configure the analog front end.
The individual fields remain unidentified.

## OEM startup reference

**Inferred from both V1.1.7 images.** On the path through counter zero,
the branch at `23E8` keeps counts 0–40 out of normal dispatch. These are
decimal counts. The following addresses are hexadecimal.

| Count | Work |
|---|---|
| 0 | Self-check, state initialization and register setup. |
| 2, 4, …, 20 | Ten passes through `1544` with an increasing argument. Reads and comparisons against the target at `0348` influence bit adjustments through `13A4`. |
| 21 | Restore settings and call the self-check again. |
| 22–24 | Clear 80 words at `6200` via `1C64`. |
| 25–40 | Select the current buffer via `1304` and accumulate 16 times at `6200`. |
| 40 | Scale the result in place and call the hook at `0FD8`. |
| 41 onward | Enter the dispatch loop. The first recorded call in experiment 4 had count 41. |

The indirect call through `0FC0` reaches `2750`. Each packed word holds two
channels. On the ninth input it halves the accumulated sum with a mask to
isolate the lanes. It also halves each incoming lane from input nine through
sixteen. At count 40, `1C84` with divisor eight divides the two lanes
separately for the 75 data words. This approximates a 16-scan mean with
integer truncation. It mixes both banks.

The evidence for a baseline is what happens next. In normal dispatch,
`2B34` accumulates a new group in `6340`. The count at `0554` starts at four
(the value at `0334` plus one). The path through `2CE8` scales the current
grid and passes it and `6200` to `27D0` through the pointer at `0FD0`.
That routine subtracts the reference channel by channel. Earlier exits can
skip later dispatch stages. See [measured cadence](FINDINGS.md#54-how-often-does-the-oem-program-report).

This describes one initialization path. Code in `1704` also examines
retained markers and can set the counter to 21 or 41. We have no timing
for those paths. The checksum at B0 alone cannot distinguish them.

### Candidates for the scan interval

The [seven register readings](#scan-registers) do not include all the
settings that differ between programs. Among the writes in `1A18`:

- `FF000030` receives 3 from `0338`. Its function is unknown.
- `FF080074` receives the word at `032C`. Another path selects `0330`.
- `1280` derives a related set of values for `FF080084`, `88` and `8C`
  from `0374` and a condition involving `FF080054`. With the initial
  `01FC` zero and the observed low bits `114`, the intermediate value
  would be floor(300 × 841 / 1024) = 246.

These are candidates for comparative readback. No field is established
as a clock divider. The independent code leaves these settings alone.
The CPU poll count and the elapsed time of the same scan are both needed
to distinguish a change in CPU speed from a change in acquisition time.

## How the live probe works

For `--live` and the live phase of `--registers`, [the builder](tools/images.py) prepares two additional page writes for the halted core.
The first replaces the dispatch table page, placing a call to `4D80` before or after the original 24 calls in their original order.
The zero terminator moves to `0F68`.
The unused word at `0F6C` holds the additive inverse of the new address so the self-check sum stays unchanged.
The second write places the selected sampler just beyond the identification block, outside the checksum range.

The [`--live` routine](firmware/live.s) saves 16 records of 32 bytes each in `4E00–4FFF`.
It reads the frame count at `0500`, the index, all four slots and one word from each buffer.
It updates the byte count at `4DFC` after each record and stops recording at 512 bytes.
The bridge waits for that count before reading over I²C.
We tested this use of RAM on one A4 Lite with the V1.1.7 table.

## Scan registers

**Measured.** The [register sampler](firmware/registers.s) uses the same capture area and record size as the live probe.
It reads seven registers at the widths used by the OEM code and writes only to RAM.
For the baseline and restart phases, [our page-zero program](firmware/restart.s) clears the byte count and calls that sampler every 65,536 heartbeat ticks.
It uses `0500` for the heartbeat and publishes `47534C33` at B0.
The bridge reads all live samples before replacing page zero and reusing the sampler at `4D80`.
[The comparison](FINDINGS.md#5-which-scan-settings-change-after-restart) covers the full software restart sequence, so we cannot attribute a change to a specific step.

**Inferred.** Startup at `1A18` halves the value at `047C` (decimal 10) and puts the result in the low five bits of `FF050004`.
It multiplies that result by the value at `02F8` (decimal 15) for the low eleven bits of `FF050040`.
The observed values of 5 and 75 fit a row length and total length in 32-bit words.
That leaves five words of padding in each 320-byte buffer.

Startup also masks `FF080054` to nine bits.
For the observed result `114`, the code following the branch at `1B0C` writes back the masked value and sets `FF080080` to 6.
At `1B48` the code clears the upper ten bits of `FF08007C`.
These operations account for the measured bit changes, though the function of those fields remains unknown.

## Independent register setup

**Measured.** The [setup program](firmware/setup.s) fits in pages zero and one.
After checking the counter signature, the bridge halts the core, uploads both pages and starts it once.
The probe publishes `47534C34` at B0 and records the index and six register words every 65,536 heartbeat ticks.

After the first sample it changes only the low five bits of `FF050004` and low eleven bits of `FF050040`, then fills all four address slots.
It uses individual 32-bit transfers for these registers and paired transfers for the saved words in aligned RAM.
After sample 15 it restores the six words from the first record at `4E08–4E1F`.
The final sample [verified the restoration](FINDINGS.md#6-can-we-set-the-scan-registers-without-the-oem-program).
The probe never writes to the `FF080000` bank.

## Startup write order

**Measured.** At `1AE8` startup writes `80010101` to `FF080000`.
Its final two stores write `FFFFFFFF` to `FF030004` at `1BD0` and `80010000` to `FF080000` at `1BD4`.
The latter clears bits 8 and 0 relative to the earlier write.

For `--startup`, [the builder](tools/images.py) replaces the instruction at `1BCC` with an unconditional branch that skips its delay slot.
The skipped word at `1BD0` balances the original checksum.
The [probe](firmware/startup.s) enters at `4D80` for mask first or `4D88` for control first.
It uses the original register window to issue both writes and return to the caller.
The bridge starts the modified RAM copy once and waits for a byte count of 384 at `4E7C`.

The 16 records in `4E80–4FFF` cover four intervals before either store, eight between stores and four after both.
Each `J` line gives six hexadecimal words.

| Word | Meaning |
|---|---|
| 1 | Record number in the low byte. Bit 8 marks the mask write and bit 9 the control write. |
| 2–3 | Last index at `FF050048` and cumulative changes observed while polling it 8,192 times per interval |
| 4 | Frame counter at `0500` |
| 5–6 | Counts of 32-bit words different from `AAAAAAAA` among the 80 words at each of `5F80` and `60C0` |

**Inferred.** [The two orders](FINDINGS.md#7-which-write-advances-the-scan-index) separate scan index progress from CPU frame handling.
The fields are read sequentially and interrupts can extend an interval.
The observed change count gives a lower bound on index transitions.

## Buffer visibility

**Measured.** The frame handler calls `0DB8` at `23D8` before reading the frame counter.
At `0DC4` that routine writes `0041000F` to address zero through SPARC address space identifier (ASI) 2.
[Our probe](firmware/visibility.s) repeats that store once.
[The control](firmware/visibility_nop.s) substitutes a no-op.
CI checks that the two assembled programs differ only at that instruction.

Both enter at `4D80` and use the [sampling loop](firmware/startup_sample.inc) from experiment 7.
They write scan control after record 4, execute the test instruction after record 8 and enable interrupts after record 12.
Record 9 polls the index once instead of 8,192 times before counting words in both buffers again.
The logs use `N` for the no-op and `V` for the ASI 2 write.
The first word holds the record number with bit 10 set after the test instruction.
The other five fields match experiment 7.

**Hypothesis.** [The immediate change in visible words](FINDINGS.md#8-what-does-the-asi-2-write-change) is consistent with invalidating cached data.
The experiment does not identify which bits of the store matter, the exact cache operation or whether the two buffers hold complete scans.

## Scan freshness

**Measured.** [Both probes](firmware/freshness.s) start scanning in the OEM startup window and leave frame interrupts masked while recording.
They skip two index transitions, then record the next 16.
Both issue the ASI 2 store before the first read.
For the remaining reads [the single-write variant](firmware/freshness_once.s) replaces the repeated store with a no-op.
CI checks that this is the only instruction difference.

Each `W` (once) or `X` (each) record has six hexadecimal words.

| Word | Meaning |
|---|---|
| 1 | Record number in the upper 16 bits, then one byte each for the scan index before and after reading |
| 2 | OEM frame counter at `0500` |
| 3–4 | First words at `5F80` and `60C0` |
| 5–6 | Sums modulo 2³² of the first 75 words in A and B, excluding the five padding words |

The probe bounds each wait at 65,536 index polls and re-enables interrupts even on timeout.
An early version returned immediately and the OEM frame counter stalled at 1.
We excluded that run and added a bounded delay after enabling interrupts.
The runner checks that OEM processing resumes and rejects mixed indices, skipped steps or a nonzero frame counter in the capture.

**Inferred.** [The observed updates](FINDINGS.md#9-is-one-asi-2-write-enough) support repeating the store before reading each selected buffer.
The measurements leave the cache mechanism and the exact set of stale words unresolved.

## Word map

**Measured.** The [single-write](firmware/word_map_once.s) and [repeated-write](firmware/word_map.s) probes reuse the scan freshness loop.
They preserve its read order and save each word as they sum it.
CI checks that the assembled pair differs only at the second ASI 2 store.

Five 616-byte records occupy `4E80–5A87`.
The probe publishes the total byte count at `4E7C` after the fifth record.
Each `Y` (once) or `Z` (each) record contains 154 hexadecimal words.

| Word | Meaning |
|---|---|
| 1–2 | Record and index marker, then the frame counter, as in experiment 9 |
| 3–4 | Sums modulo 2³² for A and B |
| 5–79 | A data words 0–74 |
| 80–154 | B data words 0–74 |

The bridge and runner independently recompute both sums.
The runner applies the same index and frame checks as in experiment 9.
OEM processing resumed after all four captures.

**Hypothesis.** [The eight changing words](FINDINGS.md#10-which-words-change) start at `60C0 + 16 × 4 = 6100` and span 32 bytes.
The frame counter at `0500` and this block share the same low ten address bits.
Reading the counter before each scan buffer pass might evict that block from cache.
The measurements alone establish neither the cache geometry nor the effect of the counter read.

## Counter read test

**Measured.** Three variants of the [word map loop](firmware/freshness.s) issue a single ASI 2 store on the first recorded transition.
To fit the two-page limit, all three omit experiment 10’s two preliminary first-word loads.
The sum loop still reads all 75 data words from each buffer.
CI checks that the assembled programs differ at exactly one instruction immediately before that loop.

| Log tag | Instruction | Effect |
|---|---|---|
| [`1`](firmware/counter_read.s) | `ld [0x500], %o4` | Read the frame counter |
| [`2`](firmware/counter_skip.s) | `nop` | Skip the read |
| [`3`](firmware/counter_shift.s) | `ld [0x520], %o4` | Read 32 bytes farther along |

The next instruction overwrites `%o4`, so the loaded value never enters the sums or the log.
Word 2 of the first and last records holds separate counter readings taken before starting the scan engine and after the fifth pass.
The three middle records carry `FFFFFFFF` in that field.
The runner checks both endpoint readings for zero and verifies the three markers.
OEM processing resumed after all six runs.

**Inferred.** [The recurring changes](FINDINGS.md#11-does-reading-the-counter-change-the-result) started at `6100` for a read at `0500` and at `6120` for a read at `0520`.
Both pairs are `5C00` bytes apart.
A load could evict a 32-byte cache line containing older B samples and force the next buffer read to fetch new data.
These results leave the cache size, associativity and exact ASI 2 operation open.

## Line boundaries

**Measured.** [The builder](tools/images.py) assembles the [counter read probe](firmware/counter_read.s) ten times with a fixed `READ_ADDRESS` for each variant.
CI checks each program against experiment 11, allowing only the address in the load before the buffer walk to vary.
The bridge selects a prebuilt program by tag and resets the controller for each address.
Each program still issues just one ASI 2 store.

Tags `a` through `j` correspond to `04FC` through `0520` in four-byte steps, even in reverse order.
Each tag starts a new group of five [word maps](#word-map) with experiment 11’s counter markers.
The runner compares records only within a group and checks that OEM processing resumes for each address.

**Inferred.** For every tested address `p`, the [first changed word in B](FINDINGS.md#12-where-does-the-changing-block-move) started at `(p & ~0x1F) + 0x5C00`.
For example, `04FC` falls in the block starting at `04E0`, which corresponds to `60E0` in B.
The common offset suggests a cache conflict.

## Conflict period

**Measured.** The [period sweep](FINDINGS.md#13-how-often-do-the-same-words-change) reuses the line sweep’s five-record probe.
Tags `k` through `z` select loads at `0000` through `0F00` in steps of `0100`.
The probe discards the loaded value and starts with a fresh controller reset for each address.

The two changing blocks start at `5F80 + 32 × 4 = 6000` in A and `60C0 + 16 × 4 = 6100` in B.
In both cases the block and the test address shared their low ten bits.
The other two offsets, `0200` and `0300` modulo `0400`, match no data word in either buffer.
OEM processing resumed after all 32 starts.

**Inferred.** A simple cache model uses five bits for the byte within a 32-byte line and the next five bits for one of 32 sets.
In that model a load at `0500` can evict the line at `6100`, making new scan data visible on the next read.
A direct-mapped cache with this layout would hold 1 KiB.
The sweep measures the conflict period and leaves the number of lines per set unresolved.

## Buffer eviction

**Measured.** The [probe](firmware/eviction.s) visits one word per predicted cache line before each pass through both buffers.
Subtracting `5800`, a multiple of the measured `0400` period, maps A and B to ordinary RAM addresses with the same low ten bits.

| Buffer | Scan line starts | Corresponding read addresses |
|---|---|---|
| A | `5F80–60A0` | `0780–08A0` |
| B | `60C0–61E0` | `08C0–09E0` |

The loop subtracts 32 from a 640-byte offset before each load.
The branch delay slot executes the load even at offset zero, giving 20 loads from `09E0` down to `0780`.
The sum loop overwrites the loaded value and reuses the zero offset as A’s initial sum.

Tag `5` selects that loop.
The [control](firmware/eviction_control.s) uses tag `4` and changes just the load to read `0600` every time.
The [repeated-write variant](firmware/eviction_each.s) uses tag `6` and replaces one control no-op with an ASI 2 store on later scans.
CI checks both instruction differences.

All variants retain the five word maps and endpoint counter checks from experiment 11.
OEM processing resumed after all nine runs.
For the [channel comparison](FINDINGS.md#14-can-ordinary-reads-replace-repeated-asi-2-writes), the runner compares each 16-bit half of words 0–69 and the low half of word 70 separately.
The line count uses all 75 data words, including the three in the final line.

**Inferred.** The address-dependent changes support eviction of cached scan data by ordinary loads.
The test does not establish the exact ASI 2 operation or whether every sample is current.

## Initial ASI 2 write

**Measured.** The [fixed-address](firmware/eviction_fixed_only.s) and [conflict-read](firmware/eviction_lines_only.s) probes use tags `7` and `8` respectively.
Each replaces the single `sta` in its [experiment 14](#buffer-eviction) counterpart (tags `4` and `5`) with a no-op in the same branch delay slot.
CI compares the assembled pairs instruction by instruction.
The firmware still runs OEM startup up to the hook at `1BCC`.
OEM processing resumed after all eight captures.

[The first record](FINDINGS.md#15-does-the-probe-need-the-first-asi-2-write) differs from [experiment 8](#buffer-visibility) in when the probe first reads the buffers.
Experiment 8 read the startup fill before starting scans.
Here the probe starts scanning, skips two index changes and first reads both buffers on the third change.
The runner counts words different from `AAAAAAAA` in that record and compares subsequent records with their immediate predecessors.

**Inferred.** The earlier reads in experiment 8 could have cached the startup fill.
The fixed-address control in this experiment could instead have cached the first scan data it read.
That would explain why it saw data initially but no later updates.
The comparison does not isolate any ASI 2 operations in the OEM startup path.

## Independent scan acquisition

**Measured.** The bridge resets the controller, runs the counter and checks its signature.
It then halts the core, replaces pages 0–2 with a [standalone program](firmware/independent.s) and starts it once.
The program uses no stack, interrupts, OEM routine or ASI 2 store.

All variants set the dimensions and four slots from experiment 6, write `80010101` to `FF080000` and fill the two buffers with `AAAAAAAA`.
Three individual register writes distinguish the [four runs](FINDINGS.md#16-can-we-acquire-scans-without-the-oem-program).
CI checks that each comparison changes exactly one store to a no-op.

| Tag | Variant | Write `0000FFFF` to `FF050058` | Write `00197FFF` to `FF08004C` | Write `80010000` to `FF080000` |
|---|---|---|---|---|
| `0` | [Idle](firmware/independent_idle.s) | Yes | Yes | No |
| `-` | [Basic](firmware/independent_basic.s) | No | No | Yes |
| `K` | [Mask](firmware/independent_mask.s) | Yes | No | Yes |
| `9` | [Start](firmware/independent.s) | Yes | Yes | Yes |

The mask value comes from the startup store at `1AC0`.
The control value is the last register setting applied by routine `16C0` from the list at `0480`.
The build needs neither the OEM program nor that list.

Each interval ends on an index change or after 65,536 polls.
After two warm-up intervals, the program records five [word maps](#word-map) using the 20 conflict reads from experiment 15.
Word 2 holds the remaining poll budget, including the successful poll, or zero for a timeout.
The runner checks the index before and after each read, consecutive steps or timeouts, and both buffer sums.
The program writes the pre-start control value again before publishing the byte count.
B0 reads `47534C35`, B4 counts heartbeat ticks and B8 holds the initial index.
The bridge holds the controller in reset before the reader reboots.

**Inferred.** With these settings, `FF050058` affects the extent of buffer writes and `FF08004C` affects which samples vary.
The individual bit meanings remain open.
The channel numbers refer to positions in the raw buffer, with no assumption that they retain the OEM electrode mapping.

## Scan register sequence

**Observed in V1.1.7.** Routine `14D4` reads 16 unsigned halfwords starting at `0400` in CPU order.
It writes each as a 32-bit value at `FF0800A0 + 4 × i` for indices 0–15.

**Implemented independently.** [The probe](firmware/sequence.inc) generates the settings with two loops and a pair of final writes.
The first seven settings count down from 25 to 19 in bits 4–0 while bits 9–5 hold 15.
The next seven count down from 26 to 20 in bits 9–5 while bits 4–0 hold 15.
The final pair uses the remaining endpoints, 26 and 19, in opposite fields.
The upper nibble of the halfword also varies. The electrical meaning of these fields is unknown.

The bridge loads four pages for these 480-byte probes.
Each inserts the same calculations between the writes to `FF050058` and `FF08004C` in [experiment 16](#independent-scan-acquisition).
The number after `seq` gives the number of consecutive registers written from `FF0800A0`.
CI checks that adjacent variants differ only at the store instructions, with no-ops in the shorter sequence.

**Measured.** [The comparison](FINDINGS.md#17-which-registers-extend-scan-coverage) links the first 14 writes to coverage of raw positions 0–139 and the write to `FF0800D8` to variation at position 140.
We tested groups of settings. Individual register-to-electrode assignments remain open.

## Continuous independent acquisition

The [380-byte program](firmware/independent_touch.s) shares initialization and the bounded index poll with `seq16`.
It checks each new index against the previous index plus one modulo four.
After two warm-up transitions, it publishes `47534C36` at B0 and counts subsequent changes at B4.
A timeout or unexpected index returns the scan engine to its pre-start state and clears B0.

USB command `!` replaces the independent counter with this three-page program.
The bridge waits 100 ms for startup. Commands `A` and `B` then read 320 bytes directly from `5F80` and `60C0` over I2C.
The SPARC program never reads the buffers, so it needs no cache eviction loop.
The bridge checks the B0 signature and requires B4 to advance during each read.
These `I` records omit the OEM report. The runner sends `Q` to hold the controller in reset before rebooting the reader.

[The gesture recording](FINDINGS.md#18-do-independent-scans-follow-a-finger) used a 50 ms startup wait.
B4 was already 1 on the first check. We increased the wait to allow more time for the third transition and verified it with the idle recording.
Both runs used identical SPARC code.

## Estimating one contact

[The estimator](lab/coordinates.py) works on one set of differences from the first five seconds of per-buffer, per-channel medians.
The strongest of channels 0–140 must rise at least 180 counts, the existing replay threshold.
Channel 140 wins ties with the screen and produces a separate bezel event. Positions 141–149 have no established mapping.

For a screen peak, take its 3 × 3 neighborhood in the [upright grid](FINDINGS.md#2-oem-acquisition), clipping at the screen edges.
Give each cell weight `max(0, delta − 64)` to suppress noise. The largest positive idle difference in experiment 18 was 34.
Average the cell centers with those weights, rounding each result to the nearest integer.
The pitch is 64 sensor units, so the top-left center is (32, 32) and the bottom-right center is (608, 864).
The pitch and the 64-count noise allowance are separate choices with different units.

**Inferred.** The earlier edge reports suggest a 640 × 896 sensor grid with OEM X increasing upward and Y increasing to the right.
We compare the estimate to `(Y, 896 − X)` only for a single contact with flag zero.
The eight-byte sample includes only the first point of a multi-contact report.
The [paired recording](FINDINGS.md#19-how-close-are-the-estimates-to-oem-reports) tests this convention. We have no display-pixel calibration.

## Controller coordinate reports

The [916-byte program](firmware/independent_coordinates.s) shares the scan setup and index checks from experiment 18.
After two warm-up changes, the [coordinate loop](firmware/coordinates.inc) accumulates 32 scans per buffer into word sums at `4E80` and `5100`.
It uses a fixed rounded mean, `(sum + 16) >> 5`, in place of the offline viewer’s five-second median.
Each pass uses the 20 conflict reads from experiment 15 before reading the selected buffer.
An index change during the read stops the probe and clears B0.

The controller applies the [single-touch estimator](#estimating-one-contact) to the 141 signed differences.
Even channels occupy the low half of each word. The CPU swaps the halfword offsets with XOR 2.
It packs both halves before a word store. With separate halfword stores, both halves read back alike over I2C and the sum check failed.
An early probe also stalled with consecutive divisions. Clearing `%y` and allowing three instructions before the second division worked on this Lite.

### Report format

| Host register | Meaning in this experiment |
|---|---|
| `80` | Scan number, zero while the controller replaces the report |
| `84` | Zero for clear, `FFFFFFFF` for bezel, otherwise across in the high 16 bits and down in the low 16 bits |
| `B0`, `B4` | Signature `47534C37` and latest published scan number |

The counter starts after warm-up and includes 64 baseline scans. The first report is number 65.
The bridge starts the probe with `>` and requests a sample with `R`.
It requires two matching reads of the eight-byte report with a nonzero scan number.

For verification, the controller keeps eight slots at `5400 + 320 × (scan & 7)`.
It invalidates a slot before reuse and writes its scan number last.
The bridge compares the slot header with the live report and rechecks the slot number after the slow read.
Each log line contains elapsed seconds, `>` and 74 hexadecimal words.
The first three words are scan number, report and sum of differences modulo 2³².
The remaining 71 words hold the differences as signed halfwords with one zero pad.
[The decoder](lab/reports.py) checks increasing scan numbers, padding, the sum and agreement with Python during capture and replay.

## Compact report timing

The [bridge](bridge/main/probe.c) starts the same coordinate program with `>`.
Each USB `<` request reads eight bytes at `80` twice over 100 kHz I2C.
A zero scan number or a mismatch causes another pair of reads, up to four pairs.
The bridge skips the verification slot. The runner checks the signature and advancing counter before and after capture.

A compact record contains `<`, hexadecimal scan and report words, then decimal completion time, poll duration and number of attempts.
Both times come from the ESP32-S3 clock in microseconds.
Timing starts before the first pair and ends when the bridge accepts a pair, before USB formatting.

[The analyzer](lab/compact.py) counts the first observation of each scan number, even if the coordinates stay fixed.
It divides the number of distinct intervals by the time between the first and last new scans.
A gap counts as missed scan numbers. A repeated scan must carry the same report.
The time fraction sums all poll durations over the span from the first poll start to the last completion.
It measures elapsed time inside the polling code, including waits. CPU utilization and physical touch latency remain unmeasured.

## Touch interrupt on GPIO9

**Inferred from V1.1.7.** The controller dispatch table at `0F5C` and `0F60` puts `4BCC` after the report writer at `4A4C`.
The call at `4C6C` reaches `22A4`, which writes `FF000020`, waits and writes it again.
On the Lite, our own stores of 1 then 0 to this address produced a high pulse on GPIO9.

The A4 Lite reader sets up both edges. Its ISR at `40378344` notifies the touch task.
At `42019FB6` the task waits indefinitely while idle and uses a one-tick timeout while active.
It reads eight bytes from register `80`. This describes the original reader code. All four runs here use our RAM bridge.

**Independent programs.** [Periodic](firmware/irq_periodic.s) and [touch](firmware/irq_touch.s) each occupy 968 bytes.
They differ only in the three instructions that decide whether to signal after [publishing the report](firmware/coordinates.inc).
Both start low and hold the line high for a 3,508-iteration loop.
The touch program tests the current and previous report together so that one clear scan follows a contact.

**Capture format.** The first line names the mode. Each `^` line records read start and end, pin level before reading,
attempt count, two hexadecimal report words and zero or more `time:level` edges.
Times are microseconds on the reader clock. The GPIO9 ISR queues both edges, including those during I²C reads.
Each request waits up to 100 ms for an edge, reads the report and drains queued edges into the record.
Queue overflow fails the run. An attempt count of zero means none of four read pairs agreed.

[Replay](lab/irq.py) measures high time between adjacent rising and falling events, even across records.
It associates reports only with stable reads whose batch contains a single rise at or before read start.
A delayed read can see a newer report. The ISR timestamps include interrupt latency.

## Interrupt-driven reads

The [bridge](bridge/main/probe.c) queues rising edges on GPIO9. Each USB `&` request waits for one edge.
While idle, a 500 ms timeout returns control to the host without reading the panel.
A screen or bezel report arms a 30 ms timeout from the end of the read, longer than the usual 18.5 ms scan interval.
If no edge arrives, the bridge checks the report again. Only a stable clear report returns it to idle.
USB delays can postpone a check beyond its deadline. Queued edges preserve timestamps, but the controller exposes only the latest compact report.

The [missing-release test](firmware/irq_missing.s) runs the normal scan loop and overrides the point just before publication.
It reports (320, 448) for the first four scans of each 32-scan group and zero for the rest.
Only the four contact scans trigger GPIO9. The bridge uses the same reader logic in every mode.

[Reader logs](lab/reader.py) start with the mode. Each `&` line starts with the request time on the ESP32-S3 in microseconds.
An idle line ends with the time the wait expired. A read line gives the rising edge time (zero for a timeout)
followed by the [compact record](#compact-report-timing). A queued edge can predate the USB request.
Startup and final checks of the controller signature and heartbeat fall outside the recording.

## Light sleep and GPIO9

The [bridge](bridge/main/probe.c) keeps GPIO4 (board power) and GPIO3 (touch reset) high while the ESP32-S3 sleeps.
It enables high-level wake on GPIO9 and a backup timer. It runs no edge ISR during this test.
The touch controller continues running its existing program.

To identify the first scheduled pulse, the bridge reads `B4` until the scan number modulo eight is two for [periodic](firmware/irq_periodic.s)
or modulo 32 is six for [synthetic contact](firmware/irq_missing.s).
The next pulse is six or 26 scans later respectively. For synthetic contact the report must also contain (320, 448).
Four scans carry that point, so the coordinates alone cannot identify the first scan.

USB Serial/JTAG loses its clock in light sleep. The `%` command acknowledges startup, disconnects the USB pads for the batch
and saves the results in RAM. The [runner](run.py) waits out the batch before reopening the registered device.
In two early control runs the serial port was already listed during sleep, but commands sent then got no reply.
ESP-IDF 6.1 omits cache suspend and resume functions from pure RAM builds on this target.
The [build](bridge/main/CMakeLists.txt) compiles the SDK sources that provide those functions.

Each `$` reply records wake cause, GPIO9 level on return, pre-sleep scan in hex, elapsed microseconds in
`esp_light_sleep_start` and a [compact report](#compact-report-timing).
Here the read interval starts on return from sleep and includes the pin and wake cause checks.
[Replay](lab/wake.py) distinguishes GPIO alone (`G`), timer alone (`T`), rejected sleep (`R`) and other or combined causes (`?`).

## Fixed baseline diagnostic

The [diagnostic](firmware/drift.s) uses the [coordinate loop](#controller-coordinate-reports) and touch pulse from experiment 22.
It adds [scan logging](firmware/drift.inc) before publication. Command `+` starts it with signature `47534C38`.
The first block covers scans 65–128. Four slots rotate at `1000`, `2000`, `3000` and `4000` hex.

| Byte offset | Contents of one 3,184-byte block |
|---:|---|
| 0 | Last scan number, cleared before reuse and written last |
| 4 | Sum of the last scan number and all words from offset 8, modulo 2³² |
| 8, 572 | Largest positive difference for each of 141 channels in A and B respectively, zero if none |
| 1136 | 64 consecutive records of eight words each |

Each record starts with the compact point. The next word pairs the strongest screen channel in the high half
with its positive peak in the low half. Both are zero if no screen channel rose above baseline.
The third word pairs the signed bezel difference with the scan index. The last five words mark every channel
at or above 180, starting with channel 0 in bit 0. Channel 140 is the bezel. A bezel tie wins the point.

For all fixed-baseline probes the bridge requires two consecutive matching B0/B4 pairs
in at most four reads. A changed signature or I²C failure aborts immediately.
[Experiment 44](FINDINGS.md#44-can-one-heartbeat-read-combine-two-scans) isolates byte rollover.
Command `'` replaces the counter with the alternating program (B0 `47534C42`). In this mode
`/` returns the first and confirmed B4 words in hexadecimal. The fast counter itself changes
too quickly for the matching-read rule.

The first `/` request starts a task on the ESP32. It waits for each completed block,
reads it over I²C, rechecks the scan number and verifies the checksum before queuing it.
The controller can fill three more blocks before overwriting a slot. The ESP32 queue
holds 16 complete blocks. Overflow invalidates the run.

Each `/` reply records the ESP32 time in microseconds before transfer, B4, the number
of other blocks waiting at send time (`q`), the copy time in microseconds (`t`) and
the block as hex bytes in little-endian word order. Older logs omit `q` and `t`.
The header contains the mode and initial B4. The last line records `end` and the final B4.

[Replay](lab/drift.py) checks consecutive blocks, checksums, advancing clocks, scan index steps modulo four and agreement
between peaks, masks and reports. A crossing starts when a channel reaches 180 after being below it in the same buffer.
The first sample in a selected interval counts if already above threshold. The index alone cannot reveal a whole missed
cycle of four changes. The reader timestamps apply to block observations. Individual scans carry no timestamp.

### Independent bezel report

Command `J` starts the [1,300-byte diagnostic](firmware/bezel.s) with signature `47534C3E`.
It uses the same blocks and fixed baseline as `+`. The log header begins with `bezel`.

Command `05` starts [bezel8.s](firmware/bezel8.s) with signature `47534C4B` and
log mode `short-bezel`. The fixed mean uses eight samples per bank. Slot zero
covers scans 17–80, then slot one covers 81–144. For either baseline, block
N (starting at 1) ends at the baseline scan count plus 64 × N. The shorter
diagnostic shares the averaging code with [combined8.s](firmware/combined8.s)
and records a single screen point with independent Home. It does not exercise
finger IDs or lift correction.

Both bezel formats assign bit 31 of the point at register `84` to channel 140 reaching 180.
Channels 0–139 alone select the screen peak. The other 31 bits hold the usual screen coordinate,
or zero when the screen peak is below 180. The scan number at `80` and IRQ decision stay the same.

| Point word | Meaning |
|---|---|
| `00000000` | Clear |
| `80000000` | Bezel alone |
| `014001C0` | Screen at (320, 448) |
| `814001C0` | Same screen point with bezel active |

Replay checks each region against its peak and mask, then checks that the screen point lies within
one grid pitch of the peak on each axis. The block omits individual weights, so replay cannot verify
the exact centroid. Neither the flag nor the coordinate establishes how many fingers touched the reader.

## Timing controller startup

Each `*` request runs one trial in the [RAM bridge](bridge/main/probe.c) with the same 100 kHz bus and reset sequence.
The four probes include [the touch IRQ program](firmware/irq_touch.s). Each adds two timing markers and fits in eight pages.
Only the two scan limits, rounding constant and divisor shift differ between the four images.
With N samples per buffer, [the estimator](firmware/coordinates.inc) uses `(sum + N/2) >> log2(N)`.
The normal build still uses N = 32.

The reply starts with `*` and N, then seven elapsed times in microseconds from asserting GPIO3 low.

| Timestamp | Event on the ESP32-S3 |
|---|---|
| Reset | Finished the reset pulse and settling delay |
| Setup | Finished the register and halt sequence |
| Upload | Wrote the last of eight pages |
| Warm-up | First saw B0 = `47534C35` after two scan index changes |
| Baseline | First saw B0 = `47534C39` after 2N samples |
| Ready | Two matching reads of the first nonzero scan number and its point |
| Follow-up | Two matching reads of a different scan number and its point |

The last four fields give the two scan numbers in decimal, each followed by its point in hex.
After each pair the bridge checks B0 = `47534C37` and B4 against the scan number.
The controller clears the stale report header at the warm-up marker.
Polling includes the time to observe each change over I²C. The markers bound the phases to that precision.

[Replay](lab/boot.py) requires all 120 trials in order and increasing timestamps within each trial.
A clean trial needs scans 2N + 1 and 2N + 2, both clear. Only clean trials contribute to the timing statistics.
The total ends at Ready. The follow-up tests continuity. The 95th percentile uses nearest rank, the 29th of 30 sorted values.
Timing excludes USB loading, the counter test and host delays between trials.

## Held start reference

Command `(` resets the controller and loads the unchanged [touch program](firmware/irq_touch.s).
At scan 65 the bridge reads B8 and 20 word sums from each baseline array at `4E80` and `5100`, starting at channel 60.
These are the middle two sensor rows, channels 60–79. The reply contains the initial index in decimal and the 40 sums
in hex, A first. The [runner](run.py) first records an untouched startup and keeps those rounded means on the host.

Command `)` reads one consecutive verification slot starting with scan 65. It returns the slot scan number and B4 in decimal,
then the point and ten packed words in hex. Each word holds two signed differences, even channel in the low half.
The bridge checks the slot number and requires B4 to stay within six scans after the requested scan.
[Replay](lab/held.py) checks the scan sequence and heartbeat. Odd values of B8 plus the scan number select A.
The two warm-up changes leave the parity unchanged.

For each channel, add its rounded startup mean to the signed difference and subtract its rounded untouched mean.
This reconstructs the difference from the reference even when the current program reports zero.
The host treats a peak of at least 180 in these rows as evidence of a center contact. The controller continues to use
its own baseline and all 141 channels. The reference never feeds back into the controller.

The log starts with `idle` or `touch` and ends with `end`. After 32 clear reference reports, idle mode checks
96 scans after each of ten resets. Touch mode waits for 16 consecutive center detections before each reset.
Both new baselines must show an increase of at least 180 somewhere in the recorded rows and all 24 initial scans
must still show contact against the reference. After the lift cue, 24 clear reference scans arm the tap cue.
The first new detection starts the tap. Another 24 clear scans end the observation.
A pass requires silence from scan 65 until the tap, then one continuous screen contact confined to reference contact scans.

## One correction after lift

The [1,288-byte probe](firmware/recovery.s) retains the startup means and the original signed differences
in all eight verification slots. The [controller](firmware/recovery.inc) looks for a drop in the same
channels across eight consecutive scans, four from each buffer. It needs no stored clean baseline.

- Every difference for a qualifying channel must be between −1,536 and −180 counts inclusive, with a range of at most 64.
- Two to twelve qualifying channels trigger one correction. One isolated channel leaves the search open.
  More than twelve close it without changes. A reported contact or reaching scan 577 also ends the search.
- For each qualifying channel, add the magnitude of its least negative difference minus 64 to future differences.
  For example, if the least negative sample is −600, add 536. The margin limits how much noise can raise a corrected peak.
  Corrections apply to peak selection and centroid weights from the following scan and stay fixed until reset.

These are experimental limits. The search covers the first 512 post-baseline scans, about 9.5 seconds on this Lite.
It cannot distinguish a sustained local disturbance from a lift on signal shape alone.

Command `{` runs this variant with signature `47534C3A` using the [held start protocol](#held-start-reference).
The log starts with `recover-idle` or `recover-touch`. Each `)` line adds one hex word after the point, in place
of the slot sum inside the controller. Its low half gives the corrected positive peak. The high half gives the scan
that committed the correction, zero while watching or `FFFF` if the search closed without a change.
RAM at `3000` holds 141 correction words followed by that state.

[Replay](lab/recovery.py) checks the state transitions, the peak against the recorded channels and agreement with
the report threshold. Other channels can raise the peak or contribute to the decision. In `--model` mode only
the 20 recorded channels participate. That mode estimates detection and cannot reconstruct the full centroid.

## Six-scan lift recovery

Command `|` loads the [1,304-byte variant](firmware/recovery6.s) with signature `47534C3B`.
It uses the same 11 pages and 32 baseline samples per buffer. The first eligible scan is 70.
For scan `n`, the [loop](firmware/recovery.inc) reads slots `(n − 5) & 7` through `n & 7` in order,
wrapping at eight. The two older slots could contain a finger still on the panel.
All other channel and correction limits stay the same.

Scan 1,088 is the last chance to commit. A pending search closes at 1,089, about 19 seconds after baseline.
The `six-idle` reference follows that transition before 30 shorter starts. The `six-touch` and `six-window`
runs use the same frame layout as `recover-touch` and `recover-window`. The startup tag distinguishes the programs.

## Channels that settle one scan later

Command `#` loads the [1,440-byte program](firmware/recovery_join.s) with signature `47534C3C`.
It retains the six-scan rule through the first correction. On the next scan only, the
[controller](firmware/recovery.inc) can add channels passing the same six-scan test.
It skips that pass on contact or past scan 1,088. Existing amounts stay fixed.
If the combined group would exceed twelve channels, the controller discards all additions.
As with the first correction, any additions take effect on the following scan.

RAM at `3400` holds the initial and final counts followed by up to twelve words.
The high half of each word is a channel index and the low half is its positive correction.
The initial group comes first. Each group is in channel order. A final count of 13 signals
overflow and only the initial entries are valid.

After the follow-up scan the list stays fixed until reset. The bridge reads it once and appends
`+ initial final words…` to that scan's `)` line. Counts are decimal and words are hexadecimal.
[Replay](lab/held.py) checks both groups against the raw differences in channels 60–79.
For the remaining channels we know the applied amounts but lack the samples to recompute them.

## Five-scan lift recovery

Command `.` selects the [five-scan program](firmware/recovery5.s) with signature `47534C3D`.
The first possible correction moves from scan 70 to 69. The [loop](firmware/recovery.inc) checks
the newest five slots, three samples from one buffer and two from the other. The single follow-up
uses the same length with the buffer counts reversed. Both checks retain the 64-count stability
limit and scan 1,088 deadline. The frame format is the same as for command `#`.

[CI](tools/ci.py) checks that only the first eligible scan, loop count and signature change in the assembled
program. Both versions occupy 1,440 bytes before padding to 12 pages.

## Independent bezel with five-scan recovery

Command `P` selects the [1,496-byte program](firmware/bezel5.s) with signature `47534C3F`.
It uses the [independent bezel flag](#independent-bezel-report) with the five-scan stability,
deadline and follow-up rules. A single stable drop can start recovery only on channel 140.
A lone screen channel still needs a second qualifying channel. The first contact in either
region closes the search. There is still only one correction group and one follow-up per start.

The startup reply adds the sum for channel 140 after channels 60–79 in each bank. Each `)`
reply appends its signed difference in the low half of an extra word, with zero padding above.
The low half of the status word now holds the corrected screen peak. [Replay](lab/held.py) checks
the flag against the corrected bezel difference, then uses the larger of the two peaks to check
the recovery state. A one-entry initial trace must name channel 140. The host uses the untouched
reference to time the gestures independently of the controller's decision.

Command `06` (hex) loads [combined8.s](firmware/combined8.s) with signature `47534C4A`.
It returns the same fields as `P`, tagged `8` in the log. The printable byte `8` on the
wire already selects a sweep. Each bank has eight samples, rounded as `(sum + 4) >> 3`.
The bridge begins polling after 200 ms and requires scan 17. The last eligible correction
is at scan 1,040. The verification slot at offset 4 holds the original point and Home flag
before two-finger tracking. Use the [multi-touch report](#multi-touch-report) to check IDs.

Command `08` (hex) uses the same timing and layout with
[combined_second.s](firmware/combined_second.s), signature `47534C50`.
The log tag is `S`. Each baseline word is the second-lowest reading
multiplied by eight. Replay rejects any word with nonzero low three
bits, then divides by eight. Adding the difference between the held
and untouched estimates to each raw delta recovers the signal relative
to the untouched startup, separately for each bank.

## Multi-touch report

The live [combined program](firmware/combined.s) uses signature `47534C47`.
Read 24 bytes from `80` in a single burst. Experiment 49's replay uses
the same report with a different signature (`47534C46`).
All words are little-endian. This lab protocol keeps the GSL contact layout
and adds an explicit cancellation flag and two consistency checks.

| Register | Contents |
|---|---|
| `80` | Record count (0–3), flags, then the low 16 bits of the scan number |
| `84`, `88`, `8C` | Up to three contiguous records, then zero padding |
| `90` | Full 32-bit scan number, including zero at wraparound |
| `94` | Copy of the header at `80` |

Flag byte bit 7 means ready. Bit 0 cancels screen tracking on an unresolved
assignment. Other bits are zero. A cancellation has no screen records and
must never finish a tap. Home is independent and counts as one record.

Screen records are sorted by ID. Each contains a 16-bit Y word followed by
a 16-bit X word. Raw Y is the upright across coordinate. Raw X is 896 minus
the down coordinate, with ID 1 or 2 in its high nibble. This reverses the
orientation transform from experiment 19 and leaves panel calibration to
the reader. Home is always last, encoded as `03A01020` with the key bit set.
The final two words are metadata outside the record count.

The [publisher](firmware/multi.inc) invalidates the trailer first, clears the
header, replaces all records and the scan, then writes the trailer and finally
the header. The [bridge](bridge/main/probe.c) requires matching headers, ready
set and matching low scan bits. It tries at most four bursts per request.
Discard an unsuccessful read without inferring a lift. This consistency check
assumes the scan number advances with each publication.

USB command `1E` selects the replay. Each `R` returns `M`, elapsed microseconds
and all attempted bursts in wire order as 48 hex digits each. The last burst
passed the checks. This protocol needs a reader that understands its flags and
trailer. A reader expecting the eight-byte report from v0.1.0 must
[update its loader and decoder](docs/development.md#upgrade-from-v010) together.

## Combined scan timing

USB commands `1C` and `1F` select [live acquisition](firmware/combined.s)
(`47534C47`) and [replay](firmware/combined_replay.s) (`47534C48`).
Both run the 64-scan baseline, independent bezel detection, five-scan lift
recovery, peak search, centroid calculation, ID assignment and
[24-byte publication](#multi-touch-report). The controller pulses GPIO9
during contact, cancellation and the first clear scan. Positions by ID and
the previous active reading occupy three words at `3238–3243` after the
recovery state. Calls can overwrite the register previously used to remember
a contact.

The replay loads 18 grids of 284 bytes into 40 pages at `0C00–1FFF`.
The first two grids simulate a held start on channels 63 and 140 with
channel 62 settling one scan later. Scans 71–198 cycle through 16 grids
eight times. Three channels have 320 subtracted so the recovery code must
restore them before both peak detection and centroid weighting.

The ESP32 buffers the capture before sending it over USB. It timestamps the
first accepted report for each scan and both GPIO9 edges. After the next
report arrives it reads the completed diagnostic slot. Scan 199 completes
the timing for scan 198. A skipped scan, an unexpected slot number or an
edge queue overflow fails the run.

After the mode line, each `C` record holds three decimal times in microseconds
(read completion, rise, fall), then six report words, three slot words
(scan, strongest point with bezel flag, recovery state and peak), and four
words at slot offset 296 (peak count and keys, remaining counter, both
centroids in strength order). Absent edges use zero. [Replay](lab/combined.py)
subtracts the counter from 65,536 to count wait polls after processing.

## Continuous gesture recording

Experiment 51 runs the same `47534C47` program. After USB command `1C` returns
`BASELINE`, send `1A` for 810 scans or `1B` for 4,860 scans. The bridge alternates
between two rows of the [combined capture](#combined-scan-timing). It streams
each completed row immediately and sends `END` after checking the program
signature. USB delays that cause a scan gap fail the capture.

The [verifier](lab/gestures.py) checks scan continuity from 65, both copies of the
report header, the diagnostic slot and the observed GPIO9 edges. It assigns IDs
again in Python from the two strength-ordered centroids and compares the result
with the wire records. The logs contain no raw grid, so this checks tracking
and delivery given the measured centroids. It cannot verify absolute accuracy.

## Interrupt-driven multi-touch reads

Experiment 52 starts from command `C`. USB commands `16` (idle) and `17`
(touch) load the live program `47534C47`. Commands `18` and `19` run the
same [fixed inputs](lab/delivery.py) with normal pulses (`47534C48`) or no
release pulses (`47534C49`). CI checks that only the signature and the
instruction selecting the pulse condition differ between the replay images.

The ESP32 waits on rising GPIO9 edges. It reads 24 bytes starting at `80`
on each edge, retrying inconsistent headers up to three times. Any contact
count or cancellation bit arms a 30 ms queue timeout after logging the
read. A timeout also reads the report. A clear report disarms the timer.
While idle, the bridge checks the run deadline every 500 ms without
touching the bus.

After the mode line, `B` and `E` bracket the run with ESP32 time in µs,
hex B0 signature and decimal B4 scan number. Each `D` line gives three
ESP32 times in µs (GPIO9 handler entry or zero for timeout, read start,
read completion), then each attempted burst in wire order. The replay
checks the first complete report, including its scan and both headers.
Gaps are allowed between gestures. Live logs cannot reveal a gesture
whose every edge was lost.

Experiment 77 uses the same images with a second set of fixed inputs.
Commands `09`, `20` and `7F` select normal pulses, suppressed release
pulses and skipped first reads respectively. In the last mode the bridge
records `K` and the GPIO9 timestamp in µs for the first edge of each
press. It leaves the bus and the active flag alone. The next edge can
therefore deliver a clear while idle. Replay permits that only at the
one-scan tap's scheduled release.

## Multi-touch reset trials

Experiment 53 loads the unchanged `47534C47` program after each GPIO3
reset. Commands `11` through `14` record 1,512 (center), 1,025 (full), 96
(short) and 864 (Home) consecutive
[gesture rows](#continuous-gesture-recording) respectively. The bridge
ignores GPIO9 transitions during reset and arms both edges 800 ms after
starting the program, while the controller is still building its baseline.

The log starts with the mode and requested idle seconds. Each trial starts
with `T` and three ESP32 timestamps in µs (reset assertion, upload start,
upload end). The first `C` row times the completed read of scan 65. Its
status word and those of subsequent scans give the lift state in the high
half and the strongest screen reading in the low half. Held trials also
return the [correction groups](lab/held.py) from `0x3400` on a `+` line.
Each trial ends with `END`.

The `--short-start` variant uses command `01` for both 1,512-scan held
trials, `02` for the full window and `03` for 96 reports. It loads
[combined8.s](firmware/combined8.s) with B0 `47534C4A`.
GPIO9 is armed 150 ms after starting the program, during the shorter
baseline. A `short-` prefix on the log mode selects the first scan (17)
and the matching heartbeat signature. The five-scan lift detector can
first commit at scan 21. The last eligible scan is 1,040 and a pending
search closes at 1,041. All other report and IRQ checks are unchanged.

The `--second-start` variant loads [combined_second.s](firmware/combined_second.s)
with B0 `47534C50`. It uses the [second-lowest estimator](firmware/second.inc)
from the overlap probe on live input. Commands `0E`, `0F` and `10` record
the same 1,512, 1,025 and 96 scans as `01`, `02` and `03`. A `second-`
mode prefix and `END 47534c50` distinguish these trials from the mean,
which also starts reporting at scan 17. The bridge checks B0 before
capturing reports. `--first-taps second-touch` uses `0F` twice.

After the full window, command `15` waits two seconds for any GPIO9 edge.
The bridge fails on activity or queue overflow. Otherwise it confirms B0
and B4 with consecutive matching reads and replies `H` with ESP32 time,
hex signature and decimal scan number. The queue stays armed between
requests. [Replay](lab/starts.py) requires 1.99–2.5 seconds between samples
and 50–59 scans/s around the observed 54 Hz. It requires the requested
duration and a final `DONE`. The heartbeat can detect a reset or a sustained
stall. It cannot exclude a short pause between samples.

## Calibration overlap

Command `07` (hex) takes a one-byte selector. For `a` through `z`, each adjacent
pair selects 32 then eight samples per bank (B0 `47534C4C` and `47534C4D`).
The first pair is quiet. The next six pairs select a 400-count pulse
starting −4 through +1 scans relative to the first report. The last six
select 220 counts at those same offsets. Both pulses last four scans.
The repeat begins 16 scans after the first report.

Uppercase `A` through `M` select the same 13 inputs in order with the
[paired eight-sample estimate](firmware/boundary_pair.s), B0 `47534C4E`.
During calibration, scans 1–8 save 141 words each at `0x3800` with a
640-byte stride. Scans 9–16 read the corresponding words. When the gap
exceeds 64 counts, deduct its absolute value from the running sum.
This gives twice the lower reading and keeps the same rounded division
by eight. The scratch area ends before the bank sums at `0x4E80`.

Selector `N` runs the quiet [second-lowest estimate](firmware/boundary_second.s),
B0 `47534C4F`. The minimum for each bank lives at `0x4680` or `0x4900`.
The sum slot holds the second-lowest. Both are scaled by eight so the
usual rounded division returns the selected reading. Ties count twice.

Selectors `0x21` through `0x40` form 16 adjacent pairs (indices 13–28),
paired estimate first and second-lowest next. The first eight pairs add
400 counts for the final 4, 8, 9, 10, 12, 13, 14 or 16 calibration scans
and the first four reports. The next eight use 220 counts instead.
The repeat always adds 220 counts on reports 17–20.

The bridge writes 40 little-endian words at `0x0C00` while the controller
is halted. [The diagnostic](firmware/boundary.s) adds one word to channel
67 immediately after the raw load, before accumulation or subtraction,
from the last 16 calibration scans through the first 24 reports.
It inverts each consumed word in place. The bridge checks all 40 on
readback before sending `B <signature> <pair index>` and `END` after the
usual `T` and 24 `C` lines. Pair indices start at zero.

## Selecting the four recorded rows

[Experiment 68](docs/experiments/startup.md#68-follow-the-starting-touch)
uses the same second-lowest controller image. Bridge command `04` starts
an untouched reference with channels 50–89 plus 140. The median y of
16 consecutive points selects a first channel from 0 to 100 in steps
of ten. Higher screen coordinates correspond to lower channel numbers.

Command `0B` followed by ASCII `A` through `K` selects that range and
reads the two saved startup banks before resetting. The reply prefixes
the usual `n` startup record with `r <first channel>`. The host verifies
the bank index and both banks of all overlapping channels, including
Home. The bridge stops serving the old scan slots at this transition.

Command `0C` restarts under the finger. The reply begins with
`f <first channel>` followed by the new `n` startup record. Each
`)` frame contains the same 40 channels in increasing channel order
and Home, using that reset's own bank index. Only frame reads use
200 kHz. Earlier two-row and fixed four-row logs keep their formats.

## Sources

- Silead GSL1680/1688 datasheets, [English A1.6](https://www.cl.cam.ac.uk/teaching/1617/ECAD+Arch/files/pcb/lcd/GSL1680.pdf) and Chinese V3.2, for the bus, reset and IRQ behavior.
- [Linux Silead driver](https://github.com/torvalds/linux/blob/master/drivers/input/touchscreen/silead.c) for register names, startup and contact decoding.
- [FreeInk SDK](https://github.com/Free-Ink/freeink-sdk) at `564922d`, particularly `InputManager.cpp` and `EegoA4GslFirmware.h`, for A4 pin assignments, reset timing and table provenance.
- [gsl-firmware](https://github.com/onitake/gsl-firmware) for model-specific firmware formats and extraction background.
- Local A4 and A4 Lite V1.1.7 backups for the image layout and instruction analysis.
  The [build instructions](docs/experiments/startup.md#2-record-and-replay-a-touch-session) explain how to use a local copy.
