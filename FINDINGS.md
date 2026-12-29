# A4 Lite and A4 measurements · 2026-12-17 to 2026-12-20

[Experiment index](docs/experiments/README.md) · [Reading the data](#reading-the-data) · [Controller reference](REVERSE_ENGINEERING.md)

## 1. Independent execution

The controller executed [our SPARC program](firmware/counter.s) from page zero.
It wrote `0x47534C31` at host register B0 and incremented B4.
A build with no OEM data gave B4 values `0001CE74 → 0005F728 → 000A10FF`.
Page zero read back the first instruction `01000000`.
The port transfers each 32-bit instruction low byte first.
FC read `B4820000`, which does not establish the exact chip model.

## 2. OEM acquisition

Both V1.1.7 backups contain the same 4,587-entry table.
[The extractor](tools/images.py) pins its SHA-256 and writes 139 page records.
The running program returned `5A5A5A5A` at B0 and an advancing B4.
The OEM code still configures and drives the sensor in this experiment.

Across 3,532 reads at `0x5F80` and `0x60C0`, each buffer held 160 little-endian halfwords.
The last ten always read `AAAA`.

| Evidence | Observation |
|---|---|
| [Sweeps](examples/sweeps.log.gz), 1,923 reads | Center and four corners, two horizontal passes and one vertical pass. Channels 0–139 map to 14 rows of ten. Row 13 is at the top. Left to right the offsets are 0, 5, 1, 6, 2, 7, 3, 8, 4, 9. |
| [Bezel](examples/bezel.log.gz), 1,609 reads | At 37 s and around 59–62 s, the bottom-center hold and three taps peaked at channel 140 with X 928, Y 32 and flag 1. The two lower corners reported ordinary contacts. |
| Other edges | Top and left produced coordinates. The right edge changed the raw signal but rarely yielded a report. Finger placement and capacitive coupling limit conclusions about electrode boundaries. |

The bottom center produces a distinct report on this Lite despite having no marked key.
Channels 141–149 remain unidentified.
The sweeps establish the spatial order, not a pixel calibration.

## Reading the data

Each line contains elapsed seconds, a source tag (`F` for OEM or `I` for independent), buffer address, B4 before and after, GPIO9 at read start and 320 bytes as hexadecimal.
For OEM scans, an optional eight-byte report follows when two reads just before the buffer agreed.
A missing field means unknown contact state.
A zero count means no reported contact.

At 100 kHz, separate the register write and read with a STOP and 100 µs, prime the window and read 32 bytes at a time.
This worked reliably here after 400 kHz reads failed.
The median B4 advance during a buffer read was 15, so a read can mix scans.
The viewer subtracts per-buffer channel medians from the first five seconds and groups increases of at least 180 counts within 350 ms.
These thresholds serve replay navigation only.

## 3. Can the scan engine keep running after software restart?

We tested a handoff after OEM startup while leaving GPIO3 high.
A single E0 stop and release did not give us the monitor signature, even when we cleared BC.
The normal software sequence with clock setup and two starts let [our monitor](firmware/monitor.s) run.
It reads the four address slots once at startup.
It then counts changes in the scan index and repeatedly reads the first words at the original buffer addresses, regardless of the slot values.
The bridge collected 24 observations over approximately 2.5 seconds per run.
All register addresses and word values below are hexadecimal.

| Reading | [Run 1](examples/handoff-1.txt) | [Run 2](examples/handoff-2.txt) |
|---|---|---|
| Heartbeat B4 | Increased in all 24 reads | Increased in all 24 reads |
| Startup slots at `FF050080–FF05008C` | All `4000` | All `4000` |
| Halfword at `FF050048` and its change count | Both zero | Both zero |
| First words at `5F80` and `60C0` | `10131059` and `101D1066` | `1023106B` and `10281071` |

The two sample words differed between runs but stayed fixed within each run.
We saw no evidence of continued scanning at those addresses.
These readings cannot establish whether the hardware wrote elsewhere or which settings survived the restart.

## 4. Which buffer changes during live acquisition?

We ran [our sampling routine](firmware/live.s) at two positions in the OEM processing loop in separate runs.
All 32 samples showed the same four slots in order, `5F80`, `60C0`, `5F80`, `60C0`.
The OEM self-check returned `5A5A5A5A` and the frame counter kept advancing after both captures.

| Position | Frame counts (decimal) | Scan index | First word of each buffer |
|---|---|---|---|
| [First](examples/live-first.txt) | 41–56, every frame | `2 → 3 → 0 → 1` four times | Exactly one changed at each step |
| [Last](examples/live-last.txt) | 44–104, every fourth frame | Always `1` | Both varied over the run |

In all 15 consecutive transitions, the changed word was at the address selected by `slots[(index + 3) & 3]` using the new index.
That matches [the selection in routine `1304`](REVERSE_ENGINEERING.md#from-scan-to-report).
Sampling every fourth frame can hide the entire index cycle.
These observations cover two words during startup and do not establish when a full buffer is safe to read.

The OEM program still configures and drives the sensor.

## 5. Which scan settings change after restart?

Two runs produced [identical logs](examples/registers.txt).
Each used the same [sampler](firmware/registers.s) for 16 readings in each phase.
The baseline follows the counter test and the bridge reset sequence, so it describes this setup only.
The bridge kept GPIO3 high between the live and post-restart phases.

| Register (hex) | Before OEM upload (`I`) | OEM frames 41–56 (`G`) | After software restart (`P`) |
|---|---|---|---|
| `FF050048` (halfword) | `0` | `2 → 3 → 0 → 1` four times | `0` |
| `FF050004` | `00090006` | `00090005` | `00090006` |
| `FF050040` | `00000060` | `0000004B` | `00000060` |
| `FF080008` | `00012345` | `00012345` | `00012345` |
| `FF080054` | `00001114` | `00000114` | `00001114` |
| `FF08007C` | `FFC00000` | `00000000` | `FFC00000` |
| `FF080080` | `00000006` | `00000006` | `00000006` |

All seven readings matched the baseline after restart.
Four configuration words differed during scanning.
Two live fields fit [a layout of 15 rows of five words](REVERSE_ENGINEERING.md#scan-registers), enough for the 150 halfwords before the padding.
The two unchanged readings cannot tell us whether those registers retained their settings or reset to the same values.

## 6. Can we set the scan registers without the OEM program?

Yes. Two runs of the backup-free build produced [identical logs](examples/setup.txt).
Each line contains `U`, heartbeat, scan index, both dimension words and the four address slots in order.
All values below are hexadecimal.

| Register | Before | All 14 readbacks | Restored |
|---|---|---|---|
| `FF050004` | `00090006` | `00090005` | `00090006` |
| `FF050040` | `00000060` | `0000004B` | `00000060` |
| `FF050080–FF05008C` | All `4000` | `5F80, 60C0, 5F80, 60C0` | All `4000` |

All six words matched the live measurements in experiments 4 and 5.
[Our program](firmware/setup.s) restored the original words before the bridge read the log.
The index at `FF050048` was zero in every sample.
We have verified independent register writes and readback.
This test stopped before triggering a scan.

## 7. Which write advances the scan index?

**The scan index advanced after the write to `FF080000` even with interrupts masked.**
We separated the last two writes in [OEM startup](REVERSE_ENGINEERING.md#startup-write-order) and tested both orders twice.
Each order produced two identical logs.

| First write | Index changes during pause | Frame counter advance | Words different from `AAAAAAAA` at end of pause (A, B) |
|---|---:|---:|---:|
| [Interrupt mask](examples/startup-mask-first.txt) at `FF030004` | 0 | 0 | 0, 0 |
| [Scan control](examples/startup-control-first.txt) at `FF080000` | 6 | 0 | 0, 8 |

Before either write, the index and frame count stayed at zero and both buffers held the fill value.
After both writes, the frame counter advanced and each buffer reached 75 words different from the fill.
The counts above are decimal.
They describe what the CPU read, which may differ from what the scan engine had written to RAM.

The OEM program had already configured the panel.
This result does not establish that the control write alone starts a freshly reset chip or which of the two cleared bits matters.

## 8. What does the ASI 2 write change?

**One write made 75 words in each scan buffer visible to the CPU while interrupts were still masked.**
We used the control-first sequence from experiment 7 and counted words different from `AAAAAAAA` immediately before and after [one instruction](REVERSE_ENGINEERING.md#buffer-visibility).
We ran the pair again in reverse order and got identical logs for each variant.

| Instruction | Before (A, B) | Immediately after (A, B) | After interrupts resumed (A, B) |
|---|---:|---:|---:|
| [No-op](examples/visibility-nop.txt) | 0, 8 | 0, 8 | 75, 75 |
| [ASI 2 write](examples/visibility-asi2.txt) | 0, 8 | 75, 75 | 75, 75 |

Counts are decimal.
Across the immediate reread, the index and observed change count both stayed at 3 and the OEM frame counter stayed at zero.
The two logs agreed on every index and frame counter reading.
The OEM code still initialized the panel.

These counts cannot show whether the CPU sees fresh samples on later scans.

## 9. Is one ASI 2 write enough?

**A single write left both first words unchanged as the index advanced.**
With a write before each read, the selected buffer’s first word and sum changed on all 15 transitions.
The OEM program configured the panel, but its frame counter stayed at zero throughout each capture.

Each run recorded 16 consecutive indices, starting at 3.
A was selected on seven transitions and B on eight.
The table counts changes relative to the preceding record.

| ASI 2 write | A first word | A sum | B first word | B sum |
|---|---:|---:|---:|---:|
| [Once](examples/freshness-once.txt) | 0/7 | 0/7 | 0/8 | 8/8 |
| [Before each read](examples/freshness-each.txt) | 7/7 | 7/7 | 8/8 | 8/8 |

The other buffer’s first word and sum never changed at those steps.
Three paired runs gave the same counts, including a pair in reverse order.
The examples come from the final repeat.

B’s changing sum alongside its fixed first word shows why a change somewhere in a buffer is insufficient evidence of a fresh scan.
A sum can also stay the same when individual words change.
[The probe](REVERSE_ENGINEERING.md#scan-freshness) cannot establish that every word was current.

## 10. Which words change?

**After a single ASI 2 write, only words 16–23 of B changed.**
That explains why B’s sum kept changing while its first word stayed fixed in experiment 9.
With a write before each read, 72–74 of the 75 words changed in the selected buffer.
The other buffer never changed.

Each run recorded indices 3, 0, 1, 2, 3 with the OEM frame counter at zero.
The table counts changed words in the selected buffer relative to the preceding record.

| ASI 2 write | 3 → 0 (B) | 0 → 1 (A) | 1 → 2 (B) | 2 → 3 (A) |
|---|---:|---:|---:|---:|
| [Once](examples/word-map-once.txt) | 8 | 0 | 8 | 0 |
| [Before each read](examples/word-map-each.txt) | 74 | 73 | 73 | 72 |

The examples come from the second pair, run in reverse order.
The first pair gave the same eight positions with one write and counts of 73, 72, 73 and 72 with repeated writes.
Across both pairs, every selected update with repeated writes changed words 0–70, covering all 140 screen channels and the bottom sensor.
Each word holds two channels, so a changed word only tells us that at least one changed.
Equal values can also recur in fresh scans.

## 11. Does reading the counter change the result?

**Yes. The eight-word block followed the address the probe read before sampling the buffers.**
Skipping that read eliminated the recurring changes.
Reading 32 bytes farther along moved the block by 32 bytes.

All three runs issued one ASI 2 write and recorded indices 3, 0, 1, 2, 3.
The table lists the zero-based word positions that changed in B on its two turns.

| Read before each pass | 3 → 0 | 1 → 2 |
|---|---|---|
| [Frame counter at `0500`](examples/counter-frame.txt) | 16–23 | 16–23 |
| [No read](examples/counter-skip.txt) | 0 only | None |
| [Word at `0520`](examples/counter-shift.txt) | 24–31 | 24–31 |

A stayed fixed, and B stayed fixed whenever the index selected A.
Repeating the three runs in reverse order gave the same positions, including the single change at B word 0.
The recordings come from that repeat.

[The address pattern](REVERSE_ENGINEERING.md#counter-read-test) supports a cache conflict.
It explains why a small part of B looked fresh in experiment 10 even with just one ASI 2 write.
The isolated change at word 0 remains unexplained.

## 12. Where does the changing block move?

**The block moved at `0500` and `0520`, exactly 32 bytes apart.**
All eight aligned reads between those boundaries gave the same result.
A read one word before or after that group moved the changes to the neighboring block in B.

| Address read before each pass | Changed B words | Byte range in B | B selections observed |
|---|---|---|---:|
| `04FC` | 8–15 | `60E0–60FF` | 4 |
| `0500` through `051C`, step 4 | 16–23 | `6100–611F` | 32 |
| `0520` | 24–31 | `6120–613F` | 4 |

The [forward recording](examples/line-sweep.txt) contains five scans per address.
Reversing the order reproduced every changed position.
A stayed fixed across all 80 transitions, and B changed only when selected.

This supports a [32-byte cache line](REVERSE_ENGINEERING.md#line-boundaries) on this Lite.
The sweep does not determine how many lines the controller holds.

## 13. How often do the same words change?

**The pattern repeated every `0x400` bytes (1 KiB) in both buffers.**
We tested 16 addresses in 256-byte steps with one ASI 2 write per address.
The table lists zero-based word positions that changed on both turns of the selected buffer.

| Read addresses | Changed A words | Changed B words |
|---|---|---|
| `0000`, `0400`, `0800`, `0C00` | 32–39 | None |
| `0100`, `0500`, `0900`, `0D00` | None | 16–23 |
| `0200`, `0600`, `0A00`, `0E00` | None | None |
| `0300`, `0700`, `0B00`, `0F00` | None | None |

The [forward recording](examples/period-sweep.txt) contains five scans per address.
The reverse sweep reproduced every changed position.
Across all 128 transitions, the unselected buffer always stayed fixed.

This gives us a way to predict which scan words a diagnostic read can affect.
The [cache model](REVERSE_ENGINEERING.md#conflict-period) still leaves total capacity open.

## 14. Can ordinary reads replace repeated ASI 2 writes?

**After one initial ASI 2 write, reading the 20 predicted conflicts made changes visible across all 141 mapped channels.**
That includes the 140 screen channels and the bottom sensor.
Reading a single unrelated address the same number of times left both buffers fixed.

We ran each variant three times, including a set in reverse order.
Each run recorded five scans with indices 3, 0, 1, 2, 3.
The table covers all 12 selected updates per variant.
The links go to the final set.

| Variant | Changed words per update | Updates with all 141 mapped channels changed | Updates with changes in all 10 lines |
|---|---:|---:|---:|
| [Fixed address](examples/eviction-control.txt) | 0 | 0/12 | 0/12 |
| [Predicted conflicts](examples/eviction-lines.txt) | 71–74 | 12/12 | 10/12 |
| [Repeated ASI 2 write](examples/eviction-repeat.txt) | 72–74 | 12/12 | 12/12 |

The unselected buffer stayed fixed on all 36 transitions.
On two A updates with predicted conflicts, words 72–74 in the last line stayed equal.
Equal values alone cannot tell us whether that line was stale.

[The probes](REVERSE_ENGINEERING.md#buffer-eviction) still use OEM startup and one initial ASI 2 write.

## 15. Does the probe need the first ASI 2 write?

**No. After OEM initialization, ordinary conflict reads alone exposed changes in all 141 mapped channels on every selected update.**
The fixed-address controls saw the initial data and then stayed fixed, with or without the write.

We ran all four variants twice, reversing the order for the second set.
Each run recorded five scans, starting at index 3.
All 75 data words in each buffer differed from the startup fill in the first record of every run.
The table covers both sets and links to the second.

| Reads per pass | Probe ASI 2 writes | Changed words per selected update | Updates with all 141 mapped channels changed |
|---|---:|---:|---:|
| [20 predicted conflicts](examples/initial-lines-only.txt) | 0 | 73–74 | 8/8 |
| [20 predicted conflicts](examples/initial-lines.txt) | 1 | 72–74 | 8/8 |
| [Same address 20 times](examples/initial-fixed-only.txt) | 0 | 0 | 0/8 |
| [Same address 20 times](examples/initial-control.txt) | 1 | 0 | 0/8 |

The unselected buffer stayed fixed on all 32 transitions.
Both conflict probes saw changes in all ten lines of each selected buffer.
[The comparison](REVERSE_ENGINEERING.md#initial-asi-2-write) covers the probe’s own ASI 2 write.

## 16. Can we acquire scans without the OEM program?

**Yes, with partial coverage.**
A 384-byte [SPARC program](firmware/independent.s) started the scan engine and captured alternating updates on channels 40–109.
The bridge was built without a backup and uploaded only the independent counter and the selected probe.

We ran the four variants in both orders on one A4 Lite.
Each recorded five snapshots after two warm-up intervals.
The links go to the reverse run.

| Probe | Recorded indices | Words different from fill in A, B | Channels that varied |
|---|---|---|---|
| [Idle](examples/independent-idle.txt) | 0, 0, 0, 0, 0 | 0, 0 | None |
| [Basic](examples/independent-basic.txt) | 3, 0, 1, 2, 3 | 32, 0 | None |
| [Mask](examples/independent-mask.txt) | 3, 0, 1, 2, 3 | 75, 75 | None |
| [Start](examples/independent-start.txt) | 3, 0, 1, 2, 3 | 75, 75 | 40–109 |

The first 32 words of A in `basic` and all data words in `mask` held `1FFE1FFE`.
With [one additional control write](REVERSE_ENGINEERING.md#independent-scan-acquisition), 62–70 channels changed on each of eight transitions.
Only the buffer selected by the new index changed.
Channels 0–39 and 110–149 stayed at `1FFE`.

These recordings establish varying raw values after a controller reset.
They do not establish touch response, physical channel order or startup from a full power loss.

## 17. Which registers extend scan coverage?

**Fifteen consecutive writes starting at `FF0800A0` gave us varying samples at all 141 positions mapped in the OEM recordings.**
The [480-byte probe](REVERSE_ENGINEERING.md#scan-register-sequence) generates the settings on the controller.
The bridge was built without an OEM backup.

We ran the five probes in both orders on one A4 Lite, resetting the reader between runs.
Each position below changed at least once across four transitions in each run.
The links point to the reverse run.

| Probe | Last register written in sequence | Varying positions | Total |
|---|---|---|---:|
| [seq0](examples/independent-seq0.txt) | None | 40–109 | 70 |
| [seq7](examples/independent-seq7.txt) | `FF0800B8` | 0–109 | 110 |
| [seq14](examples/independent-seq14.txt) | `FF0800D4` | 0–139 | 140 |
| [seq15](examples/independent-seq15.txt) | `FF0800D8` | 0–140, 145–149 | 146 |
| [seq16](examples/independent-seq16.txt) | `FF0800DC` | 0–140, 145–149 | 146 |

All ten runs recorded indices 3, 0, 1, 2, 3. Only the selected buffer changed on each of the 40 transitions.
The sixteenth write added no coverage in these runs.
Positions 145–149 remain unidentified.

The [earlier sweeps](#2-oem-acquisition) placed the screen at 0–139 and the bottom-center sensor at 140 under OEM firmware.
[Experiment 18](#18-do-independent-scans-follow-a-finger) tests touch response and physical order with the independent program.

## 18. Do independent scans follow a finger?

**Yes.** On one A4 Lite, both swipes followed the [channel order measured with OEM firmware](#2-oem-acquisition).
We built the bridge without an OEM backup and ran the [continuous scan program](REVERSE_ENGINEERING.md#continuous-independent-acquisition) in RAM.

The [90-second recording](examples/independent-touch.log.gz) contains 1,189 alternating buffer reads.
The viewer found eight peaks using the same baseline and threshold as the OEM recordings.
Both buffers picked up each gesture.

| Gesture | Observation |
|---|---|
| Center, then clockwise from top left | The five holds peaked on channels 67, 135, 134, 4 and 5, respectively. |
| Left to right, 33–37 s | The strongest channel visited column offsets 0, 5, 1, 6, 2, 7, 3, 8, 4, 9 in order. |
| Top to bottom, 38–42 s | The strongest channel moved through every row from 13 to 0, then reached 140. |
| Bottom-center bezel, 45–47 s | Channel 140 peaked at 918 counts above baseline. |

Gesture peaks ranged from 648 to 918 counts above baseline.
The largest increase in a separate [ten-second idle recording](examples/independent-idle.log.gz) was 34 counts across 128 reads.

B4 advanced about 54 times per second. Each host read spanned two or three index changes, so a single heatmap can mix scans.
This confirms raw touch response along the tested paths. Pixel calibration and contact reporting remain open.

## 19. How close are the estimates to OEM reports?

**The median separation was 4 sensor units, one sixteenth of a cell.**
The [paired recording](examples/paired.log.gz) contains 969 reads from one A4 Lite running OEM firmware.
We estimated one position from each raw buffer on the computer, then compared it with the report sampled just before that read.
The [estimator](REVERSE_ENGINEERING.md#estimating-one-contact) uses no report data.

| Gesture interval | Paired screen positions | Median distance | Largest distance |
|---|---:|---:|---:|
| Center and four inset corner holds, 5–30 s | 124 | 2.2 | 10.3 |
| Horizontal swipe, 30–38 s | 60 | 6.7 | 28.4 |
| Vertical swipe, 38–75 s including the final bezel test | 42 | 8.8 | 32.6 |

Distances are Euclidean in upright sensor units, with 64 units per cell.
The largest gap occurred at 39.925 s near the start of the downward swipe.
The estimate was (312, 50) and the report was (306, 18).
Motion between the report and the buffer read can contribute to the gap.

A weighted average cannot reach beyond the outer cell centers.
In the earlier [bezel recording](examples/bezel.log.gz), 115 of 116 paired screen reports fell outside those centers on at least one axis.
The median separation there was 26.0 units.

In the new recording, after the five-second baseline, 226 reads gave two screen positions, 590 agreed on no contact and 49 agreed on the bezel.
The estimate alone detected contact on six reads and the OEM report alone on three.
We excluded 25 missing reports and five multi-contact reports.

On the [independent recording](examples/independent-touch.log.gz), the center hold peaked at (325, 486) and the four corner holds landed in their expected quadrants.
The [idle recording](examples/independent-idle.log.gz) produced no contacts.
The independent program supplies no reference coordinates, so the distance measurements above apply only to the paired OEM run.

## 20. Can the controller calculate touch coordinates?

**Yes. The controller and Python agreed on all 1,451 sampled reports** in a [90-second recording](examples/controller.log.gz) on one A4 Lite.
The [916-byte SPARC program](REVERSE_ENGINEERING.md#controller-coordinate-reports) ran without an OEM image.
It published 262 sampled screen positions, 59 bezel readings and 1,130 clear readings.

| Gesture | Controller output in upright sensor units |
|---|---|
| Center and four inset corners, clockwise from top left | Peak positions (304, 503), (76, 104), (552, 107), (540, 815) and (115, 821) |
| Left to right | Across went from 56 to 601 |
| Top to bottom | Down went from 32 to 864, followed by the bezel |
| Bottom-center bezel hold | 51 consecutive sampled bezel reports |

The scan number advanced from 87 to 4,951 in about 90 seconds, approximately 54 updates per second.
Reading the verification data limited host sampling to about 16 reports per second.
Python used the same signed differences as the controller. Agreement checks the coordinate calculation only.
It does not validate the baseline against an external reference, establish pixel accuracy or cover the scans between samples.

## 21. How fast can the reader receive coordinates?

**The A4 Lite received about 54 distinct reports per second** when it read only the eight-byte report.
The same 916-byte controller program and RAM bridge ran all three tests.
The diagnostic mode also retrieved 141 signed differences for verification.

| Run | Distinct scans received | Scan numbers skipped | Reports/s |
|---|---:|---:|---:|
| [Diagnostic, idle, 10 s](examples/diagnostic-idle.log.gz) | 158 | 381 | 15.76 |
| [Compact, idle, 10 s](examples/compact-idle.log.gz) | 542 | 0 | 54.16 |
| [Compact, gestures, 60 s](examples/compact.log.gz) | 3,244 | 1 | 54.06 |

Rates use the first and last distinct observations. The diagnostic log uses host timestamps and the compact logs use [reader timestamps](REVERSE_ENGINEERING.md#compact-report-timing).
The gesture run included center and upper-left holds, a swipe from 32 to 608 across, and a bottom-center bezel hold.
We received 446 screen, 174 bezel and 2,624 clear reports.
The only missing scan, 3,192, fell between two clear readings after the gestures.
The reader paused for 19.153 ms between those polls. The log cannot identify the cause.

Of 20,110 polls, 16,866 repeated a scan and 1,199 needed a second pair of reads.
Polls took 2.166 ms at the median and 4.331 ms at the 95th percentile.
Continuous polling occupied 77.0% of the measured time.
The compact run checks delivery and report consistency. It omits the independent coordinate calculation check from experiment 20.

## 22. Can the controller signal a new report?

**Yes. Our independent program pulsed GPIO9 after publishing each contact and once on release.**
The reader saw no edges in the [eight-second control](examples/irq-control.log.gz) with the original coordinate program.
With [periodic signaling](examples/irq-periodic.log.gz) it received 55 pulses on scans 88 through 520, exactly eight scans apart.
This isolates the [output register](REVERSE_ENGINEERING.md#touch-interrupt-on-gpio9) from touch detection.

We repeated a center hold, left-to-right swipe and bottom-center bezel hold in separate 60-second runs on one A4 Lite.
Each rising edge had a matching fall and a stable report.

| Touch program | Center | Swipe | Bezel | Clear after each gesture | Median high time |
|---|---:|---:|---:|---:|---:|
| [OEM V1.1.7](examples/irq-oem.log.gz) | 150 | 209 | 170 | 5 | 1,018 µs |
| [Independent](examples/irq-touch.log.gz) | 116 | 179 | 142 | 1 | 1,018 µs |

Counts are pulses. Gesture durations varied. The OEM header indicated two contacts on 37 bezel reports.
We classified only the first point and ignored stale coordinates when the count was zero.
All 440 independent pulses had consecutive scan numbers within each gesture through release.
The swipe went from 32 to 608 across. Neither run produced a contact on the idle timeout reads.

The median delay from rising edge to read start was 7 µs in both runs.
On independent scan 2,131, the reader started reading 11.558 ms after the rise, after the pulse ended.
Queuing the edge preserved the notification even though the pin was low.

The independent run spent 3.5% of elapsed time in reads, including reads after the 100 ms timeout and excluding the wait itself, compared with 77.0% during continuous polling in experiment 21.
These runs include different amounts of idle time. Experiment 23 tests recovery from a missed release.

## 23. Can the reader stop polling while idle?

**Yes. The reader made zero touch-report reads during 10 seconds of idle time and recovered all 34 deliberately missed releases.**
The [reader](REVERSE_ENGINEERING.md#interrupt-driven-reads) waits for GPIO9 to rise and checks for silence only while a contact is active.

| A4 Lite recording | Reads on rising edges | Reads on timeout | Releases |
|---|---:|---:|---:|
| [Idle, 10.05 s](examples/reader-idle.log.gz) | 0 | 0 | 0 |
| [Gestures, 60.46 s](examples/reader-touch.log.gz) | 362 | 0 | 3 |
| [Synthetic contacts without release pulses, 20.26 s](examples/reader-missing.log.gz) | 136 | 34 | 34 |

The unchanged touch program from experiment 22 produced 102 center reports, 164 swipe reports and 93 bezel reports.
Each gesture ended with a clear report on the next scan. Scan numbers were consecutive within each gesture through release.
The swipe went from 32 to 608 across. The reader started reading a median of 33 µs after the rising edge and took two matching reads on every first attempt.

With the release pulse suppressed, the reader found a clear report on the first timeout every time.
The interval from completing the last contact read to completing the clear read ranged from 31.232 to 32.874 ms.
This interval includes the 30 ms timeout, scheduler timing and I²C work. It does not measure physical lift latency.

The controller kept scanning and the reader stayed awake. Experiment 24 tests wakeup from light sleep.
A contact whose every pulse is lost can still go undetected.

## 24. Can touch wake the reader from light sleep?

**Yes. A center touch woke the ESP32-S3 after 20.389 seconds on one A4 Lite.**
The controller advanced from scan 100 to 1,200 without a reload or a new baseline.
GPIO9 was still high when the reader resumed. The first two reads agreed on (343, 420) in sensor units.

| Run | Backup timer | Wake source | Median time in sleep call |
|---|---:|---|---:|
| [Silent control](examples/wake-control.log.gz) | 200 ms | 12 timer | 200.020 ms |
| [Periodic pulse](examples/wake-periodic.log.gz) | 200 ms | 12 GPIO | 110.844 ms |
| [Synthetic contact](examples/wake-contact.log.gz) | 700 ms | 12 GPIO | 480.304 ms |
| [Center touch](examples/wake-touch.log.gz) | 60 s | 1 GPIO | 20,389.033 ms |

In both scheduled runs every read returned the scan that issued the [first expected pulse](REVERSE_ENGINEERING.md#light-sleep-and-gpio9).
A real touch has no known starting scan, so the center test establishes wake and a usable report only.
Time in the sleep call includes waiting for the pulse. We did not measure touch latency or battery draw.
The RAM bridge ran over USB with the display unused. Sleep between page turns in the full reader still needs testing.

## 25. Does the fixed baseline stay clear at idle?

**The [interrupt reader](examples/reader-idle-30m.log.gz) saw no false touches in 1,800.10 seconds.**
Across 3,595 idle waits there were zero rising edges and zero report reads.
The last heartbeat before the run was 86 and the first one afterward was 96,806.
The runner checked these values outside the reader log.

We then ran a [separate diagnostic](REVERSE_ENGINEERING.md#fixed-baseline-diagnostic) to measure the margin below the 180-count threshold.
The [idle recording](examples/drift-idle.log.gz) covered 3,328 consecutive scans with no crossings.
The first and last block observations were 60.874 seconds apart.

| Buffer | Largest screen difference | Largest bezel difference |
|---|---:|---:|
| A | 26 | 21 |
| B | 23 | 18 |

In a [second recording](examples/drift-touch.log.gz) a center hold produced 80 screen reports (scans 554–633)
and a bottom-center bezel hold produced 103 bezel reports (708–810). Each was continuous and cleared on the next scan.
The screen peaked at 776 and the bezel at 926. Both buffers recorded one crossing on channel 140 for the bezel hold.

Only the short recordings measured individual channels. We still need an overnight run with touches before and after
to check whether this fixed baseline also preserves sensitivity over time.

### Can the recorder survive a host pause?

During the [A4 stress check](examples/drift-stress-a4.log.gz) the Mac
stopped requesting blocks for ten seconds after blocks 3 and 19.
The ESP32 kept reading the controller. On each restart seven more blocks
were waiting behind the first one returned. The queue drained both times.
All 40 blocks passed replay, covering scans 65–2,624 with no gaps or
contacts. Acquisition lag peaked at one scan and the final heartbeat
reached 2,667. This checks short stalls on one reader. The overnight
test remains open.

The [short-baseline A4 repeat](examples/short-bezel-stress-a4.log.gz)
used eight samples per bank. Scans 17–2,576 covered 40 consecutive
blocks over 45.795 seconds between observations. Both ten-second pauses
again left seven other blocks queued after the first read. The queue
drained both times. Maximum acquisition lag was one scan and the final
heartbeat was 2,619. Screen and Home peaked at 31 and 28 respectively,
with zero crossings. This [diagnostic](firmware/bezel8.s) checks the
fixed reference independently of multi-touch tracking and lift recovery.

## 26. How long does controller startup take?

**The current 32-sample baseline takes about 1.19 seconds to collect. Uploading the eight pages takes 99 ms.**
Both the [first run](examples/boot-first.log.gz) and the [repeat](examples/boot.log.gz) gave 30 clean starts
per setting. We repeated the comparison after adding experiment 25 to the bridge. The four controller images
were byte-identical between runs.

The table shows milliseconds from the [repeat at 100 kHz](REVERSE_ENGINEERING.md#timing-controller-startup).
Each pair is the median and 95th percentile. The total ends when two reads agree on the first usable report.

| Samples per buffer | First scan | Baseline (ms) | Total (ms) |
|---:|---:|---:|---:|
| 32 | 65 | 1,193.9 / 1,193.9 | 1,648.9 / 1,649.1 |
| 16 | 33 | 597.3 / 597.3 | 1,052.1 / 1,052.4 |
| 8 | 17 | 298.7 / 298.7 | 753.2 / 753.7 |
| 4 | 9 | 149.7 / 149.7 | 604.7 / 604.8 |

The remaining time included about 72 ms for reset and settling, 243 ms for setup, 21 ms for scan startup
and 21 ms from the baseline marker to the first stable report. These include the bridge's reset and setup delays
and the cost of observing the markers. USB loading and the runner's waits fall outside the measurement.

The reader stayed powered over USB while GPIO3 reset the controller. We checked the first two reports with
the panel untouched. Keep 32 samples as the default until we test a finger already down at startup and repeat
the drift and sensitivity checks with a shorter baseline.

## 27. What happens with a finger down at startup?

**The initial hold and lift produced no reports, but the controller missed three of ten subsequent taps.**
We used the normal 32-sample touch program with the reader on USB power. Ten [untouched resets](examples/held-idle.log.gz)
gave no reports and a maximum change of 22 counts in the middle two rows relative to a clean start.

In the [held starts](examples/held-touch.log.gz), a finger rested near the center across each controller reset.
The largest baseline increase in each buffer ranged from 348 to 773 counts. Lifting left a negative difference
at the touched area. On the next tap, much of the signal had already been counted as part of the baseline.

| Missed tap | Scans with a center signal | Peak above untouched baseline | Peak above startup baseline |
|---:|---:|---:|---:|
| 2 | 315–320 | 716 | 16 |
| 4 | 266–274 | 749 | 97 |
| 5 | 259–267 | 712 | 164 |

Each peak is the largest difference in the two recorded rows during the tap. The threshold was 180.
The controller reported one continuous screen contact for each of the seven other taps.
The full sensor array can trigger a report outside these two rows. We scored detection only, without testing position accuracy.

The [reference measurement](REVERSE_ENGINEERING.md#held-start-reference) distinguishes missed taps from missing input samples.
A real reader starting under a finger has no such clean reference. Before shortening startup, test whether the controller
can recognize the lift and recover sensitivity without treating a held finger as idle.

## 28. Can the controller recover when the finger lifts?

**The [recovery program](firmware/recovery.s) detected 10/10 taps after held starts.**
There were no reports during the initial holds or lifts. The [previous program](#27-what-happens-with-a-finger-down-at-startup)
detected 7/10 in a separate run. Both used 32 samples per buffer on the same USB-powered Lite.

The [new recording](examples/recovery-touch.log.gz) includes the original differences and corrected reports.
The controller applied one correction 7–8 scan intervals after the first clear reference scan in each trial.
The tap followed 92–126 intervals after that first clear scan. Each tap produced one continuous contact and cleared on lift.
On all 71 tap scans the corrected peak reconstructed from the middle two rows matched the peak over all 141 channels.
In five trials those two rows would have stayed below 180 without correction. Other rows could still have triggered a report.

All 30 untouched resets gave 96 clear reports each with no adjustment across [run 1](examples/recovery-idle.log.gz),
[run 2](examples/recovery-idle-2.log.gz) and [run 3](examples/recovery-idle-3.log.gz). The largest difference from the untouched reference
in the recorded rows was 37 counts.

We tuned the [recovery rule](REVERSE_ENGINEERING.md#one-correction-after-lift) using the two recorded rows from experiment 27.
The first model crossed threshold one scan early on trial 2. Leaving 64 counts of margin gave 10/10 in replay
before the new hardware trials. The host reference scores the test. The controller never receives it.

This checks center taps after a pause. Immediate taps, very long initial holds, grip changes and edge accuracy remain open.
A sustained negative disturbance can resemble a lift. The recovery program remains a separate experiment.

## 29. When does lift recovery miss a tap?

**The Lite registered 5/6 quick retaps and 2/3 taps after long holds.** The [recording](examples/recovery-window.log.gz)
shows no early reports and nine distinct return contacts against the untouched reference. We used the same 32-sample
[recovery program](firmware/recovery.s) as experiment 28, with USB power.

| Missed trial | First clear scan | Tap scans | Peak above untouched reference | Controller peak |
|---|---:|---:|---:|---:|
| 5 · quick | 166 | 173–176 | 754 | 170 |
| 7 · long | 750 | 876–880 | 734 | 168 |

The threshold was 180. The quick gaps ranged from six to nine scans. Trial 5 left seven clear scans.
The controller needed eight stable scans and committed the correction at scan 184, after the tap.
Two other seven-scan gaps produced reports without a correction. Gap alone does not predict success.
The first return contact lasted 142 scans. We kept it because the nine-scan gap was quick.

All three long holds outlasted the search. The controller closed it at scan 577, before the first clear scans
at 750, 745 and 744. Two taps still exceeded threshold. Trial 7 fell 12 counts short.

### Timing comparison in replay

[Replay](lab/held.py) changes the number of stable scans required and the number of post-baseline scans
during which recovery can start. The untouched reference defines the gesture boundaries for scoring.
Only the original differences in channels 60–79 drive the [model](lab/recovery.py).

| Stable scans | Search length in scans | Quick | Long |
|---:|---:|---:|---:|
| 8 | 512 | 5/6 | 2/3 |
| 6 | 512 | 6/6 | 2/3 |
| 8 | 1,024 | 5/6 | 3/3 |
| 6 | 1,024 | 6/6 | 3/3 |

Six stable scans with a 1,024-scan search is a candidate for a fresh test. The two-row model cannot establish
what the full array will report. A shorter stability check or a longer search may also accept more disturbances.

## 30. Do six stable scans and a longer search prevent missed taps?

**The Lite detected 4/6 quick retaps and 2/3 taps after long holds.** All nine [gestures](examples/six-window.log.gz)
were distinct, with no early reports. The [six-scan program](firmware/recovery6.s) kept 32 baseline samples per buffer
and doubled the search to 1,024 scans. We used one USB-powered Lite without an OEM backup.

The [untouched reference](examples/six-idle.log.gz) stayed clear until the search closed at scan 1,089.
All 30 subsequent starts passed with 96 scans each. Across all 3,905 scans the highest controller peak was 26.
There were no corrections or contacts.

| Missed trial | First clear scan | Correction scan | Tap scans | Reference peak | Controller peak |
|---|---:|---:|---:|---:|---:|
| 1 · quick | 164 | 179 | 170–172 | 598 | 80 |
| 6 · quick | 163 | 178 | 169–171 | 602 | 157 |
| 8 · long | 728 | 733 | 827–830 | 473 | 118 |

**Six clear scans can include a settling scan.** In trials 1 and 6, channels 62 and 67 varied by
99 and 90 counts, then 65 and 93 counts respectively. Each exceeded the 64-count stability limit.
Both channels settled for the last five scans. The controller corrected only after the tap ended.

**The longer search reached all three lifts.** Corrections came at scans 734, 733 and 727.
In trial 8, channel 62 varied by 82 counts over scans 728–733. The controller committed on other channels.
One scan later the range on channel 62 fell to 17, but the one-time correction was already fixed.
That channel peaked at 118 during the tap, below the threshold of 180.

[Replay](lab/held.py) with five stable scans and a 1,024-scan search predicts 6/6 quick and 2/3 long on this recording
and 6/6 quick and 3/3 long on the previous one. These are estimates from two rows. Trial 7 reached 724 on the
controller while the untouched reference in those rows peaked at 249. The two runs used different gestures.

Keep the six-scan image experimental. Next, record which channels participate in each correction and test
whether a channel that settles one scan later can join safely before the next contact.

## 31. Can a channel join the correction one scan later?

**Yes. The Lite registered all six quick retaps and all three taps after long holds.**
Each [tap](examples/join-window.log.gz) produced one screen contact with no early reports.
We used one USB-powered Lite without an OEM backup. The [new program](firmware/recovery_join.s)
keeps 32 baseline samples per buffer, six stable scans and the 1,024-scan search from experiment 30.

The [untouched reference](examples/join-idle.log.gz) closed at scan 1,089. All 30 subsequent starts passed.
Across 3,905 scans the peak reached 26 with no corrections or contacts.

In trial 1, the controller corrected channels 52, 62 and 67 at scan 166. At scan 167 it added 116 counts to
channel 57 and 124 to channel 72. The tap began at scan 168. The other eight trials used only the first group.
Quick gaps ranged from six to eight scans. The three long holds first cleared at scans 720, 722 and 721.

### Did the extra scan save a tap?

The two-row peak stayed the same with and without the additions on all nine fresh taps.
A clean run demonstrates that the follow-up can work alongside detection. It does not establish how often
it helps or whether it can cause false touches under other conditions.

For the [previous recording](examples/six-window.log.gz), [replay](lab/held.py) keeps the controller's original
decision at scan 733 in trial 8. Channel 62 qualifies at 734 for a 337-count correction. That would raise
the tap peak in the recorded rows from 118 to 455, above the threshold of 180, assuming the unrecorded
channels leave room under the twelve-channel limit. Both earlier quick misses still end before the initial
correction. Shortening that first decision is a separate experiment.

## 32. Does five-scan recovery catch quick retaps?

**The Lite registered all six quick retaps and all three taps after long holds.**
Each [tap](examples/five-window.log.gz) produced one screen contact with no early reports.
The quick gaps lasted six or seven scans. The long holds first cleared at scans 730, 721 and 718.

The [five-scan program](firmware/recovery5.s) kept the 32-sample baseline per buffer, 1,024-scan search and
one-scan follow-up from experiment 31. We used one USB-powered Lite without an OEM backup. The
[untouched reference](examples/five-idle.log.gz) closed at scan 1,089. All 30 subsequent starts passed.
The highest peak across 3,905 scans was 25, with no corrections or contacts.

### What changed on quick retaps?

Four gestures left six clear scans with the first still settling. The five-scan model corrected the
baseline immediately before the returning finger. The six-scan model corrected it after the tap.

| Recording and trial | Tap scans | Six-scan model peak | Five-scan model peak | Measured controller peak |
|---|---:|---:|---:|---:|
| [30](examples/six-window.log.gz) · 1 | 170–172 | 80 | 541 | 80 |
| 30 · 6 | 169–171 | 157 | 585 | 157 |
| [32](examples/five-window.log.gz) · 2 | 164–167 | 81 | 719 | 719 |
| 32 · 6 | 166–168 | 13 | 611 | 611 |

The threshold was 180. Both models allow the follow-up and use only channels 60–79. Experiment 30 ran
six scans without a follow-up. Its initial correction came too late for a follow-up to help.
On trial 5 of the fresh recording, channel 62 joined at scan 169 with a 740-count correction.
That raised the two-row peak from 272 to 691. Both values would have triggered a report.

Across the three earlier recordings (29–31), five scans with the follow-up projected 18/18 quick and
8/9 long, compared with 16/18 and 8/9 at six scans. The two-row model could not initiate recovery on
trial 8 of experiment 30. [Experiment 31](#31-can-a-channel-join-the-correction-one-scan-later) showed
what happens when replay uses the full controller's recorded decision instead.

Five scans is the better candidate for the next test. These center taps on one Lite leave short-lived
disturbances, other panel locations and the overnight baseline check open.

## 33. Does Home use the same channel on the A4 and Lite?

**Yes. Only channel 140 reached the threshold during the isolated bottom-center holds on both readers.**
The A4 has a Home marking and the Lite has none. The measurements support using the same sensor
mapping on these two units. They cannot tell us whether the physical digitizers are identical.

We ran the [fixed-baseline diagnostic](REVERSE_ENGINEERING.md#fixed-baseline-diagnostic) on one
USB-powered non-Lite A4. The [idle run](examples/a4-bezel-idle.log.gz) gave 640 clear scans.
The screen peaked at 22 and the bezel at 17, below the threshold of 180.

| Isolated hold | Scans | Bezel peak | Highest screen signal |
| --- | ---: | ---: | ---: |
| [A4](examples/a4-bezel-touch.log.gz) | 811–982 | 753 | 117 |
| [Lite, experiment 25](examples/drift-touch.log.gz) | 708–810 | 926 | 118 |

In the A4 run the three short Home taps gave 13, 13 and 10 bezel reports. The three taps on the
bottom screen row gave 22, 20 and 20 screen reports. None of these six taps crossed the other
region's threshold. A single slide crossed both thresholds for 11 scans going down to Home and
four coming back up. Each slide switched the reported region once without an intervening clear scan.

### What happened when we held Home and touched the center?

Channel 140 stayed above threshold for all 673 scans from 2,799 through 3,471. During scans
3,082–3,340 the strongest screen channel was always 72 near the center. Both signals reached
threshold for those 259 consecutive scans. The current single-point decision switched between
screen and bezel **68 times** during the hold, with 157 bezel and 102 screen reports in the overlap.

This gives us a test for reporting Home independently of the screen. A reader acting on each change
of winner could create spurious presses. A transition at the bottom row also needs to be distinguished
from a separate finger at the center. Detecting two fingers on the glass remains untested.

## 34. Can the controller report Home and a screen point together?

Yes. The [fixed-baseline probe](firmware/bezel.s) on the non-Lite A4 kept the first contact
throughout both holds. The second appeared once and cleared once in each case. It uses one
[flag in the point word](REVERSE_ENGINEERING.md#independent-bezel-report) for channel 140.
The released five-scan recovery program is unchanged.

The [idle run](examples/a4-independent-bezel-idle.log.gz) had zero reports in 896 scans.
The [gesture run](examples/a4-independent-bezel-touch.log.gz) covered 3,584 scans. Both Home
taps stayed on the bezel and both bottom-row taps stayed on the screen.

| Gesture | Scans with both active | Screen position during overlap (across, down) |
|---|---|---|
| Slide down to Home | 1,247–1,257 (11) | 341–353, 864 |
| Slide up from Home | 1,528–1,532 (5) | 332–342, 864 |
| Hold Home, add center, lift center | 2,219–2,414 (196) | 284–303, 440–447 |
| Hold center, add Home, lift Home | 3,125–3,265 (141) | 340–344, 438–440 |

Home stayed active for 713 scans in the first hold. Applying the old strongest-signal rule to
these same samples would have hidden the screen finger for all 196 scans of overlap. In the
reverse order the point stayed present for 640 scans. The old rule would have dropped it for
138 of the 141 overlapping scans. In experiment 33 the older report switched regions 68 times
during one hold. Replaying its thresholds shows just two changes to the active regions.

Both single-finger slides also raised the flag alongside a point. In all 16 such scans the point
was at the bottom of the grid. A reader still needs to distinguish crossing that boundary from
a separate Home press. We have yet to test two contacts on the glass or this format with lift recovery.

## 35. Can a reader distinguish Home presses from slides?

On these recordings, yes. The same independent report worked on the A4 and the Lite's unmarked
bottom-center bezel. The [Lite idle run](examples/lite-home-idle.log.gz) stayed clear for 768 scans.
In the two combined holds, the Lite reported a point with the bezel flag for 246 and 234 consecutive
scans. The stronger signal changed 12 and 56 times during those holds.

[The replay](lab/home.py) uses just the screen point and the bezel flag. It waits for the flag to
clear before issuing Home. A point in the bottom row (down ≥ 832) while the flag is set cancels
that press, even if the finger moves away again. A direct change from screen alone to bezel alone
or vice versa also cancels it. A finger held near screen center can stay down across a Home press.

| Recording | Bezel taps accepted | Glass taps triggering Home | Slides cancelled | Combined holds accepted |
|---|---:|---:|---:|---:|
| [A4, experiment 34](examples/a4-independent-bezel-touch.log.gz) | 2/2 | 0/2 | 2/2 | 2/2 |
| [Lite](examples/lite-home-touch.log.gz) | 2/2 | 0/2 | 4/4 | 2/2 |

Each quick Lite swipe had just one scan of overlap. On the downward swipe, dropping scans 1,868
and 1,869 hides the entire bottom row. The reader sees a point at down 792 followed by bezel alone.
That case motivated the direct transition rule. [Tests](tests/test_home.py) removed one to five consecutive
reports at every possible position within each of the six slides. None of those 2,385 simulated
gaps produced Home. All kept the clear reports before and after the gesture.

This conservative rule can cancel a deliberate press made with another finger on the bottom row.
A clear gap within a slide could still split it into two gestures. This was offline replay of
fixed-baseline reports. The released controller and reader behavior are unchanged.

## 36. Does lift recovery work with independent Home reports?

**Both held starts passed on the non-Lite A4.** The [combined program](firmware/bezel5.s)
uses 1,496 bytes and still fits in 12 pages. The released five-scan image is unchanged.

An isolated Home press reaches threshold on just one channel. The old rule required two channels
to fall together. The [new rule](REVERSE_ENGINEERING.md#independent-bezel-with-five-scan-recovery)
accepts a single stable drop on channel 140. A lone screen channel still cannot trigger recovery.

The [idle run](examples/combined-idle.log.gz) covered the full search through scan 1,089 and 30 more
starts of 96 scans each. Across 3,905 scans the screen peaked at 24 and the bezel at 20 against a
threshold of 180. No corrections or contacts occurred.

In each [gesture trial](examples/combined-touch.log.gz) we lifted the startup finger, held the other
region, then pressed and released the original spot while keeping the other finger down. The first
contact stayed present through both transitions. No contact appeared before the new press.

| Held at startup | Correction scan | Corrected channels | Return peak before → after correction | Consecutive scans with both |
|---|---:|---|---:|---:|
| Home | 186 | 140 | 38 → 742 | 183 |
| Screen center | 190 | 62, 67, 72, 77 | 70 → 545 | 184 |

Peaks cover the returning finger during overlap, using channel 140 for Home and channels 60–79
for center. Only one region was held through each startup. Recovery still closes on the first
reported contact. A stable disturbance on channel 140 could resemble a lift. These two trials
do not establish long-term stability or recovery with two fingers already down at startup.

## 37. Does the Lite recover both regions?

**Yes, with a placement caveat.** The Lite ran the same 12-page program as the A4 in experiment 36.
The [idle recording](examples/lite-combined-idle.log.gz) had no corrections or contacts in 3,905
scans, including 30 restarts. Screen and bezel peaks were 25 and 22 against a threshold of 180.

The [first run](examples/lite-combined-touch.log.gz) passed one of two trials. After a Home-held
start, channel 140 recovered at scan 190. Its return peak rose from 32 to 855, with 257 consecutive
reports of both contacts. Replay produced one Home action on release.

After a center-held start the bezel stayed active from scan 373 through 922. The screen reported
192 consecutive center points, plus 53 bottom-row points before and 101 after the center touch.
All 154 extra points were at down 864, with peaks of 180–212. The [Home rule](lab/home.py) cancelled the
press on release because of the bottom-row overlap. The recording cannot establish exactly
where the bezel finger landed.

### Checking placement

We repeated three [stationary holds](examples/lite-combined-boundary.log.gz) twice, following the
[placement diagram](docs/experiments/home.md#37-check-the-same-recovery-program-on-the-lite). The Lite has no
Home mark. We used the center of the bottom bezel where the A4 has its symbol.

| Target | First hold | Second hold |
|---|---|---|
| Home button | 257 bezel-only scans | 253 bezel-only scans |
| Boundary | 277 simultaneous scans, screen peak range 486–645 | 198 simultaneous scans, screen peak range 368–704 |
| Just inside display | 247 screen-only scans | 250 screen-only scans |

Only the two Home holds produced Home actions. The two boundary holds produced nine cancelled
bezel releases in total because the flag dropped and returned during the second hold.

The [center-held retry](examples/lite-combined-center.log.gz) used the clarified Home position.
Both contacts appeared for 236 consecutive scans with no extra bottom-row points. The recorded
center peak rose from 559 to 740 after correction. Home fired once in replay at scan 983.
Placement is a plausible explanation for the earlier cancellation. The retry alone cannot prove it.

### Offline comparison

When the bezel is active, the model suppresses bottom-row points below 244, the detection threshold
of 180 plus the estimator's existing 64-count noise margin. It suppressed all 154 extra points in
the first Lite run and restored one Home action there. It preserved every point in the six stationary
holds. In the earlier A4 and Lite recordings it removed six points during slides, preserving
every Home decision and release scan, including cancellation of all six slides.

The candidate uses a peak available in the diagnostic log. The compact report lacks that value.
A light touch near the boundary could be lost, so this remains a replay experiment. Neither the
controller firmware nor the reader was changed.

## 38. Can the screen resolve two fingers?

**Yes, on the Lite we found two simultaneous peaks in 450 sampled reports.** The existing
single-point probe stores the 140 screen differences from the same scan as its report.
[Replay](lab/peaks.py) uses those readings to estimate another point. The controller still reports
one point. No firmware change or OEM image was needed.

The [idle run](examples/two-finger-idle.log.gz) had 167 readings and a peak of 23 against a
threshold of 180. The [gesture run](examples/two-finger-touch.log.gz) captured 1,164 readings,
one every three or four controller scans. The table counts consecutive **samples** with two peaks.
The controller point agreed with the strongest peak's estimate throughout.

| Gesture | Time in recording | Two peaks | Of those, one connected region | Closest estimates in cells |
|---|---|---:|---:|---:|
| Left and right | 12.57–16.05 s | 59 | 0 | 7.36 |
| Top and bottom | 27.92–32.69 s | 80 | 0 | 10.72 |
| Diagonal | 43.34–46.35 s | 51 | 0 | 12.18 |
| Pinch and spread | 52.46–68.08 s | 260 | 75 | 2.04 |

### Why count peaks?

The [upright grid](lab/coordinates.py) connects cells sharing a side or corner. One method groups
connected cells at or above 180. The other finds local maxima at or above 180, counting a flat
top once and resolving ties by lowest raw channel number. It applies the existing 3 × 3 weighted
centroid to each peak separately. Both methods exclude bezel channel 140.

From 56.85 to 61.30 seconds, counting regions alone would have lost the second contact. At the
closest sample, scan 3,188 at 57.64 seconds, three consecutive cells read **749, 349, 647**.
The middle cell joined the regions while leaving two peaks. The estimated points were
(277, 477) and (406, 455) in sensor units, with 64 units per cell. The neighborhoods share
samples here, so the separation is an estimate. This run did not establish a minimum distance.

The [regression tests](tests/test_peaks.py) found no second peak in 6,886 earlier readings from the
controller, independent touch, paired, sweeps and bezel recordings, excluding raw baseline
collection. A broad single contact could still produce multiple maxima. Ordering peaks by
strength can swap fingers. The next question is how to keep identities stable as strength
changes and when one finger lifts.

## 39. Should we subtract the screen median?

**Keep the current detection threshold on the original readings.** Both readers show a shared
idle cycle. Removing it before detection dropped the first recorded sample of two touches.
Correcting only the coordinate weights kept those samples, with little change in position.

### Untouched panels

The screen median reversed sign after 13 scans and repeated after 26 (about 0.48 seconds).
We paired samples by controller scan number because the host reads only every third or fourth
scan. The correlations use the unrounded median of channels 0–139. Noise is the median across
those channels of each channel's standard deviation over time.

| Recording | Samples | Correlation at 13 scans | At 26 scans | Noise before → after |
|---|---:|---:|---:|---:|
| [A4](examples/common-idle.log.gz) | 247 | −0.9957 | +0.9968 | 12.48 → 2.28 |
| [Lite](examples/two-finger-idle.log.gz) | 167 | −0.9916 | +0.9935 | 11.84 → 2.96 |

Neither run reported a touch. The largest original idle reading was 23 against a threshold
of 180. These recordings establish the pattern but leave its physical cause open.

### Does the correction help during touch?

[Replay](lab/common_mode.py) subtracts the nearest integer median from the screen, leaving bezel
channel 140 alone. **Full** uses the corrected grid for detection and centering. **Weights only**
keeps the original peaks and regions and uses corrected values just for the 3 × 3 centroid.
If no weight survives at a peak, it keeps the original centroid.

* On the [A4](examples/common-touch.log.gz), all three methods found the same 189 active screen
  samples, including the light hold and three taps. Across 84 consecutive steps of that hold,
  RMS movement fell from 0.957 to 0.779 sensor units per sample with either correction. A cell
  spans 64 units. The median shift across all active samples was one unit, with a maximum of three.
  The offline Home rule accepted the hold and cancelled both slides in all three replays.
* On the [Lite pinch run](examples/two-finger-touch.log.gz), all 450 two-peak samples survived.
  Full correction lowered the first single touch at scan 602 from 180 to 166. The next sampled
  scan, 605, reached 589 before correction.
* In the [earlier Lite run](examples/controller.log.gz), full correction lowered scan 2744 from
  183 to 171. Scan 2748 reached 721. Both gestures remained visible in the sampled logs.
  We cannot infer a controller delay from the gaps between host reads.

The hold gives us one measure of steadiness. Absolute accuracy remains unknown. The gain is
small enough to leave the firmware unchanged and track two fingers on the original readings next.

## 40. Can local correction reduce noise?

**Yes. The quiet-electrode estimate reduced typical idle variation by about 92% on both
readers.** Its clearest benefit during touch was steadier single-finger coordinates. Keep
detection on the original readings while testing this as a coordinate correction.

### Estimating the background

[Replay](lab/local_noise.py) compares the original readings and experiment 39's screen median
with three local methods. Each screen row has two groups of five alternating columns.
Those are consecutive groups of five in raw channel order. All methods leave channel 140 alone.

* **Positive** takes the second and third smallest readings in each group, averages them
  and clamps the integer result to at least zero. It reduces only positive values, stopping at zero.
  This models one operation inferred from the A4 V1.1.7 processing path at `0x25A0`.
  The call at `0x2624` sorts the group, `0x2644–0x2678` averages selected ranks and
  `0x26B4–0x26EC` applies the offset. The lab uses its own scans and baseline throughout.
* **Signed** subtracts that pair's rounded mean in either direction.
* **Quiet** averages readings within 16 counts of the rounded screen median. With fewer
  than two qualifying electrodes in a group, it uses the screen median. We chose 16 for
  this comparison because the largest idle residual after screen correction in experiment
  39 was 14. A finger can raise most of a group and bias the ranked estimate.

### Device recordings

Median across the 140 channels of each channel's standard deviation in counts over time

| Untouched recording | Samples | Raw | Screen | Positive | Signed | Quiet |
|---|---:|---:|---:|---:|---:|---:|
| [A4](examples/common-idle.log.gz) | 247 | 12.48 | 2.28 | 6.75 | 0.97 | 0.92 |
| [Lite](examples/two-finger-idle.log.gz) | 167 | 11.84 | 2.96 | 6.74 | 1.02 | 0.96 |
| [Lite repeat](examples/local-idle.log.gz) | 198 | 11.97 | 2.93 | 6.78 | 1.01 | 0.96 |

The [new Lite run](examples/local-touch.log.gz) recorded 746 samples, including 161 consecutive
pairs. We kept the original peaks and changed only the 3 × 3 centroid weights. The table gives
RMS movement between adjacent samples in sensor units (64 per cell). For pairs, we choose the
assignment with the smaller sum of squared movements so changes in pressure can swap peak order.

| Hold | Seconds | Raw | Screen | Positive | Signed | Quiet |
|---|---:|---:|---:|---:|---:|---:|
| Light center | 7–11 | 1.234 | 0.813 | 0.886 | 0.754 | 0.794 |
| Left edge | 20–24 | 1.376 | 0.936 | 1.277 | 0.953 | 0.969 |
| Side by side | 35–41 | 0.931 | 0.882 | 0.689 | 0.666 | 0.885 |

The quiet estimate reduced movement in six of seven hold windows across the recordings.
In the earlier Lite diagonal hold it increased from 1.052 to 1.080. All four gesture logs
retained the same Home decisions with corrected weights.

**Correction before detection carries a cost.** At scan 2395 during lift, both ranked methods
reduced the weaker peak from 205 to 166, below 180. Quiet correction kept it at 193
but lost three single-peak samples in earlier Lite runs and added one A4 screen sample
during a Home slide. The weights-only approach preserved all 611 sampled pairs.

### Does a steadier point stay in the right place?

We added each of the 612 untouched grids to four fixed synthetic signals. The reference is the
centroid of the clean signal. This isolates the effect of additive noise and filter bias.
It cannot establish physical accuracy. The table gives RMS error in sensor units.

| Signal | Raw | Screen | Positive | Signed | Quiet |
|---|---:|---:|---:|---:|---:|
| Light | 1.887 | 0.912 | 1.558 | 0.701 | 0.597 |
| Edge | 1.707 | 0.874 | 1.418 | 0.806 | 0.811 |
| Pair | 1.203 | 0.732 | 4.749 | 4.757 | 0.495 |
| Closer pair | 1.126 | 0.451 | 3.082 | 3.082 | 0.275 |

The raw detector merged the closer pair in 3 of 612 trials. We excluded those three from
every method's coordinate error and counted them separately. All other trials retained the
expected count. The ranked methods can look steady while moving the two estimates away from
their clean positions. Quiet correction merits further testing with moving pairs and a scan
time budget before adding it to the controller.

## 41. Does noise reduction improve position accuracy?

**Usually in simulation. On the reader we can measure steadiness, but the actual fingertip
center is unknown.** The raw estimate can be wrong too. The clean centroid used in experiment
40 measures sensitivity to noise and can have its own bias near an edge or another finger.

### Moving one finger beside another

The [Lite idle check](examples/motion-idle.log.gz) had 165 clear samples. The [gesture run](examples/motion-touch.log.gz)
recorded 745 samples, including a single-finger trip to the right edge and back and 280 uninterrupted
two-finger samples. The left finger was meant to stay planted. Its strongest electrode switched
between channels 65, 60 and 65 on scans 1711, 1714 and 1718. That moves the 3 × 3 window used
to calculate position. The estimated horizontal coordinate went from 72 to 63 to 73.

[Replay](lab/motion.py) keeps the original detector and compares three estimates for each peak.
**Quiet** uses experiment 40's local correction for centroid weights. **Blend** also averages
the estimates from nearly tied neighboring windows within the same scan. It excludes windows
containing another detected peak. A center must exceed the 64-count weight floor and lie within
64 counts of the strongest eligible center. Its vote falls linearly to zero over that range.
This is an offline candidate. No temporal averaging or previous finger positions are required.

| Estimate | Left finger RMS step | Largest step | Closest pair separation |
|---|---:|---:|---:|
| Raw | 2.214 | 11.05 | 153.47 |
| Quiet | 1.984 | 10.05 | 153.47 |
| Blend | 0.943 | 2.24 | 156.46 |

Units are 64 per cell. We identify the left finger by position because the fingers never cross.
The three methods preserved all 280 pairs and agreed on Home decisions across five gesture logs.
The smaller steps with blending do not establish which separation was right.

### Known centers

We simulated a light trip to the right edge, a diagonal, a pinch and a slide toward a stationary
finger. Each went out and back once per idle log using the original sample times. We tested the
triangular footprint from experiment 40 and a Gaussian with a standard deviation of 0.7 cells.
Each case reused the same 777 idle grids from four recordings. All clean and noisy samples had
the expected number of peaks. We matched pairs by the smaller total squared distance.

RMS distance from the **specified center** in sensor units, including both fingers for pairs

| Footprint | Path | Raw | Quiet | Blend |
|---|---|---:|---:|---:|
| Triangular | Edge | 4.70 | 4.55 | 4.56 |
| Triangular | Diagonal | 5.54 | 5.53 | 5.43 |
| Triangular | Pinch | 10.17 | 10.11 | 9.50 |
| Triangular | One planted | 2.42 | 2.17 | 2.16 |
| Gaussian | Edge | 4.51 | 5.07 | 5.07 |
| Gaussian | Diagonal | 4.11 | 4.09 | 4.09 |
| Gaussian | Pinch | 7.46 | 7.43 | 7.20 |
| Gaussian | One planted | 2.47 | 2.39 | 2.39 |

The Gaussian edge case shows why we need both measures. Quiet correction reduced RMS movement
from the same estimator's clean output from 1.42 to 0.62, yet increased error relative to the
specified center. For the triangular pinch, the largest noise-induced jump fell from 30.27 to
2.24 with blending. Even then the RMS error from the specified center was 9.50.

These shapes and additive noise are assumptions. Keep the firmware unchanged while checking
edge bias, near-tied peaks and controller cost. Absolute accuracy on glass needs an independent
position reference, such as a repeatably placed conductive tip at measured locations.

## 42. Do the two-contact calculations fit in one scan?

**Yes, for the fixed test case.** Both readers spent about 91% of the interval waiting for
the next scan after local correction and blending four windows per contact. This leaves room
to test live peak detection and tracking.

We ran the [RAM probe](firmware/budget.s) twice on each reader with the panel clear.
The [A4](examples/budget-a4.log.gz), [A4 repeat](examples/budget-a4-repeat.log.gz),
[Lite](examples/budget-lite.log.gz) and [Lite repeat](examples/budget-lite-repeat.log.gz)
all returned the expected values. Each run included 32 intervals per workload and 16
near-empty intervals for calibration.

| Work in the interval | Median wait polls across runs | Interval left | Estimated work |
|---|---:|---:|---:|
| Empty calibration | 18,644 | 100% | Reference |
| Live clear scan with five-scan lift recovery | 17,931.5–17,933 | 96.2% | 0.71 ms |
| Clear scan plus local correction | 17,169.5–17,170.5 | 92.1% | 1.46 ms |
| Same plus one centroid per contact | 17,122–17,123.5 | 91.8% | 1.51 ms |
| Local correction and four blended windows per contact on a clear scan | 16,980 | 91.1% | 1.65 ms |

The [host](lab/budget.py) subtracts the remaining counter from 65,536 to count unsuccessful polls
before the index changed. We divide by the median empty wait. Milliseconds use the earlier
approximation of 18.5 ms per scan. The extra arithmetic cost about **0.94 ms** over the clear
scan, including about 0.76 ms for local correction and its verification checksum.

### What the probe measures

The scan engine runs normally. After baseline collection, scans 72–199 rotate the four
workloads across all four hardware index positions. The extra work precedes the normal
buffer read. The probe stops on an unexpected index transition or an active report during
measurement. Scans 200–215 skip acquisition and wait for the next index with logging enabled.
The bridge reads the frozen log only after completion.

The second grid is a fixed 10 × 14 input in upright order. A histogram with tails clamped
to ±64 finds the median. Both middle ranks are 6. The 28 groups have exact integer means.
Python verifies the corrected grid checksum, the two centroids (376, 636) and (253, 247),
and the blended results (380, 639) and (255, 251) against [experiment 41](lab/motion.py).

The two peaks and eligible windows are specified in advance and lie inside the grid.
This measures the arithmetic for that case. A live implementation still needs to find peaks,
select windows, handle edges and rounding, track contacts, and publish a pair with IRQ.
The probe does not measure worst-case execution time or finger-to-reader latency.

## 43. Can the controller find two peaks in a live scan?

**Yes. On the Lite the controller kept both peaks for 366 consecutive sampled reports.**
In 119 of those reports the peaks shared one connected patch. All 192 [idle samples](examples/peaks-idle.log.gz)
were clear. The peak count and strongest channels agreed with [Python](lab/peaks.py) on all 815
[gesture samples](examples/peaks-touch.log.gz), including every clear sample.

| Gesture | Seconds | Screen peaks | Samples |
|---|---:|---:|---:|
| Left-to-right swipe | 7.68–10.52 | 1 | 47 |
| Left finger before the second landed | 16.77–17.39 | 1 | 11 |
| Hold, pinch and spread | 17.45–39.88 | 2 | 366 |
| Left finger after the right lifted | 39.94–47.25 | 1 | 120 |

At 24.08 seconds (scan 1383), the controller selected channels 63 and 62. The estimated
centers were 2.03 cells apart, the closest sampled pair. This is one gesture and does not
establish the resolution limit. At scan 1739 channels 63 and 66 both read 650. The lower
channel won the tie. The stronger peak switched sides 12 times. Strength order alone cannot
provide stable finger IDs.

### What ran on the chip?

The [SPARC probe](firmware/live_peaks.s) adds local maxima to the original single-point
diagnostic. It rearranges channels 0–139 into physical order and excludes the bezel. It visits
equal readings at or above 180 connected by sides or corners. A stronger neighbor disqualifies
the whole group. A flat peak counts once, using the lowest raw channel number. The probe
counts every peak and keeps the two strongest channels. The second coordinate in the replay
still comes from Python. The ordinary reader report remains single-touch.

The bridge reads one completed slot behind the latest report. Two extra words at byte offsets
296 and 300 hold the peak count and channel keys, then the remaining poll counter. The upper
halfword of the first word holds the count. The next two bytes encode the first and second
channels as 255 minus the raw index, with zero for an empty slot. [Decoding](lab/reports.py)
checks sequence, checksum, original point, peak result and poll range against the same scan.

### How much time remains?

The median wait was 18,203 polls with no contact, 17,745 with one peak and 17,680 with two.
Against the [empty wait](#42-do-the-two-contact-calculations-fit-in-one-scan) of 18,644 polls,
the two-peak path left about 94.8% of the scan interval. The controller advanced about 54 scans
per second while the host sampled about 16. Checks cover the sampled reports only.

This probe measures detection and the original single coordinate. It excludes lift recovery,
noise correction, blending, a second coordinate, tracking and IRQ delivery. A combined timing
test is still needed. The next experiment should keep the fingers identifiable through changes
in pressure and independent lifts.

## 44. Can one heartbeat read combine two scans?

Yes. Both USB recordings on December 18 stopped at a byte carry. The last block on
each reader had the expected scan number and passed its checksum. The reader timestamps
were 1.156 and 1.177 seconds after the previous block, consistent with 64 new scans.

| Reader | Last accepted idle blocks | Expected B4 at block end | Observed B4 |
|---|---|---|---|
| A4 | 128–2222 (41 min) | `0x22C00` | `0x22CFF` |
| Lite | 229–654 (8 min 24 s) | `0xA400` | `0xA4FF` |

Neither segment contained a screen or bezel report after the evening gestures. Neither
recording has a final heartbeat. The eight-hour test remains open.

The controller publishes B4 with one word store. I²C transfers the low byte first.
At the Lite transition from `0xA3FF` to `0xA400`, combining the old low byte `FF`
with the new high byte `A4` explains the exact reading. To test that explanation,
[the probe](firmware/rollover.s) writes only those two words, alternating in both
directions with the scan engine off. Each row records the first read and the value
accepted after two consecutive matching reads.

| Reader | Samples | First read A4FF | First read A300 | Invalid confirmed reads |
|---|---:|---:|---:|---:|
| [A4](examples/rollover-a4.log.gz) | 4,096 | 7 | 8 | 0 |
| [Lite](examples/rollover-a4lite.log.gz) | 4,096 | 5 | 7 | 0 |

This deliberately forces a carry on every transition. The counts do not estimate the
frequency during normal scanning. The fix belongs in the ESP32-S3 lab bridge. Both
fixed-baseline modes now confirm B4, including the initial and final status checks.
Existing replay checks still reject both failed heartbeat values.

With scanning restored, the [A4](examples/checked-a4.log.gz) completed 104 blocks
in 120.746 seconds between observations and the [Lite](examples/checked-a4lite.log.gz)
completed 103 in 120.663 seconds. Each crossed 26 low-byte carries, including the
last scan on the Lite. Both passed replay and the final heartbeat check with zero
screen or bezel reports. The released single-finger program is unchanged.

## 45. Can we keep finger IDs when the stronger contact changes?

**Yes, for the recorded gestures where two fingers stayed apart.** The stronger peak switched
sides 42 times across 1,257 sampled pairs. The [offline tracker](lab/tracking.py) kept each ID on
the same side throughout all seven intervals. The comparison uses raw peak centroids and
checks left versus right, or top versus bottom for the vertical and diagonal holds.
The tracker itself uses both coordinates and has no gesture labels.

| Lite recording | Consecutive pairs per interval | Changes of strongest side | Changes of tracked side |
|---|---:|---:|---:|
| [Two fingers](examples/two-finger-touch.log.gz) | 59, 80, 51, 260 | 0, 0, 3, 3 | 0 |
| [Close hold](examples/local-touch.log.gz) | 161 | 0 | 0 |
| [One finger moving](examples/motion-touch.log.gz) | 280 | 24 | 0 |
| [Live peaks](examples/peaks-touch.log.gz) | 366 | 12 | 0 |

The first contact takes ID 1. If both arrive together, the leftmost starts as 1, breaking
an X tie by Y. With two active contacts we compare both assignments and choose the smaller
sum of squared distances to their last positions. When a finger joins or lifts, the nearer
point keeps its ID. In the first side-by-side hold the right finger kept ID 2 for 53 samples
after the left lifted. In the live peak recording the left kept ID 1 for 120 samples after
the right lifted.

A clear sample frees both IDs. An exact cost tie, coincident points or more than two peaks
leaves the sample unassigned and resets tracking. Slots can be reused immediately. A pair
that merges into a single peak looks like a lift, and a fast crossing between samples can
swap physical fingers. These recordings have no independent fingertip positions. We still
need crossing and merge tests before relying on the IDs for gestures. The controller and
reader report are unchanged.

## 46. When do finger IDs become ambiguous?

**A correct final ID can hide a lost finger.** In the half-row shift, two peaks merged
into one in every trial. In 68 of 144 trials the final IDs still matched the simulated
fingers. The tracker had already treated one as lifted and assigned a free ID on separation.

[Simulation](lab/crossings.py) uses two equal 600-count signals. They start six cells apart
horizontally and move toward opposite sides by half a cell per sample over 13 samples.
The endpoint control drops the 11 intermediate samples, including their noise.

| Path | Trials with a merged pair | Correct throughout | Correct at end |
|---|---:|---:|---:|
| Four rows apart | 0 | 144 | 144 |
| Same path, endpoints only | 0 | 0 | 0 |
| Two rows apart, centered on rows | 0 | 144 | 144 |
| Same separation, both shifted down half a row | 144 | 0 | 68 |
| One row apart | 144 | 0 | 74 |
| Same row, pass through each other | 144 | 0 | 74 |
| Same row, reverse at the midpoint | 144 | 0 | 70 |

Two distinct failure modes matter for gestures. With just the endpoints, the tracker
swaps IDs despite seeing two peaks at both times. In the last two cases the complete
sensor grids are identical sample by sample, including noise. The two paths require
opposite answers after the midpoint. No tracker using these observations alone can
always select the right one. Exact overlap is a synthetic limit case.

### Which finger lifted?

Start on columns 2 and 6 of row 6. If one finger lifts and the other stays put, all
144 trials kept the correct ID for each survivor. Move the survivor to column 4
instead and either history produces the same two grids. The [tracker](lab/tracking.py)
declined to choose in 131 trials. Noise broke the exact tie in 13, assigning ID 1
seven times and ID 2 six times.

An offline check flagged a remaining point within one sensor unit (1/64 cell) of the
line equidistant from the two previous estimates. This flagged all 144 midpoint cases,
neither stationary control and none of the three recorded pair-to-single transitions
in experiments 38 and 43. It also missed every simulated merge above. This margin is
exploratory. For a gesture requiring two continuous contacts, end the gesture when a
peak disappears or the assignment is unresolved. Treat a later pair as a new gesture.
The tracker and both firmware programs are unchanged.

### What the counts mean

For each case we reused 72 nonoverlapping 13-sample windows from the untouched
`common`, `two-finger`, `local`, `motion` and `peaks` recordings. We added each window
to both the triangular and Gaussian footprints from experiment 41. Lift cases use
the first two samples. These are matched simulations with recorded backgrounds,
not independent physical trials or a measured resolution limit.

The replay uses the original peak detector, raw centroids and experiment 45 IDs.
For scoring only, each sample is matched to its known centers by minimum total
squared distance. A count mismatch, equal-cost match or unresolved ID fails that
sample. A merge means two simulated fingers produced only one peak. The near-tie
column counts runs with at least one flagged pair-to-single transition.

## 47. Can the controller calculate both screen coordinates?

**Yes. Both controllers matched Python on all 486 sampled replay reports, including
267 with two screen coordinates.** The [A4](examples/dual-idle-a4.log.gz) and
[Lite](examples/dual-idle-a4lite.log.gz) also returned 194 clear samples each in
12 seconds of live idle testing. The two-finger inputs came from recordings and
synthetic grids. We have yet to test live gestures with this probe.

| 15-second replay | No screen points | One | Two | Median wait polls with two |
|---|---:|---:|---:|---:|
| [A4](examples/dual-fixed-a4.log.gz) | 46 | 66 | 131 | 17,694 |
| [A4 Lite](examples/dual-fixed-a4lite.log.gz) | 46 | 61 | 136 | 17,695 |

Each reader saw the same [16 inputs](lab/dual.py) repeatedly. Eight came from
[experiment 43](examples/peaks-touch.log.gz). At the closest sampled pinch the
chip returned (404, 486) and (274, 491) inside one connected patch. The other
eight exercise the bezel, ties, corners, a flat peak, three peaks, and the
detection and weighting thresholds. A stronger bezel still wins the ordinary
single-point report while both screen positions remain available separately.

The [live probe](firmware/dual.s) reuses the same 3×3 weighted centroid for both
peaks. It adds 104 bytes to experiment 43, reaching 1,452 bytes of code or 12
packed pages (1,548 bytes). The [replay probe](firmware/dual_replay.s) loads
36 extra data pages at 0x0c00 and substitutes signed differences after baseline
collection. The two-point median left about 95% of the experiment 42 empty wait.
This measures spare scan time for these inputs. It excludes recovery, tracking
and interrupt delivery.

In each diagnostic slot, offsets 304 and 308 hold the strongest and second
strongest screen points, with x in the high half and y in the low half. Zero
means unused. The order can change with pressure. Stable finger IDs and a
multi-touch reader report remain separate steps.

## 48. Can the controller keep finger IDs?

**Yes, across all 42 changes of strongest finger in the seven recorded pairs.**
The A4 and Lite each ran the same sequence twice. All four runs produced
[identical logs](examples/ids.log.gz) and matched [Python](lab/tracking.py) on every
input, including seven unresolved assignments.

| Input sequence | Frames | Two IDs | One ID | Clear | Unresolved |
|---|---:|---:|---:|---:|---:|
| Four Lite recordings from experiment 45 | 2,010 | 1,257 | 738 | 15 | 0 |
| Eleven clean paths from experiment 46 | 99 | 64 | 22 | 11 | 2 |
| Assignment and reset checks | 35 | 12 | 9 | 9 | 5 |

We kept every recorded contact in order and reduced each run of empty samples
to one clear frame. In the first side-by-side hold the right finger kept ID 2
for all 53 samples after the left lifted. The [tracker](firmware/tracking.inc)
compares the total squared movement for both assignments. Equal costs,
coincident points or a third peak clear both IDs. The next single contact
starts again at ID 1.

The wide crossing kept both IDs through 13 samples. Giving the chip just the
two endpoints swapped them. The tracker also cannot tell a pass through a
merged peak from a reversal with the same observations. Agreement with Python
includes these known limits.

The [508-byte probe](firmware/ids.s) includes 380 bytes of tracking code.
It runs once with the scan engine off. The [builder](lab/ids.py) loads 134 pages
of coordinate pairs at 0x0800. The first word carries the peak count in its
top four bits. The controller writes the ID pair into the same bits of the
second word, preserving both positions for verification. This layout is for
replay only. Live tracking, scan timing and reader delivery remain untested.

## 49. Can one read carry two fingers and Home?

**Yes. Both readers returned 2,048 correct reports at 100 kHz.** All 32 inputs
appeared on both readers, including the transition from scan `FFFFFFFF` to zero.
Every retry succeeded on the second burst.

| Reader | First burst accepted | Retried | Median poll | Longest poll |
|---|---:|---:|---:|---:|
| [A4](examples/multi-a4.log.gz) | 1,810 | 238 | 2.527 ms | 5.064 ms |
| [Lite](examples/multi-a4lite.log.gz) | 1,805 | 243 | 2.527 ms | 5.062 ms |

All 481 rejected bursts had different headers at the two ends. On A4 poll 23,
the first header said two contacts and the trailer said one. The first record
combined bytes from across positions 100 (`0064`) and 500 (`01F4`) into a
plausible 356 (`0164`). The second record was empty. A retry returned just
ID 2 at (500, 300). A coordinate range check alone would miss the mixed value.

The [new report](REVERSE_ENGINEERING.md#multi-touch-report) fits two tracked
screen points, Home and a scan counter in 24 bytes. A lone ID 2 moves into the
first record without changing identity. An unresolved screen assignment signals
cancellation so the reader can discard the gesture without generating a tap.
Home can remain down through a cancellation.

The [probe](firmware/multi.s) runs experiment 48's tracker on a repeating sequence
of 32 inputs with the scan engine off. The first half uses the points and bezel
readings from experiment 47. The second adds changes of strength, separate lifts,
Home overlaps and ambiguous matches. The [offline tests](tests/test_multi.py) split
reads at every byte boundary across counter carries and check intermediate
stores at wraparound. Every accepted split matched a complete old or new report.

The host polled continuously and often read the same publication more than
once. The A4 covered 360 distinct scans and the Lite 358, with no gaps.
The 11.7% retry rate describes this fixed loop. Live scanning and reads
triggered by IRQ still need separate timing measurements.

## 50. Does the combined touch program fit in one scan?

**Yes. Two recorded fingers left about 88% of the scan interval free on both
readers.** Even the slowest synthetic scan left 75.4%, including the time
spent pulsing GPIO9. The [live program](firmware/combined.s) uses 2,696 bytes
of code, or 22 packed pages (2,838 bytes). The released program is unchanged.

| Reader | Live idle | Fixed inputs | Mean period in replay | Median pulse |
|---|---:|---:|---:|---:|
| A4 | [134 clear](examples/combined-idle-a4.log.gz) | [134 verified](examples/combined-replay-a4.log.gz) | 18.33 ms | 1.010 ms |
| Lite | [134 clear](examples/combined-idle-a4lite.log.gz) | [134 verified](examples/combined-replay-a4lite.log.gz) | 18.50 ms | 1.019 ms |

Each run covered scans 65–198 without a gap. Neither live idle run produced
an interrupt. Each replay produced all 112 expected pulses, including eight
release pulses. The next clear scan was silent every time.

| Work in one interval | Scans per reader | Median wait polls, A4 / Lite | Interval left |
|---|---:|---:|---:|
| Live idle | 134 | 17,926.5 / 17,926 | 96.1–96.2% |
| Two recorded screen contacts | 32 | 16,397.5 / 16,398 | 88.0% |
| Two corner contacts and Home | 8 | 16,529 / 16,529 | 88.7% |
| All 140 screen cells tied | 8 | 14,110.5 / 14,110.5 | 75.7% |
| All 140 active with two stronger peaks | 8 | 14,062.5 / 14,062.5 | 75.4% |

We divide the wait count by the [experiment 42 calibration](#42-do-the-two-contact-calculations-fit-in-one-scan)
of 18,644 polls. The shortest wait on either reader was 14,057 polls. These
are measured examples. Other inputs could take longer.

The [replay](firmware/combined_replay.s) runs the scan engine and substitutes
signed differences before lift recovery. The correction took effect after
scan 69 and added the late channel after scan 70. At scan 77 the stronger
finger changed sides. ID 2 survived alone on scan 78. Both fingers and Home
appeared together on scan 81. Three peaks cancelled tracking on scan 84.

The bridge polls for a complete report while measuring GPIO9 independently.
The program uses raw centroids. Live finger motion, interrupt-driven reads
and end-to-end gesture latency still need testing.

## 51. Do finger IDs survive live gestures?

**Yes, across all 3,076 two-finger scans in these four noncrossing holds.**
The stronger signal changed sides 54 times. Neither ID switched sides. Each
reader used the unchanged combined program from experiment 50 for one swipe,
a pinch and spread, a second hold in reverse order, and a Home hold with a
screen touch. Each recording contains 4,860 consecutive scans.

| Reader | Paired scans, pinch / reverse | Stronger side changes | Closest pinch | Home with screen | GPIO9 pulses |
|---|---:|---:|---:|---:|---:|
| [A4](examples/gestures-touch-a4.log.gz) | 1,368 / 146 | 7 / 1 | 2.44 cells | 198 scans | 3,268 |
| [Lite](examples/gestures-touch-a4lite.log.gz) | 1,408 / 154 | 45 / 1 | 2.41 cells | 221 scans | 3,384 |

In both holds the first finger lifted first. ID 2 stayed on the right after
the pinch and on the left in the reverse hold. On the A4 it remained alone
for 236 and 182 scans, respectively. On the Lite it remained for 250 and 179.
Home stayed active for 804 consecutive scans on the A4 and 846 on the Lite,
including the whole screen contact. Neither run produced a cancellation.

The [A4 idle control](examples/gestures-idle-a4.log.gz) and
[Lite idle control](examples/gestures-idle-a4lite.log.gz) each returned
810 clear scans and no pulses. The bridge observed a pulse for every active
scan and the first clear scan after each of the four gestures on each reader.

The [recorder](REVERSE_ENGINEERING.md#continuous-gesture-recording) polled
the report independently of GPIO9. We still need to test a reader that waits
for interrupts. The closest observed distances describe these pinches only.
We deliberately left space between fingertips, so the ambiguity after a
merged peak from experiment 46 remains.

## 52. Can interrupts deliver multi-touch reports?

**Yes. Both readers also recovered 128 of 128 deliberately silent releases.**
Each replay used 32 rounds of four contacts. The final active report held
ID 2 alone, Home alone, two fingers with Home, or a cancellation after a
third peak. Cancellation has zero fingers, so the reader must check the
cancel bit as well as the record count to keep the timeout armed.

| Reader | Idle reads | Normal IRQs | Release pulses suppressed | Last active read to clear, min / median / max |
|---|---:|---:|---:|---:|
| A4 | [0](examples/delivery-idle-a4.log.gz) | [384](examples/delivery-normal-a4.log.gz) | [128](examples/delivery-missing-a4.log.gz) | 31.61 / 32.13 / 32.61 ms |
| Lite | [0](examples/delivery-idle-a4lite.log.gz) | [384](examples/delivery-normal-a4lite.log.gz) | [128](examples/delivery-missing-a4lite.log.gz) | 31.62 / 32.11 / 32.60 ms |

The ten-second controls used the live program. Both controllers kept
scanning. In each fixed replay the [bridge](REVERSE_ENGINEERING.md#interrupt-driven-multi-touch-reads)
received the same 384 reports on the same scans. Suppressing the last pulse
of each gesture replaced exactly 128 interrupts with timeout reads. Every
timeout returned the first clear scan.

The [A4](examples/delivery-touch-a4.log.gz) delivered 1,425 live reports
and the [Lite](examples/delivery-touch-a4lite.log.gz) delivered 1,432.
Each recorded a tap, a two-finger hold and a Home hold with a screen
touch. ID 2 continued alone for 169 and 187 scans respectively. Home
remained active through the screen contact and after the finger lifted.
Each gesture ended with one clear report. There were no skipped active
scans, timeouts or retries.

On both readers the median delay from GPIO9 handler entry to starting
the read was 7 µs. The complete 24-byte report arrived in 2.534 ms
median and 2.542 ms maximum from handler entry.

These times start at the GPIO handler or the previous read completion.
They exclude the wait for the sensor to detect a finger. The timeout
can recover a lost release while the report is clear. A new touch before
the timeout can hide that gap, and a gesture with no observed interrupts
can still be missed altogether.

## 53. Does multi-touch survive a controller reset?

The [combined program](firmware/combined.s) ran unchanged on USB power.
Each trial reset the GSLX680 with GPIO3 and uploaded all 22 pages at
100 kHz. The ESP32 stayed powered. Timing starts at reset assertion
and ends when the ESP32 finishes reading the first valid 24-byte report
(scan 65). It excludes loading the lab probe over USB.

| Reader | Clean resets | Median upload | Reset to ready, median / p95 | Highest screen peak |
|---|---:|---:|---:|---:|
| [A4](examples/starts-idle-a4.log.gz) | 30/30 | 272.38 ms | 1,803.96 / 1,804.19 ms | 23 |
| [Lite](examples/starts-idle-a4lite.log.gz) | 30/30 | 272.37 ms | 1,813.92 / 1,814.74 ms | 26 |

Each timed reset covered 96 reports. A separate start followed the
full recovery window through scan 1,089. On both readers the search
closed on that scan without correcting any channels. All 3,905 reports
on each reader were clear, with no GPIO9 pulses. The screen threshold
is 180.

The [idle watch](REVERSE_ENGINEERING.md#multi-touch-reset-trials) continued
on that last baseline for 120.17 seconds on each reader. The A4 advanced
to scan 7,636 and the Lite to 7,579. All 60 heartbeat checks per reader
passed without an interrupt. The watch samples the counter every two
seconds. It does not measure the peak signal between samples or establish
overnight stability.

### Shorter calibration

The [eight-sample program](firmware/combined8.s) averaged eight samples
from each alternating bank. Its first report arrived on scan 17. The
[short-start trials](docs/experiments/multi-touch.md#compare-a-shorter-calibration)
used the same reset and 100 kHz upload procedure as the controls above.
The release still uses 32 samples per bank.

| Reader | Clean resets | Median upload | Reset to ready, median / p95 | Highest screen peak |
|---|---:|---:|---:|---:|
| [A4](examples/starts-short-idle-a4.log.gz) | 30/30 | 272.38 ms | 922.68 / 922.80 ms | 30 |
| [Lite](examples/starts-short-idle-a4lite.log.gz) | 30/30 | 272.37 ms | 924.72 / 925.32 ms | 34 |

Median time to the first usable report fell by 881 ms on the A4 and
889 ms on the Lite. About 315 ms went to reset and preparation, 272 ms
to upload and 335–338 ms to the controller starting and the first read.
These measurements cover touch initialization. They exclude reader boot,
page rendering and the delay from a physical tap to an action.

Both readers returned 3,905 clear reports without corrections or GPIO9
pulses. Recovery closed at scan 1,041. All 60 subsequent heartbeat
checks per reader passed over two minutes. The peaks were higher than
in the 32-sample runs and remained below 180. A longer idle run is still
needed to assess drift with this baseline.

Both readers ignored the finger held through startup. After lift they
corrected the baseline, accepted a new press and tracked the second
contact through release of the first. All four trials ended clear.

| Reader and held spot | Correction scan | Corrected channels | Both down, scans | Second alone, scans |
|---|---:|---|---:|---:|
| [A4 Home](examples/starts-short-home-a4.log.gz) | 237 | 140 | 274 | 271 |
| [Lite Home](examples/starts-short-home-a4lite.log.gz) | 227 | 140 | 293 | 273 |
| [A4 center](examples/starts-short-center-a4.log.gz) | 227 | 62, 67, 72, 77 | 294 | 248 |
| [Lite center](examples/starts-short-center-a4lite.log.gz) | 258 | 62, 72, 76, 77, 82 | 242 | 272 |

Three earlier A4 Home attempts are excluded. The first had no contacts
and no lift correction. The bridge now checks the commit scan before
reading the correction list. The second ended with the screen finger
still down. We extended Home from 864 to 1,512 reports. In the third,
Home registered after startup. For the repeat we cued the hold before
loading the RAM probe.

### What if a finger was already down?

With the original 32 samples per bank, both readers recovered Home and screen center after the startup finger
lifted. Neither reported the initial hold. Each accepted the same contact
again, kept it through a second contact and preserved the second one when
the first lifted. Every completed sequence ended with a clear report.

| Reader and held spot | Correction scan | Corrected channels | Both down, scans | Second alone, scans |
|---|---:|---|---:|---:|
| [A4 Home](examples/starts-home-a4.log.gz) | 286 | 140 | 151 | 138 |
| [Lite Home](examples/starts-home-a4lite.log.gz) | 269 | 140 | 152 | 135 |
| [A4 center, repeat](examples/starts-center-a4.log.gz) | 281 | 52, 62, 66, 67, 72, 76 | 284 | 274 |
| [Lite center](examples/starts-center-a4lite.log.gz) | 273 | 52, 57, 62, 67, 72 | 265 | 262 |

The [first A4 center trial](examples/starts-center-first-a4.log.gz)
recovered at scan 273 but recorded just one contact. The spoken cue was
unclear. We kept this incomplete 864-scan trial and repeated it with a
longer interval and explicit instructions to touch the right side.
The repeat and the Lite used 1,512 scans. On the A4 the stronger peak
changed sides during the overlap. The right finger kept ID 2 throughout.

## 54. How often does the OEM program report?

**About once per four counter increments during the recorded contacts.**
The fivefold difference in counter rates corresponds to a much smaller
difference in touch notification rates.

| Recording on the Lite | Result |
|---|---:|
| OEM B4 per second, [sweeps](examples/sweeps.log.gz), [bezel](examples/bezel.log.gz), [paired](examples/paired.log.gz) | 273.52, 273.45, 273.69 |
| [OEM GPIO9](examples/irq-oem.log.gz), 541 short gaps | 14.607 ms median |
| [Independent GPIO9](examples/irq-touch.log.gz), 437 short gaps | 18.488 ms median |

The [first dispatch probe](examples/live-first.txt) saw counts 41–56 in
steps of one. The [last](examples/live-last.txt) saw 44–104 in steps of
four. This agrees with the [reference and accumulation paths](REVERSE_ENGINEERING.md#oem-startup-reference).
The captures used different runs. They do not measure physical touch latency.

At the steady counter rate, 41 increments would take about 150 ms,
including about 58 ms for the 16 reference samples. Neither duration
was measured at startup. The code can take other paths.

The [independent setup probes](#17-which-registers-extend-scan-coverage)
already show a long wait before contact processing. Basic through seq14
spent 19,246 polls in the first recorded wait, seq15 and seq16 spent
18,652. The change is about 3%. These settings alone do not explain
the factor of five. [Next measurements](docs/experiments/startup.md#54-compare-counter-and-report-cadence)
should separate the hardware interval from the cost of computing a report.

## 55. How short a baseline should we try?

**Test eight samples per bank first.** At the scan periods in the
[combined reset trials](#53-does-multi-touch-survive-a-controller-reset),
16 total scans cost about 294–296 ms. Four per bank is the next candidate.

| Samples per bank | A4 / Lite peak residual | A4 / Lite reset to ready at 100 kHz (ms) |
|---|---:|---:|
| Original means | 24 / 25 | 1,804 / 1,814 measured |
| 32 sampled again | 24 / 26 | 1,804 / 1,814 reference |
| 16 | 25 / 27 | 1,217 / 1,222 projected |
| 13 (one full noise cycle) | 26 / 26 | 1,107 / 1,111 projected |
| 8 | 30 / 32 | 923 / 925 projected |
| 4 | 34 / 36 | 776 / 777 projected |
| 8 then refine toward 32 | 28 / 28 | Same first report as 8 in the model |

Peak is the largest absolute remaining difference across channels 60–79
and Home in 30 short idle recordings per reader. Each has 96 scans
**after** the real baseline. The original uses all 96. A new mean uses
the first 2N and is scored on the remainder. The detection threshold is
180. The model cannot reproduce analog settling at reset.

All choices matched the original two-row projection on the four sets of
Lite retaps, 24/24 quick and 11/12 delayed. The same [long hold in trial 8](#30-do-six-stable-scans-and-a-longer-search-prevent-missed-taps)
failed throughout. The model only sees the recorded rows and can miss
corrections triggered elsewhere. Across five held Home or center resets
on both readers, all choices disagreed with the untouched reference on
the same one scan. On A4 scan 566 of the center trial the original screen
peak was 159 after correction versus 203 relative to the clean panel.
Home remained down.

Refinement stops on the first excursion beyond ±64 from the seed.
Even so, a synthetic 48-count offset for 48 scans after a clean seed
raises the learned baseline by 36. A subsequent 200-count signal reads
164 and disappears. The fixed eight-sample mean retains it.

Quartering just the measured upload time would put the eight-sample
projection at 719 / 721 ms. This is optimistic. It excludes any added
overhead or retries. Earlier [raw memory reads](#reading-the-data) failed
at 400 kHz. Measure uploads and report reads separately before relying on
the faster bus. See the [replay and hardware criteria](docs/experiments/startup.md#55-replay-short-baselines).

## 56. Do retaps survive short calibration?

**All ten retaps passed on the marked A4 repeat.** The first run also
produced a screen response to every return touch, but only five met the
strict two-row timing check. Both runs used the same [16-scan program](firmware/combined8.s)
and [scoring rule](docs/experiments/startup.md#56-test-retaps-after-short-calibration).

The [untouched reference and 30 resets](examples/short-idle-a4.log.gz)
gave 3,905 consecutive samples across 31 starts, no points, Home flags
or corrections. The largest screen peak was 33 against a threshold of 180.

| Marked A4 run | Quick, clean | Long, clean | Unresolved | Clear scans before quick retaps |
|---|---:|---:|---:|---:|
| [First](examples/short-retaps-a4.log.gz) | 4/6 | 1/4 | 1 | 5–8 |
| [Repeat](examples/short-retaps-a4-repeat.log.gz) | 6/6 | 4/4 | 0 | 6–7 |

The repeat corrected the held contact four or five scans after the
first clear sample in all ten trials. The four delayed taps followed
102–111 clear scans. Each retap produced one continuous screen response
with no early points or Home flags.

The first run shows two limits of the test.

- The reference covers only channels 60–79. On trials 3, 6 and 8 the
  full screen stayed above threshold for one more scan than these rows.
  Trial 9 produced points at y = 563–571 on scans 804–808, entirely
  outside the reference interval. It stays unresolved. Trial 1 had
  an eight-scan gap but the return touch itself lasted 1,252 scans.
- On trial 10 the first early point at (299, 842) closed recovery at
  scan 73. Of 48 early points, 29 were on the bottom row. Incidental
  edge contact was possible. The retap peaked at 252 against 673 in the
  untouched reference and registered one scan later. The recording cannot
  distinguish an extra finger from a false detection.

This checks the point and Home flag before finger ID assignment.
It does not measure reader actions. Repeat on the Lite before drawing
a conclusion for both models.

## 57. Does short calibration preserve first and edge taps?

**Both programs passed all eight taps apiece on the marked A4.** Each
round began with a gentle center tap after a clear reset, followed by
left, right and bottom taps. All 16 presses stayed in the requested region
with a single finger ID and a release interrupt. None triggered Home or
a cancellation. The [two idle rounds](examples/first-taps-idle-a4.log.gz)
had 1,025 clear scans each and peak counts of 23 and 29 against 180.

| [Tap round](examples/first-taps-touch-a4.log.gz) | Samples per bank | Reset to first report (ms) | First center peak | First bottom point (x, y) |
|---|---:|---:|---:|---|
| 1 | 32 | 1,803.33 | 544 | 288, 833 |
| 2 | 8 | 921.88 | 375 | 306, 848 |
| 3 | 8 | 921.86 | 374 | 293, 849 |
| 4 | 32 | 1,804.79 | 471 | 313, 835 |

The shorter baseline saved about 0.88 s per reset. All four bottom taps
started on the last sensor row. The [procedure](docs/experiments/startup.md#57-compare-first-and-edge-taps)
checks controller reports and interrupts. Finger placement and pressure
varied, so the peak differences cannot establish a change in sensitivity.
The first contacts arrived 2.72–3.69 s after readiness. A tap during
startup or immediately after the first report remains untested here.

## 58. Can one early tap affect the next?

**Yes, in the single-electrode model.** When the first pulse started on or
after the first usable report, all three baseline lengths detected both
pulses once in every replay. Starting during calibration could make the
next weak pulse disappear or look like two contacts.

Consider a four-scan, 220-count pulse starting three scans before the first
report. One bank measures it once during calibration and the other twice.
With eight samples per bank, the rounded means rise by 28 and 55 counts
even in silence. A later 220-count pulse then reads **192, 165, 192, 165**.
Only the first and third readings clear 180. With 32 samples the same
pulse reads 213, 206, 213, 206 and stays above threshold.

[Replay](docs/experiments/startup.md#58-model-taps-during-calibration)
adds those pulses to [A4](examples/combined-idle.log.gz) and
[Lite](examples/lite-combined-idle.log.gz) idle recordings. Each entry
counts split return pulses out of 30 traces, across nine alignments.

| Samples per bank | A4 | Lite |
|---|---:|---:|
| 32 | 0 | 0 |
| 16 | 0–30 | 0–28 |
| 8 | 17–30 | 16–30 |

A 400-count repeat stayed intact throughout. But when a 400-count first
pulse occupied the last four calibration scans, eight samples per bank
missed every 220-count repeat. Even the 32-sample baseline split some
repeats in that case, up to 13/30 on A4 and 12/30 on Lite.

These are controlled inputs on recorded noise. They do not reproduce a
finger's shape, analog startup, neighboring electrodes or reader gestures.
The counts cannot estimate a reader's double-tap rate. Keep the release
baseline while checking the effect on the controller, including the first
release interrupt and a later tap at the same spot.

## 59. Can a single pulse produce two presses?

**Yes. Keep the 32-sample release baseline.** On the marked A4, the
eight-sample diagnostic split 8 of 12 weak return pulses after an earlier
pulse overlapped calibration. The 32-sample diagnostic split 0 of 12.
Both kept all return pulses intact when the first pulse started at or
after readiness. All 400-count repeats produced a single contact.

The [sweep](examples/boundary-touch-a4.log.gz) used 72 resets with the
panel untouched. The controller added two four-scan pulses of equal
strength to live channel 67. Onset is relative to the first usable report.
Each entry counts split pulses out of three trials at 220 counts.

| Onset | First, 8 samples | Repeat, 8 samples | Repeat, 32 samples |
|---:|---:|---:|---:|
| −4 | Entirely in calibration | 2/3 | 0/3 |
| −3 | 0/3 | 3/3 | 0/3 |
| −2 | 0/3 | 2/3 | 0/3 |
| −1 | 3/3 | 1/3 | 0/3 |
| 0 | 0/3 | 0/3 | 0/3 |
| +1 | 0/3 | 0/3 | 0/3 |

In trial 15, scans 33–36 peaked at 213, 149, 208 and 150. The 24-byte
reports alternated between finger 1 at (352, 480) and no contact.
GPIO9 pulsed on all four scans, including both releases. The 72 trials
produced 143 release pulses for 132 pulses that extended into reporting.
Both [quiet controls](examples/boundary-idle-a4.log.gz) stayed clear.

The [noiseless SPARC simulation](docs/experiments/startup.md#optional-noiseless-check)
matched the model in all 26 cases. It reproduced the split at −3.
At −4 the model predicted a missed repeat with eight samples. On the A4
the repeat registered in all three trials, twice as a split. Live readings
can cross the threshold in either direction.

The [test](docs/experiments/startup.md#59-test-calibration-overlap-on-the-controller)
establishes that the controller can publish an extra press and release.
It samples one electrode on one unit. It does not measure how often a real
finger produces that signal or how the reader interprets it.

## 60. Can paired samples prevent split taps?

Yes for the four-scan pulses on the marked A4. After both
[quiet controls](examples/boundary-paired-idle-a4.log.gz) stayed clear,
the [72-reset comparison](examples/boundary-paired-touch-a4.log.gz)
alternated the two estimates with eight samples per bank. Both took
about 934 ms from reset to the first report read (median). The probe
added signals to live channel 67 with the screen and bezel untouched.

| Result per 36 resets | Ordinary mean | Paired estimate |
|---|---:|---:|
| Split weak repeats after calibration overlap | 11/12 | 0/12 |
| Repeats active for all four scans | 24/36 | 36/36 |
| First pulses split among those reaching reporting | 3/30 | 0/30 |
| Release interrupts for 66 expected contacts | 80 | 66 |

In trials 15 and 16 the first pulse started three scans before reporting.
The ordinary mean gave return peaks of 212, 150, 209 and 147, crossing
the 180-count threshold twice on the way down. Pairing gave 234, 203,
233 and 199, followed by one release. All 30 first pulses reaching the
paired reports stayed active for every visible scan. The six entirely
inside calibration stayed invisible with both estimates.

These trials used one electrode on one reader. Gentle taps, Home and
held starts still need live checks on both models.

On recorded noise the [paired estimate](firmware/boundary_pair.s) kept
all 9,720 four-scan return pulses above threshold for all four reports.
Each first pulse that reached reporting produced one contact. This covers
30 idle traces per model, nine overlapping alignments, six onsets and
three strength combinations from experiment 58. The alignments reuse
samples. These counts describe simulated inputs.

The controller pairs each electrode reading with the one eight scans
later in the same bank. If they differ by more than 64 counts, it counts
the lower one twice. Otherwise it keeps both. A single burst lasting up
to eight scans can affect at most one reading of each pair. The
[SPARC simulation](docs/experiments/startup.md#60-compare-paired-samples-with-the-ordinary-mean)
matched the model in all 43 cases.

There are limits. In a quiet model, adding 220 counts for the last nine
calibration scans hits both members of one pair. A 220-count return
then reads 220, 165, 220, 165 and splits again. A single downward error
of 800 counts can also create a false 200-count peak on that bank.
Replaying held starts on the recorded rows gave the same two exceptions
as the ordinary mean (one of 36 retaps and one screen/Home scan).
The release still uses 32 samples per bank.

## 61. How long can a touch overlap calibration?

On recorded A4 and Lite noise the [second-lowest reading](firmware/boundary_second.s)
kept both pulses intact through **12 scans of overlap**. Pairing managed
eight. The new estimate tolerates one unusually low reading and up to
six high readings among the eight per bank.

### Marked A4 in RAM

After [48 quiet reports](examples/boundary-overlap-idle-a4.log.gz), the
[96-reset comparison](examples/boundary-overlap-touch-a4.log.gz) added
signals to live channel 67 with the reader untouched. Each overlap got
six trials per estimate, three at each initial strength. The repeat
always added 220 counts.

| Overlap in scans | Paired, full repeats | Second-lowest, full repeats |
|---|---:|---:|
| 4 and 8 | 12/12 | 12/12 |
| 9 | 0/6 | 6/6 |
| 10 and 12 | 0/12 | 12/12 |
| 13 | 0/6 | 0/6 |
| 14 and 16 | 0/12 | 0/12 |

For second-lowest, all 60 pulses at the tested overlaps through 12 scans
lasted four reports and produced one release each. At 13 scans both pulses
split in all six trials. Trial 27 returned peaks of 222, 5, 220 and 6,
crossing the 180-count threshold twice in each direction. At 14 and 16
scans neither pulse registered. Pairing split all six repeats at nine scans.

Median reset to first report read was 938.3 ms for pairing and 938.5 ms
for second-lowest. At about 18.53 ms per scan, the extra four scans
cover roughly 74 ms of overlap. Real gestures still need testing.

### Replay on recorded noise

The [model](docs/experiments/startup.md#61-extend-a-touch-through-calibration)
held the first signal through four reports, then added a weak four-scan
return after 12 clear scans. The table gives the first overlap where any
return lost at least one active scan. Both readers gave the same cutoffs.

| Estimate per bank | 220 then 220 counts | 400 then 220 counts |
|---|---:|---:|
| Release mean of 32 | 5 scans | 3 scans |
| Paired eight | 9 scans | 9 scans |
| Second-lowest of eight | 13 scans | 13 scans |

For second-lowest, both pulses were full in all 14,040 comparisons at
0–12 scans. At 13 scans one bank had only one clear sample. Its second
reading in sorted order already included the touch. Both pulses split
in all 1,080 comparisons. At 14–16 scans both banks included the touch
and both pulses disappeared. The 55,080 total comparisons reuse 30 idle
traces per reader at nine alignments. These are controlled single-electrode
inputs. A real finger can trigger the multi-electrode lift correction.

There is a cost even on clear starts. The largest absolute idle residual
on the recorded rows and Home rose from 30 to 35 counts on A4 and from
32 to 41 on Lite (threshold 180). Replaying held starts gave the same
exceptions as pairing, one retap and one screen/Home scan.

All 80 SPARC simulations matched the model. An injected 800-count drop
on the last two calibration scans left the estimate intact. Extending
it to three scans put two lows in one bank and produced false presses
after the drop ended. This stress case gives a failure mode, with no
evidence for its frequency on hardware. Keep the release baseline while
testing real gestures and recovery after a held start.

## 62. Does second-lowest calibration survive real starts?

Yes on the marked A4 over USB. The [live experiment](docs/experiments/startup.md#62-test-second-lowest-calibration-with-real-touches)
used the same estimator as experiment 61 with no injected signal.
Reset to first report took **922.32 ms median, 922.71 ms p95** over
[30 clear starts](examples/starts-second-idle-a4.log.gz), including
272.38 ms median upload. The earlier eight-sample mean took 922.68 ms
median on this A4.

All 3,905 idle reports were clear. The largest screen peak was 41 counts
against the threshold of 180. The lift search closed at scan 1,041.
GPIO9 stayed quiet for the next 120.22 seconds and the heartbeat
advanced through scan 7,595.

[Two rounds](examples/first-taps-second-touch-a4.log.gz) of center,
left, right and bottom taps gave eight continuous contacts with eight
releases, no Home events and no cancellations. The gentle center taps
arrived 3.67 and 3.23 seconds after readiness. Neither tested the
calibration boundary.

| Held through reset | Correction after lift | Channels | Continuous overlap |
|---|---:|---|---:|
| [Home](examples/starts-second-home-a4.log.gz) | Scan 226 | 140 | 266 scans |
| [Screen center](examples/starts-second-center-a4.log.gz) | Scan 222 | 62, 67 | 261 scans |

Both starts stayed clear until the requested retouch. Lifting the first
finger left the other contact active with the same ID until release.
These were single trials per region on one A4. The Lite, rapid retaps
after lift and extended idle stability still need checking. The release
continues to average 32 samples per bank.

## 63. Does second-lowest calibration preserve quick retaps?

All ten retaps registered once, but **one subsequent hold split** on the
marked A4. The [experiment](docs/experiments/startup.md#63-retap-after-second-lowest-calibration)
used the same controller image as experiment 62. The [idle reference and
30 resets](examples/second-idle-a4.log.gz) yielded 3,905 clear scans.
The highest screen peak was 39 against a threshold of 180.

| [Center retaps](examples/second-retaps-a4.log.gz) | Clear scans before return | Clean trials |
|---|---:|---:|
| Immediate | 6–8 | 6/6 |
| After a long hold | 109–112 | 4/4 |

Each retap gave one continuous response within the reference contact.
No points came early and Home stayed clear. Trial two lasted one scan.
Trial six registered on three of four reference scans, starting one
scan late. Gaps shorter than six scans remain untested in this run.

### The next hold exposed an incomplete correction

Before each reset the recorder waits for 16 consecutive contact scans
on the two center rows. Eight holds had a screen point on every scan.
Hold six missed the first scan. **Hold five** produced only seven points
in two runs. The reference peak stayed between 363 and 538, while the
controller first reported at scan 259. Its screen peaks went 189, 185,
169, 180 across scans 259–262, dropping below threshold for one scan.

The controller was still using trial four's correction. At scan 129 it
corrected channels 63 and 77. Channel 67 had started 604 counts high in
both banks. Its differences on scans 125–129 were −623, −645, −647,
−624 and −582. Their span of 65 narrowly exceeded the 64-count stability
limit. The retap on scan 130 closed the one-scan opportunity to add
channels, leaving 67 biased for the following hold.

Both earlier eight-sample mean runs had continuous points through all
ten holds each. The gestures differed, so this comparison cannot isolate
the baseline method. The probe samples points before ID assignment and
cannot establish whether a reader would act twice. Check the following
hold when evaluating changes to lift recovery. The release is unchanged.

## 64. Can nearby electrodes help recover a split hold?

**The split disappeared in replay.** In [trial four](examples/second-retaps-a4.log.gz)
the original rule corrected 63 and 77 at scan 129. Both border 67, which
missed the stability limit by one count. Letting it join added 518 counts
starting at scan 130. The following hold went from two runs covering 7/16
scans to one covering 16/16. Its lowest projected peak was 277 against a
threshold of 180. The next hold still started one scan late (143).

The [offline comparison](docs/experiments/startup.md#64-replay-lift-recovery)
kept each recording's calibration. The global rule widens the five-scan
stability limit everywhere. The local rule widens it only for a screen
electrode next to two that already qualify at 64 on the decision scan.

| Limit | Starts with changed decision timing | Starts with changed final shifts | Screen scans gained / lost |
|---|---:|---:|---:|
| Global or local 65 | 0 | 2 | 9 / 0 |
| Global 80 | 6 | 11 | 9 / 1 |
| Global 96 | 12 | 18 | 9 / 1 |
| Global 128 | 17 | 23 | 9 / 1 |
| Local 80 | 0 | 6 | 9 / 0 |
| Local 96 or 128 | 0 | 7 | 9 / 0 |

All variants improved complete holds from 57/59 to 58/59. The retap
score stayed at 63/65, hiding a regression. At global 96, trial seven
corrected one scan earlier (687 instead of 688). The last tap scan
at 797 fell from 195 to 159. Every local variant retained it.

- The same two retaps failed throughout. [Lite trial eight](examples/six-window.log.gz)
  missed the tap and [A4 trial ten](examples/short-retaps-a4.log.gz)
  had early points. Trial nine of that A4 run had no distinct return
  in the recorded rows and was excluded from the tap score.
- Home activity never changed. All rules missed the screen under Home
  on [scan 566](examples/combined-touch.log.gz), the only disagreement
  with the reference in 4,834 overlap scans. Across 217 idle starts
  (27,335 scans), the largest absolute recorded difference was 36.
  Neither contact nor correction can start at that level.

**Keep the firmware unchanged.** The recordings cover two screen rows
and sometimes Home. They cannot establish full-panel behavior or finger
IDs. A [synthetic test](tests/test_lift_replay.py) shows a remaining risk.
If two neighbors stay at −500 while a third alternates between −500 and
−420 for five scans and then returns to zero, local 96 gives it a false
356-count contact. Test how to reject that rebound before adopting a
wider limit. These traces do not establish an optimal cutoff.

## 65. Can a second check reject a rebound?

**A delayed check recovered the split hold. It needed a second signal
to reject a later rebound.** The [replay](docs/experiments/startup.md#65-retry-after-a-retap)
changed the correction in one of 71 recorded starts. It preserved every
previously active screen scan, every initial recovery decision and all
Home activity. The same 63/65 retaps passed and the existing screen miss
under Home at scan 566 remained.

In [A4 trial four](examples/second-retaps-a4.log.gz), channel 77 already
reported the retap at scan 130. The model left the tap alone. After
release, channel 67 failed the first stability check but passed on scans
135–139. The model kept the smaller of the two proposed corrections,
518 counts. On the first scan of the following hold, 77 reached 56.
Applying the correction to 67 raised the screen peak from 56 to 277.

To simulate a late rebound, we replaced 67's difference with zero on
scans 140–250, leaving the other recorded channels alone. The last
column counts consecutive false scans in this single injected interval.
The hold counts use the unmodified recordings.

| Minimum corrected neighbor reading | Split hold recovered | Complete holds | False scans during rebound |
|---|---:|---:|---:|
| No check | 16/16 | 58/59 | 111/111 |
| 0 or 32 | 16/16 | 58/59 | 0/111 |
| 64 | 15/16 | 57/59 | 0/111 |
| 180 | 7/16 | 57/59 | 0/111 |

The [synthetic tests](tests/test_lift_rebound.py) also reject the
immediate rebound from experiment 64. **A correlated rise can still
produce a false contact.** A confirmed 356-count correction on a
channel returning to zero passes the 32-count check if one neighbor
also reaches 32. The two recorded rows give us only one example where
the retry applied. Check correlated changes and weak touches on
independent recordings before choosing a threshold. Firmware is unchanged.

The 15/16 hold after trial five has a different cause. Channel 67
already had a 429-count correction. At scan 257 its difference was
−286, giving 143 against a threshold of 180. The untouched reference
gave 232. Retrying a missing channel cannot recover that first scan.

## 66. Can two neighbors distinguish a light touch from a rebound?

**Keep the retry offline.** In this [simulation](docs/experiments/startup.md#66-test-neighbor-support),
the strongest neighbor reached −78 on an untouched panel and fell to
−87 during a light hold. No fixed minimum on that reading separates
all the cases. Subtracting the background separated the two ranges by
13 counts (−89 to −76), but a local rise could still pass the check.

We applied the remaining calibration errors from [A4 trial four](examples/second-retaps-a4.log.gz)
to independent full-screen recordings. We counted how often each rule
would allow the extra correction on one electrode. Acceptance helps on
a light hold and creates a false point on a simulated idle rebound.
Other electrodes can still detect a real touch.

| Input | Cases | One neighbor | Both | One after median subtraction | Both after subtraction |
|---|---:|---:|---:|---:|---:|
| Light holds | 1,064 | 798 | 498 | 798 | 404 |
| Idle rebound alone | 4,896 | 0 | 0 | 0 | 0 |
| Screen-wide +128 | 4,896 | 2,395 | 2,395 | 0 | 0 |
| First neighbor +128 | 4,896 | 2,392 | 0 | 520 | 0 |
| Second neighbor +128 | 4,896 | 1,354 | 0 | 18 | 0 |
| Both neighbors +128 | 4,896 | 2,395 | 2,395 | 535 | 535 |

The [A4](examples/common-touch.log.gz) and [Lite](examples/local-touch.log.gz)
light holds both peaked at 72. With the two neighbors above and left
of 72, neither reached the 32-count cutoff in any of the 266 cases.
The other three orientations passed every time under the one-neighbor
rule. Requiring the weaker neighbor to reach −64 rejected more real
samples, even though the original split hold would pass that check.

The [A4](examples/common-idle.log.gz) and two Lite recordings
([first](examples/two-finger-idle.log.gz), [repeat](examples/local-idle.log.gz))
supplied 612 idle samples. All four rules rejected every injected
64-count rise. The 128-count rises were deliberate stress tests.
The counts reuse samples across rotations and both banks and cannot
predict how often a reader would see a false touch.

Next, record the whole neighborhood during held starts and gentle
retaps. Check whether the remaining neighbors distinguish a real touch
from a local disturbance across placements. Firmware is unchanged.

## 67. What do the eight neighbors see after a retap?

**All eight neighbors can be quiet on the last scan of a real hold.**
In the first [higher placement](examples/neighborhood-touch-a4-higher.log.gz),
the marked A4 reported all 132 reference scans. On 14 of them only
channel 72 crossed 180 in the four recorded rows, and only with its
567-count correction. On 13 of those scans, an originally corrected
neighbor reached 32 and at least two of the eight neighbors reached 32.
Both checks failed on the final scan.

At scan 479 the reference peak was 209, the controller peak was 196
and the highest neighbor reading was 10. The next scan was clear
(9 reference, 5 controller). A rule requiring
support on every scan would have stopped accepting 72 one scan early.
This example tests an ordinary correction. We did not apply a retry
or measure what the reader would do after tracking.

### Where the recorder could see the finger

The [four-row probe](docs/experiments/startup.md#67-record-the-neighborhood-after-a-retap)
saved channels 50–89 and Home, covering a horizontal band across the
middle of the display. Only the inner two rows give us neighbors both
above and below. We excluded incomplete neighborhoods from the support
comparison. Neither recording showed a Home flag.

| Marked A4 | Clean retaps | Holds matching the reference throughout | Complete neighborhoods |
|---|---:|---:|---:|
| [First placement](examples/neighborhood-touch-a4.log.gz) | 5/6 | 3/6 | 1/6 |
| [Higher placement](examples/neighborhood-touch-a4-higher.log.gz) | 5/6 | 3/6 | 2/6 |

- First placement, trial four was a missed retap. After five clear
  scans the return lasted from 140 through 143. The reference reached
  524 but the controller peaked at 136. Recovery committed at 149.
- Higher placement, trial six registered the tap and reported one more
  point beyond the four-row interval. During the following hold, the
  controller reported 78 points while the four-row peak never reached
  180. The reference can miss touches outside its band.
- Every gentle hold produced screen points. The strict score also
  rejects gaps shared by the controller and reference, as in trial
  three of the first placement. For more complete neighborhoods,
  center the recorded rows on the measured touch before the next reset.

### Capture checks

At 100 kHz the four-row read fell seven scans behind at scan 27 and
the recorder stopped. At 200 kHz for frame reads only, the maximum
lag across the four completed logs was five scans. Uploads stayed
at 100 kHz. The [first idle run](examples/neighborhood-idle-a4-edge.log.gz)
showed five points moving up the left edge during reset 25. Contact
was possible. On the [repeat](examples/neighborhood-idle-a4.log.gz)
all 30 resets passed and all 3,905 scans were clear. The highest
screen peak was 39. The controller image is unchanged.

## 68. Can the recorder follow a held touch?

**All six starting touches had complete neighborhoods** on the marked
A4, up from 3/12 with fixed rows in experiment 67. The [recorder](docs/experiments/startup.md#68-follow-the-starting-touch)
used the reported height to select four rows for each round. All six
retaps registered once after 8–9 clear scans. All 24 reference tap scans
had screen points. Neither recording showed Home activity.

| [Gesture run](examples/follow-touch-a4.log.gz) | Channels | Startup peak channel | Gentle hold points / reference scans |
|---|---|---:|---:|
| Middle, same spot | 40–79 | 62 | 158/158 |
| Upper, left | 80–119 | 92 | 166/166 |
| Lower, right | 20–59 | 46 | 171/171 |
| Middle, same spot | 40–79 | 52 | 170/170 |
| Upper, left | 70–109 | 92 | 170/171 |
| Lower, right | 20–59 | 42 | 175/175 |

Five holds matched throughout. Round five ended one scan early. At
scan 466 the four-row reference peaked at 195 and the controller at
166, below the 180 threshold.

### Support can be absent at onset

In round one, channel 62 needed its 503-count correction to be the
only active electrode in the four rows on 144 hold scans. On 143 of
them, an initially corrected neighbor reached 32 and at least two of
the eight neighbors reached 32. **Both checks failed on the first scan.**
At scan 320 the reference reached 291, the controller reported 247
and the strongest neighbor read 30. Both checks passed at 321.

Experiment 67 showed this at lift. Checking only at onset would still
delay acceptance of this electrode by one scan. The other five holds
had no scans meeting the sole-electrode criterion. These are comparisons
on an ordinary correction before tracking. The controller program
remains unchanged.

### Recorder checks

The [idle sweep](examples/follow-idle-a4.log.gz) covered all 11 positions.
All 1,408 scans were clear. The maximum lag was four scans in both logs.

An earlier attempt stalled waiting for release. With channels 40–79,
the read of 56 and 57 began at page offset `0x7C` on even scans.
Channel 57 alternated between a clear reading and an apparent contact
relative to the untouched baseline. The controller had already released.
The bridge now starts one word earlier and discards that word, so the
last transfer on the page starts at `0x78`. Both middle rounds then
showed clear releases on both scan parities. The logs above contain
the completed repeat. The underlying bus behavior remains unconfirmed.

## 69. Can five clear scans be enough for a retap?

Yes for the [miss in experiment 67](examples/neighborhood-touch-a4.log.gz),
but acting on that evidence alone can create a false touch. Keep the
controller unchanged.

In trial four the finger lifted for scans 135–139. Only two recorded
electrodes reached a drop of 180 counts during that gap.

| Channel | 135 | 136 | 137 | 138 | 139 | Span, last four |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 52 | −628 | −698 | −700 | −708 | −685 | 23 |
| 57 | −156 | −189 | −189 | −197 | −181 | 16 |

Channel 52 spans 80 counts over five scans, above the limit of 64.
Channel 57 starts too shallow. Both neighbors qualify on the last four
scans. Applying shifts of 621 and 117 after scan 139 brings the tap
peaks on scans 140–143 from 106, 133, 136 and 118 to 501, 525, 517 and
498. The controller originally corrected at scan 149, after the tap.

The [offline comparison](docs/experiments/startup.md#69-replay-the-five-scan-gap)
covered 47,790 scans from 89 starts. The settling rules allow a shallower
first sample on neighboring electrodes. Changes count individual active
screen scans relative to the five-scan replay, including later holds.

| Rule | Clean retaps | Gained | Lost | Split hold recovered | Simulated rebound peak |
| --- | ---: | ---: | ---: | ---: | ---: |
| Five stable scans | 77/83 | 0 | 0 | 7/16 | 29 |
| Four stable scans | 78/83 | 15 | 1 | 16/16 | 621 |
| Settling +0 | 78/83 | 9 | 0 | 12/16 | 621 |
| Settling +64 | 78/83 | 15 | 0 | 16/16 | 621 |

Four scans lose the end of [trial seven](examples/second-retaps-a4.log.gz)
at scan 797 (195 → 159, below 180). Settling +64 keeps that scan and
recovers all nine missing scans of the hold after trial four, two other
onsets and the four-scan retap. All six experiment 68 retaps retain
their original projected peaks. No extra activity fell outside a
reference contact and Home activity never changed in the recordings.
Five retaps still fail the replay score. Missing rows can hide a real
correction, so these scores describe the recorded channels only.

For the last column, replace the retap with a copy of scan 139 and let
only channel 52 return to zero. Every faster rule reports a touch on
that electrode. This simulation shows a failure mode. It gives no
estimate of how often the panel does this. Next, test whether the return
itself can confirm a provisional correction without dropping weak
touches at either end of a hold.

## 70. Can the return confirm an early correction?

**A check on four electrodes recovered the missed retap and the split
hold, but its margin was only six counts.** Keep this in replay. A
wider disturbance still fooled it.

The [comparison](docs/experiments/startup.md#70-confirm-a-provisional-correction)
reused all 89 starts from experiment 69. Every candidate kept the ordinary
reports and only added points on quiet scans. All five recovered scans
140–143 of the [missed tap](examples/neighborhood-touch-a4.log.gz)
and all 16 scans of the [following hold](examples/second-retaps-a4.log.gz)
that previously split. Clean retaps rose from 77 to 78 of 83. Home
stayed unchanged. None of the additions fell outside reference contacts.

To test a false return, let channels 67 and 77 rise partway back to
their startup values (−128 each) over the 111 clear scans before that
hold. Keep the recorded background, then add 64 counts to one or two
more neighbors. The last three columns count active scans in these
simulations.

| Check | Added scans in recordings | Pair alone | Also raise 62 | Also raise 62 and 72 |
|---|---:|---:|---:|---:|
| Five stable scans | 0 | 0 | 0 | 0 |
| Pair | 15 | 111 | 111 | 111 |
| Away from baseline | 15 | 111 | 111 | 111 |
| Positive neighbor | 13 | 0 | 0 | 0 |
| Third electrode | 15 | 1 | 111 | 111 |
| Fourth electrode | 15 | 0 | 0 | 111 |

- Every check rejected the isolated rebound from experiment 69.
  Returning both 52 and 57 to zero fooled Pair. Setting them to −128
  and +64 fooled Positive too. Positive also missed the extra onsets
  in trials five and six of experiment 63.
- Third accepted the partial pair on scan 250, immediately before
  the next hold. Channel 62 rose 39.5 counts above the median change.
  On the missed tap's first scan its rise was only 38.5. Raising that
  threshold enough to reject the former would lose the latter.
- Fourth also needed 56, which rose 37.5 counts on the first scan.
  [Reducing that reading by six](tests/test_retap_confirm.py) delayed
  the tap by one scan. The projected peak fell from 501 to 106.

These are sensitivity tests on recorded rows. They give no frequency
for correlated rebounds on a reader. Next, check whether the signals
**start rising together**. In the partial-pair simulation the first
two electrodes had already been high for 110 scans when 62 rose.

## 71. Can timing separate a returning finger from a rebound?

**Timing rejected a delayed rise, but a simultaneous disturbance still
looked like a finger.** Keep the existing firmware. The
[offline replay](docs/experiments/startup.md#71-time-the-returning-signal)
reused 89 starts and 47,790 recorded scans. It tested extra reports only
where the ordinary rule was quiet.

On the first scan of the [missed tap](examples/neighborhood-touch-a4.log.gz),
52 and 57 rose by 567.5 and 289.5 counts after subtracting the median
change. The next two rises were only 38.5 and 37.5. Requiring both to
reach 32 made the decision depend on a single weak sample. Reducing
56 by six counts now lost the entire tap. The next scan had no fresh
rise large enough to qualify.

| Check | Clean retaps | Added scans | Missed tap recovered | Same tap with 56 reduced | Split hold recovered |
|---|---:|---:|---:|---:|---:|
| Five stable scans | 77/83 | 0 | 0/4 | 0/4 | 7/16 |
| Every scan | 78/83 | 4 | 1/4 | 1/4 | 8/16 |
| Third at onset | 78/83 | 15 | 4/4 | 4/4 | 16/16 |
| Fourth at onset | 78/83 | 15 | 4/4 | 0/4 | 16/16 |
| Strong third at onset | 77/83 | 11 | 0/4 | 0/4 | 16/16 |
| Sustained support | 78/83 | 15 | 4/4 | 4/4 | 16/16 |

A single scan can pass the clean retap score. The duration columns
show what that score misses. No rule removed ordinary reports, changed
Home or added activity outside a recorded reference contact.

### When the disturbance arrives

In the [111 clear scans before the split hold](examples/second-retaps-a4.log.gz),
we simulated a partial rebound on 67 and 77 and a 64-count rise on
62 and 72. These are variations of one recording.

- **Delayed neighbors.** All rules rejected every delay from one to
  110 scans, including the late rise that fooled experiment 70.
- **Simultaneous onset.** Moving all four changes together to each
  of the 111 scans fooled the strong check 60 times and every other
  candidate 111 times. These counts score only the onset.
- **Brief neighbor rise.** With the pair elevated throughout and the
  extra rise lasting one scan, Third and Fourth stayed active for all
  111 scans. Rechecking support limited that to one false scan.
  Sustained support still failed all 111 scans if the extra rise lasted.

We have no estimate of how often these disturbances occur on a reader.
Before choosing another cutoff, look for simultaneous local rises in
untouched recordings and compare them with the four measured onsets
that supplied the 15 extra scans.

## 72. How often do nearby electrodes rise together at idle?

**No adjacent pair rose by 32 counts after subtracting the median
change in the recorded rows.** Before subtraction, 263 of 36,302
transitions crossed that mark. The strongest remaining rise shared
by a pair was 11 counts. The [offline measurement](docs/experiments/startup.md#72-measure-local-rises-at-idle)
used 314 untouched starts, including reference starts, with no
injected signals.

| Recording | Transitions | Transitions with raw pair ≥32 | Largest local rise | Largest shared rise |
|---|---:|---:|---:|---:|
| Lite, two rows | 19,420 | 36 | 20.5 | 9 |
| A4, two rows | 11,622 | 168 | 20 | 8 |
| A4, four rows | 5,260 | 59 | 16 | 11 |

Count each transition once if both readings in any adjacent pair
rose by at least 32. The last two columns are counts above the median
change. The shared rise is the smaller rise of the two electrodes.

We kept the [possible edge contact](examples/neighborhood-idle-a4-edge.log.gz)
separate. Three transitions had a local pair at 32 or more. One also
had two rises of at least 64 and another neighbor at 32. That run
included five screen points. We cannot tell what caused them.

### Between lift and retap

Across 83 retaps, **all 16 transitions with a local pair reaching
32 came immediately before the reference tap**. Five met the three-electrode
rise check. The returning finger may already have been approaching.
The other 2,808 transitions in those gaps had a maximum shared rise
of 20. In the 24 reference-clear scans after each tap the maximum was
15 over 1,909 transitions. Four windows still had a controller report
on the first scan. These windows are separate from untouched starts.

### What the four recovered onsets looked like

These onsets accounted for the 15 extra scans in experiment 71. Each
row shows the strongest qualifying peak and its partner. The last
column is the largest rise among the other recorded neighbors.

| Trial | Scan | Pair | Smaller rise | Other rise |
|---|---:|---|---:|---:|
| [Second-lowest](examples/second-retaps-a4.log.gz) 4 | 251 | 67, 77 | 146.5 | 191.5 |
| Second-lowest 5 | 257 | 67, 62 | 137 | 137 |
| Second-lowest 6 | 130 | 77, 67 | 222 | 109 |
| [Five-scan gap](examples/neighborhood-touch-a4.log.gz) 4 | 140 | 52, 57 | 289.5 | 38.5 |

**Only five of eight neighbors were recorded at each of these peaks.**
The idle strips also have blind spots. Only 107,100 of 831,240
electrode positions across the transitions had all their physical
neighbors in view. The recordings show no comparable idle event in
the observed rows. They cannot rule out a correlated rebound after a
held start or establish a full-panel false-touch rate. Firmware is unchanged.

## 73. Can missing neighbors make a real tap disappear in replay?

**Yes. One replay lost all five scans of a tap the marked A4 reported.**
The four earlier misses from experiment 72 also appear in the controller
logs, so this finding does not explain those misses.

The [comparison](docs/experiments/startup.md#73-hide-one-row-of-neighbors)
used nine starts with all eight physical neighbors recorded around the
starting electrode. Hiding either adjacent row left five neighbors.
We first kept the corrections logged by the A4, then recalculated them
using only the visible electrodes. Three of the 18 masks changed screen
activity.

| Trial and gesture | Hidden channels | Recorded active scans | Keep logged corrections | Recalculate |
|---|---|---:|---:|---:|
| [Fixed strip](examples/neighborhood-touch-a4.log.gz), first hold after a tap | 50–59 | 174 | 0 | 0 |
| [Centered strip](examples/follow-touch-a4.log.gz), trial 3 hold | 30–39 | 171 | 165 | 165 |
| Centered strip, trial 4 tap | 60–69 | 5 | 5 | 0 |

- The first two masks hid the strongest part of the later hold. Trial
  3 first crossed threshold five scans late.
- In trial 4 the A4 corrected 52 and 62 at scan 134. Keeping the
  correction on 52 preserved the tap at scans 137–141 even with 62
  hidden. Recalculating without 62 delayed correction until scan 149.
  The tap peaked at 127 in that replay, below the threshold of 180.
- Trial 5 lost supporting evidence despite retaining all four tap
  scans. Hiding 80–89 dropped the second strongest neighbor rise from
  168 to 6. The median change stayed at 3.

At the reference onsets, hiding a row moved the median change by at
most 3.5 counts for taps and 1 for holds. Keeping only two adjacent
rows raised those maxima to 8.5 and 4. Recomputing the median alone
never changed the rise check. Both widths produced the same three
losses above. The masks reuse the same gestures.

### What this means for the earlier misses

At [trial 4 scan 251, trial 5 scan 257 and trial 6 scan 130](examples/second-retaps-a4.log.gz),
the ordinary replay and the A4's full-screen peak agreed at 56, 143
and 172 respectively. Both gave 106 on the [five-scan-gap retap](examples/neighborhood-touch-a4.log.gz)
at scan 140. All four were below threshold. Those are real missed
scans, but we still lack three neighbors at each location to check
the proposed fix. Keep the firmware unchanged and capture a short
retap with the complete neighborhood in view.

## 74. What if a centered retap returns sooner?

**In replay, the rebound check can reject a returning finger even
when all eight neighbors are visible.** We shortened the clear gaps
in [six marked A4 retaps](examples/follow-touch-a4.log.gz) from
experiment 68. Only the first row uses the original timing. The other
rows reuse the same readings at simulated times.

| Clear scans | Trials | Five | Pair | Away | Sustained |
|---|---:|---:|---:|---:|---:|
| 8 or 9, recorded | 6 | 24/24 | 24/24 | 24/24 | 24/24 |
| 6 or 7, simulated | 6 | 24/24 | 24/24 | 24/24 | 24/24 |
| 5, simulated | 3 | 4/11 | 11/11 | 5/11 | 4/11 |
| 4, simulated | 3 | 1/13 | 1/13 | 1/13 | 1/13 |

The table counts active scans within the reference tap. No replay
added screen points outside that interval. The original A4 reports
covered all 24 scans. All six starting peaks and every returning
reference peak had eight neighbors in view. The strongest electrode
changed from 92 to 82 in trial five and from 42 to 46 in trial six.

### Where the five-scan returns went

The ordinary rule kept trial two. In trials one and five the
[Pair check](#70-can-the-return-confirm-an-early-correction) recovered
all seven remaining scans. Away requires both electrodes to be more
than 64 counts from the background before correction. It rejected
both onsets. [Sustained](#71-can-timing-separate-a-returning-finger-from-a-rebound)
then had no confirmed onset to carry forward. Dropping the check
would reopen the false-touch case where two electrodes return to zero.

This [timing experiment](docs/experiments/startup.md#74-shorten-centered-retaps)
cannot reproduce how the panel settles during a faster physical lift.
The five-scan and four-scan groups also use different gestures. Use
the centered recorder to check a real short return before changing
the firmware.

## 75. What did the A4 report on real short retaps?

**The marked A4 reported six of eight retaps.** It missed one after
five clear scans and one after four. The [gesture recording](examples/centered-retaps-a4.log.gz)
covered all eight neighbors at every starting and returning peak.
The ordinary replay agreed with the controller on every screen
threshold decision across the eight held starts.

| Clear scans | Taps reported | Controller and Five | Pair | Away | Sustained |
|---|---:|---:|---:|---:|---:|
| 6 | 1/1 | 3/3 | 3/3 | 3/3 | 3/3 |
| 5 | 5/6 | 17/21 | 20/21 | 18/21 | 18/21 |
| 4 | 0/1 | 0/4 | 0/4 | 0/4 | 0/4 |

The last four columns count active scans within the untouched
reference's tap interval. Only the controller column includes device
reports. No screen points fell outside those intervals, and the A4
reported no Home presses. These are eight gestures on one reader.

### Three different losses

- **Trial 4, missed tap.** The peak moved from electrode 52 to 62.
  Scans 130–132 reached 441, 436 and 444 against the untouched reference.
  The controller saw 173, 173 and 176, all below 180. It corrected at
  scan 138. Pair proposed shifts of 328 on 52 and 195 on 57 after scan
  129, bringing the three peaks to 254, 277 and 307 in replay.
- **Trial 6, early release.** The controller reported three of four
  scans. The last reached 245 against the reference and 51 on the
  controller. Every replay rule also dropped that scan.
- **Trial 8, missed tap.** The finger returned after only four clear
  scans. The five-scan check had no opportunity to correct before
  the return. The controller peaked at 177 and corrected at scan 137,
  after the tap ended at 132.

In trial 4 the [rebound check](#70-can-the-return-confirm-an-early-correction)
accepted the onset, then dropped the rest. Before correction, channel
52 was 99, 53.5 and 47 counts from the background. Only the first
cleared the 64-count requirement. This is a physical example of the
tradeoff seen in [simulation](#74-what-if-a-centered-retap-returns-sooner).
Simply removing that check still admits false rebounds. Keep the
firmware unchanged.

The [idle sweep](examples/centered-idle-a4.log.gz) passed all 11
positions with 1,408 clear scans. Maximum recorder lag was four scans
in each log. See the [replay procedure](docs/experiments/startup.md#75-measure-centered-retaps).

## 76. Can we relax the rebound check after a tap starts?

**All three alternatives restored the last two scans of the marked
A4's tap. All three could also keep reporting a touch after lift.**
Keep the firmware unchanged.

In [trial 4](examples/centered-retaps-a4.log.gz), Sustained gave peaks
of 254, 173 and 176 against a threshold of 180. Relaxing the distance
check after onset gave 254, 277 and 307. Even the variant requiring
a positive reading on an additional unshifted electrode passed. On
the last two scans, channel 62 was 170.5 and 150 counts above the
background.

Those were the only two additional active scans relative to Sustained
in the [offline comparison](docs/experiments/startup.md#76-separate-onset-and-continuation)
of 97 starts and 48,892 scans. All four rules scored 85/91 clean retaps.
A single scan already counted as a tap. All kept the 16/16 split hold,
the weakened retap and the weak onset and lift. None added points
outside recorded reference contacts. Trial 6 still ended one scan early.
Trial 8 still had only four clear scans, too few to propose a correction.

### What happens when the evidence fades?

The table counts **simulated active scans** during a quiet interval.
The first two rows begin with a false onset. The last three keep
trial 4 through the real tap and change only the samples after lift.

| Disturbance | Scans tested | Sustained | Onset only | One | Witness |
|---|---:|---:|---:|---:|---:|
| Peak returns to zero after a false onset | 111 | 1 | 111 | 111 | 1 |
| Same, with a positive neighbor | 111 | 1 | 111 | 111 | 111 |
| Both electrodes return to zero after lift | 24 | 0 | 1 | 0 | 0 |
| One returns to zero, one stays at −128 | 24 | 0 | 1 | 1 | 0 |
| Same, with a positive neighbor | 24 | 0 | 24 | 24 | 24 |

Witness rejected the simpler rebounds. A nearby reading of +96
satisfied its extra check and extended the false report throughout
both test windows. The ordinary five-scan replay stayed clear in
all five cases. These injections test a failure mode. They do not
establish how often such signals occur on a reader.

Changing continuation left the earlier onset problem intact. All
four rules rejected all 110 delayed disturbances and accepted all
111 simultaneous onsets in the experiment 71 sweep.

## 77. Does one scan deliver a complete tap?

**One active scan sufficed if the host read it.** The next clear
completed the tap. Losing the first read erased the one-scan tap.
The three-scan tap still had two chances to reach the host.

The [offline check](docs/experiments/multi-touch.md#77-compare-one-scan-and-three-scan-taps)
uses the Python controller model and synthetic interrupt times. Each
cell counts complete press–release pairs out of 64 attempts.

| Host behavior | One scan | Three scans |
|---|---:|---:|
| Read every pulse | 64 | 64 |
| Recover a missing release pulse after 30 ms | 64 | 64 |
| Ignore the first press pulse | 0 | 64 |

With the first pulse skipped, 64 clears arrived while idle. None
counted as releases. The timeout helps only after a press has armed
it. A separate host check fed the simulated bursts to Biblionaut's
A4 input driver at `0aea389b`. It emitted the same counts of touch and
lift events, including when the first read returned an I²C error
instead of skipping the pulse.

These are simulated inputs. They establish the effect of a lost
read, without measuring how often the reader misses a pulse under
load. [Experiment 78](#78-does-the-marked-a4-deliver-one-scan-taps) repeats the three runs on hardware.

A false onset lasting just one scan can also reach the reader.
Keep the [post-lift safeguards](#76-can-we-relax-the-rebound-check-after-a-tap-starts)
and the controller program unchanged. Extending an ambiguous contact
would give false touches the same extra chances as real ones.

## 78. Does the marked A4 deliver one-scan taps?

**Yes, when the ESP32 reads the first report.** All 64 one-scan taps
and all 64 three-scan taps produced a press and a release. Suppressing
the release interrupt made no difference to the count. Skipping the
first press interrupt lost every one-scan tap.

| Marked A4 recording | One scan | Three scans | IRQ reads | Timeout reads |
|---|---:|---:|---:|---:|
| [Normal](examples/delivery-taps-a4.log.gz) | 64/64 | 64/64 | 384 | 0 |
| [No release pulse](examples/delivery-taps-missing-a4.log.gz) | 64/64 | 64/64 | 256 | 128 |
| [First press skipped](examples/delivery-taps-skip-a4.log.gz) | 0/64 | 64/64 | 256 | 0 |

The controller processed synthetic grids on the marked A4. The ESP32
read real 24-byte reports at 100 kHz. Every read succeeded on its first
attempt. The [offline model](#77-does-one-scan-deliver-a-complete-tap)
matched all 896 reads. Replaying the captured reports through Biblionaut's
A4 input driver at `0aea389b` gave the same counts of touch and lift
events. The 64 clears without a press produced no input events.

### Timing on the marked A4

In the normal run, the ESP32 finished reading within 2.542 ms of
the interrupt. From the first press interrupt to the clear interrupt,
the median was 17.865 ms for one scan and 54.532 ms for three. The
shortest intervals from completion of the first read to the clear
interrupt were 15.321 ms and 51.985 ms respectively.

With release pulses suppressed, the 30 ms timeout recovered all 128
clears. The interval between completing the last active read and
completing the clear read was 31.617–32.600 ms.

The [RAM probe](docs/experiments/multi-touch.md#78-check-tap-delivery-on-the-marked-a4)
ran without the reader application. These timings cannot tell us how
often a busy reader misses the first report. A single false onset can
already become a tap. Keep the current firmware and test how to reject
false onsets before extending a touch after the initial report.

## 79. Can the size of a neighboring rise rule out a false press?

**The extra check rejected all 111 placements of the original simulated
rebound and kept all 16 additional scans from recorded touches. Stronger
disturbances still caused false presses.** Keep the firmware unchanged.
[One scan can deliver a tap](#78-does-the-marked-a4-deliver-one-scan-taps).

The [offline comparison](docs/experiments/startup.md#79-compare-neighbor-rises-at-onset)
used 97 starts and 48,892 scans. At onset we compared the strongest
other neighbor's rise with the larger rise in the corrected pair.
**Either** accepts a rise of at least a quarter of that size or a pair
member already more than 64 counts above background before correction.
All variants retain the Sustained minimums and release checks.

| Onset check | Clean retaps | Scans added to ordinary recovery | Original simulated onsets accepted |
|---|---:|---:|---:|
| Sustained | 85/91 | 16 | 111/111 |
| Quarter | 84/91 | 12 | 0/111 |
| Either | 85/91 | 16 | 0/111 |
| Half with the same exception | 85/91 | 15 | 0/111 |

Quarter lost the [five-scan-gap tap](examples/neighborhood-touch-a4.log.gz).
At scan 140 the largest pair rise was 567.5 and the next neighbor
rose just 38.5. Channel 57 was 84 above background, so Either kept
all four scans. Half lost the first scan of trial 6 in the
[second-lowest recording](examples/second-retaps-a4.log.gz).
The neighbor rose 109 against a pair rise of 234.

Either matched Sustained on every recorded scan, including the
one-scan centered retap and the full 16-scan hold. It kept the weakened
tap, rejected all 110 delayed disturbances and stayed clear in the
three simulated tails after lift.

### Two ways to fool the check

- **Stronger neighbors.** With 67 and 77 at −128, adding 64 or 96
  counts to both 62 and 72 fooled Either on 0/111 onsets. Adding 128
  fooled it on 46/111 and adding 160 on 111/111. With 67 at −256,
  even 96 extra counts succeeded on 46/111.
- **Positive overshoot.** Replace the five-scan-gap tap with the last
  clear scan. Set 52 to −128 and 57 to +96. Adding 31 to channel 62
  left the peak at 96. Adding 32 triggered the exception and gave a
  corrected peak of 493, well over the 180 threshold.

Ordinary five-scan recovery stayed clear in both simulations. These
are sensitivity tests on recorded strips. They cannot tell us how often
the panel produces such signals.

## 80. Can one more scan confirm an ambiguous tap?

**Waiting selectively kept the centered tap that a blanket delay lost.**
Two real retaps started one scan later. A stronger simulated disturbance
could still appear as a tap on the first scan. Keep the firmware unchanged.

The [offline replay](docs/experiments/startup.md#80-wait-one-scan-on-ambiguous-presses)
used 97 starts and 48,892 scans. Each check only affected provisional
presses. Selective waited when the strongest other neighbor rose less
than half as much as the stronger member of the pair. Growth also
required both members of a waiting pair to rise another 32 counts.

| Check | Clean retaps | Missed entirely | Delayed retaps | Centered trial 4 |
|---|---:|---:|---:|---|
| [Either](#79-can-the-size-of-a-neighboring-rise-rule-out-a-false-press) | 85/91 | 5 | 0 | One scan |
| Wait on every provisional press | 84/91 | 6 | 2 | Missed |
| Selective | 85/91 | 5 | 2 | One scan |
| Growth | 85/91 | 5 | 2 | One scan |

One further trial had activity before the tap under every check.
All 24 scans after each retap were clear, including the three simulated
post-lift variants from experiment 76. The two delays were in
[second-lowest trial 6](examples/second-retaps-a4.log.gz) and the
[five-scan-gap tap](examples/neighborhood-touch-a4.log.gz). Both went
from four active scans to three. Wait also delayed the next holds after
second-lowest trials 4 and 5.

### What fooled the checks?

Each cell counts simulated presses across 109 placements in one quiet
recording. The first three rows use the same starting disturbance on
four electrodes. Ordinary five-scan recovery stayed clear throughout.

| Injected signal | Either | Wait | Selective | Growth |
|---|---:|---:|---:|---:|
| One scan | 109 | 0 | 0 | 0 |
| Two scans, same pair values | 109 | 109 | 109 | 0 |
| Two scans, pair rises another 32 | 109 | 109 | 109 | 52 |
| One scan, stronger neighboring rise | 109 | 0 | 105 | 105 |

The stronger neighbors often qualified for immediate reporting.
When held across all 111 quiet scans, that disturbance kept Selective
and Growth active for all 111. The separate three-electrode overshoot
from experiment 79 also fooled Growth when both members rose again.

Growth had little margin on the real five-scan-gap tap. After subtracting
the median change, electrodes 52 and 57 rose another 45 and 48 counts.
Lowering just the second sample on 52 by 13 counts preserved the tap.
Lowering it by 14 lost the entire tap. These injections cannot estimate
how often a false press occurs on a reader.

## 81. Why did the four-scan retap disappear?

**The finger returned before five scans could establish a correction.
The earlier rebound check would also have rejected the tap.** A
temporary four-scan correction recovered this example with help from
two neighboring electrodes, but also admitted a simulated false press.
Keep the firmware unchanged.

In [centered trial 8](examples/centered-retaps-a4.log.gz), electrodes
52 and 57 stayed low through the four clear scans, 125–128. Their
readings spanned 36 counts each, within the 64-count stability limit.
Four scans would have proposed shifts of +435 and +427. Five-scan
recovery acted at 137, after the entire tap.

| Scan | Untouched reference peak | Controller peak | Four-scan projection |
|---|---:|---:|---:|
| 129 | 542 | 164 | 457 |
| 130 | 545 | 177 | 456 |
| 131 | 532 | 158 | 447 |
| 132 | 512 | 109 | 423 |

At scan 129, the unshifted background was 27. Electrodes 52 and 57
were −69 and +3 relative to it. Only 52 cleared the required distance
of 64. Neighbors 62 and 67 were +61 and +137. Counting both neighbors
let us recover the tap. Raising 52 by just five counts on that first
scan left neither member far enough from background and lost all four
reports.

### What else changed?

The [offline comparison](docs/experiments/startup.md#81-isolate-the-four-scan-gap)
covered 97 starts and 48,892 scans. The last four rules allow an extra
report only for a return starting immediately after the four-scan
decision. Changes are relative to ordinary five-scan recovery.

| Rule | Clean retaps | Added scans | Lost scans | Centered trial 8 |
|---|---:|---:|---:|---:|
| Five stable scans | 83/91 | 0 | 0 | 0/4 |
| Four stable scans | 86/91 | 22 | 1 | 4/4 |
| Both pair members far from background | 85/91 | 5 | 0 | 0/4 |
| One positive neighbor | 85/91 | 7 | 0 | 4/4 |
| Two positive neighbors | 85/91 | 7 | 0 | 4/4 |
| Two strong neighbors | 84/91 | 3 | 0 | 0/4 |

Switching recovery to four scans lost scan 797 of [trial 7](examples/second-retaps-a4.log.gz).
The two-neighbor check preserved ordinary reports and Home. Its only
additions were the three scans in centered trial 4 and four in trial 8.
It still missed the [five-scan-gap tap](examples/neighborhood-touch-a4.log.gz).
On four longer gestures shortened to a four-scan gap in replay it
reported only 3 of 16 tap scans.

### A false press in the same window

Two neighbors rejected the previous overshoots, late disturbances and
post-lift cases. The late disturbances arrived after the opportunity
for an extra report had closed. So we moved a disturbance to the first
scan after the four-scan decision in trial 8.

Starting with the last clear sample, set 52 and 57 to −128. Adding
142 counts to both 62 and 67 produced no report. Adding 143 produced
a peak of 307 against the threshold of 180. A one-scan disturbance
gave one report and a four-scan disturbance gave four. Ordinary
five-scan recovery stayed clear. These injections demonstrate a
failure mode. Its frequency on a real panel remains unknown.

## 82. How large are the first rises after lift?

**No clear sample resembled the simulated false press.** The largest
rise shared by an adjacent pair was 5 counts in 74 clear samples and
38 in the 13 samples just before a return. The [experiment 81 injection](#81-why-did-the-four-scan-retap-disappear)
gave 363. Keep five-scan recovery while we collect better controls.

The [offline measurement](docs/experiments/startup.md#82-measure-the-first-scan-after-a-proposal)
used only the first scan after each four-scan proposal. Of 97 starts,
five had no screen proposal and one proposed two electrodes that were
not physical neighbors. Each of the remaining 91 contributed one scan.

| Reference timing | Scans | Complete coverage | Shared rise | First / second neighbor rise | Projected peak | Two accepted |
|---|---:|---:|---:|---:|---:|---:|
| Clear through the next scan | 74 | 9 | 5 | 15.5 / 12 | 35 | 0 |
| Last clear scan before a return | 13 | 4 | 38 | 31 / 21 | 32 | 0 |
| Start of a return | 4 | 3 | 454 | 340 / 290 | 503 | 2 |
| Before the tap cue, subset of clear | 22 | 0 | 4 | 10 / 5 | 25 | 0 |

Rises and peaks are column maxima and can come from different scans.
Complete coverage means every possible peak in a proposed pair had
all its physical neighbors recorded. The final clear scan may already
include an approaching finger. The 22 long-hold observations before
the tap cue offer a separate timing check, but all had only two rows.

### The reference can also mistake a rebound for a touch

In [centered trial 8](examples/centered-retaps-a4.log.gz), the real
return and the injection both passed the two-neighbor check. The
injection copies the previous clear sample and changes four readings.
Recomputing its peak against the untouched baseline for scan 129
gives **401**, above the 180 threshold. The copied frame's old peak
of 59 describes scan 128.

| Scan 129 | Shared rise | Neighbor rises | Projected peak | Reference peak | Two accepted |
|---|---:|---:|---:|---:|---|
| Recorded retap | 454 | 240 / 138 | 457 | 542 | Yes |
| Injected +142 | 363 | 142 / 142 | 307 | 401 | No |
| Injected +143 | 363 | 143 / 143 | 307 | 401 | Yes |

A disturbance this large would fall outside the reference-clear group
even with no finger present. These recordings cannot establish a
false-press rate. A stronger control would record four rows around a
held finger, then ask for a lift with no retap. Keep a fixed recording
window even if the reference reports another contact.

## 83. Can a lift alone look like a retap?

**No apparent retaps in eight clean repeats on the marked A4.**
The center cleared on every lift and stayed below threshold for the
remaining 203–210 scans, counting the first clear scan. The controller
reported no screen or Home contacts during those held starts. Keep
five-scan recovery. This small sample cannot rule out a rare rebound.

The [idle sweep](examples/lift-control-idle-a4.log.gz) passed all 11
bands, with a maximum of 38 against 180. In both [hold-and-lift runs](docs/experiments/startup.md#83-hold-and-lift-without-retapping),
the untouched reference detected the hold through all 80 scans before
the cue. We recorded another 288 scans regardless of what happened
after the cue. No trial crossed back above threshold after clearing.

| Trials | Bottom-edge reports | Screen reports after lift | Reference peak after lift | Shared rise | Projected peak |
|---|---:|---:|---:|---:|---:|
| [First run](examples/lift-control-a4.log.gz) 1–4 | 0 | 0 | 95 | 5 | 29 |
| First run 5–8 | 99 | 0 | 82 | 7 | 47 |
| [Repeat](examples/lift-control-repeat-a4.log.gz) 1–8 | 0 | 0 | 70 | 6 | 29 |

Each report represents one scan. All 99 preceded the center release,
at x 288–318 and y 838–864. The first report in each affected trial
closed recovery before the lift cue. Incidental contact was possible.
The logged rows around the center did not include those electrodes,
so the cause is uncertain. For the repeat we asked the tester to lay
the reader flat and keep the bottom edge clear. No reports recurred.

The last three columns give independent maxima. The final two use the
first scan after each four-scan proposal in local replay. All 16 had
complete neighbor coverage, including the four where the controller
had already closed recovery. The two-neighbor rule accepted none.
The largest shared rise in the clean repeat was 6 counts, compared
with 363 in the [simulated false press](#82-how-large-are-the-first-rises-after-lift).

## 84. Can an early edge report hide a later tap?

**Yes in replay. One extra screen report during startup cost seven
of twelve detected retaps.** The A4 had calibrated with a finger down.
Normally the controller recognizes the drop when that finger lifts
and restores sensitivity there. A report anywhere on the screen
[ends the search](firmware/recovery.inc) even if the reported contact
lasts only one scan. A tap back at the same spot can then look too weak.

The [ordinary replay](docs/experiments/startup.md#84-replay-an-early-edge-report)
matched the controller on every screen and Home decision across the
14 held starts and every peak during the reference taps. We added one
simulated bottom-row signal at the screen threshold during the starting
hold, leaving all measured samples unchanged.

| Marked A4 recordings | Taps detected, original → simulated | Active tap scans, original → simulated |
|---|---:|---:|
| [Six returns](examples/follow-touch-a4.log.gz) | 6 → 1 | 24 → 1 of 24 |
| [Eight short returns](examples/centered-retaps-a4.log.gz) | 6 → 4 | 20 → 11 of 28 |
| All | 12 → 5 | 44 → 12 of 52 |
| Same strongest electrode, subset | 8 → 2 | 29 → 5 of 30 |

In the first trial, the hold and tap both peaked at electrode 62.
With correction the tap reached 440. Without it the strongest signal
in the four rows reached only 57, below 180. The [two previous misses](#75-what-did-the-a4-report-on-real-short-retaps)
stayed misses. A pulse of 179 left all 14 outcomes unchanged.

The [four starts with bottom-edge reports](#83-can-a-lift-alone-look-like-a-retap)
provide a separate check. Replaying the center rows alone would have
corrected on scans 186, 184, 182 and 183. Adding only the first reported
edge peak in each case reproduced closure on scans 20, 23, 25 and 17.
Those trials had no requested retap.

These are projections on recorded rows. They cannot establish the cause
of the edge reports, how a second finger changes the raw readings, or
how often a reader misses a tap. Keep the firmware unchanged while
testing whether recovery can safely resume after a separate contact.

## 85. Can recovery resume after another contact?

**Pausing recovered all seven lost retaps in replay, but also allowed
a simulated false press.** Keep the existing controller rule. The
[offline candidate](docs/experiments/startup.md#85-pause-recovery-during-contact)
discards its five-scan history on each screen or Home report and keeps
looking for a lift within the original 1,024 scans.

### How much time does the lift need?

Each row uses the same 14 recorded returns with one added bottom-edge
pulse. Without the pulse the [previous experiment](#84-can-an-early-edge-report-hide-a-later-tap)
detected 12 taps over 44 of the 52 reference scans.

| Pulse timing | Current taps | Pause taps | Current active scans | Pause active scans |
|---|---:|---:|---:|---:|
| During hold at scan 17 | 5 | 12 | 12 | 44 |
| 7 scans before tap | 5 | 12 | 12 | 44 |
| 6 scans before tap | 5 | 10 | 12 | 36 |
| 5 scans before tap | 5 | 5 | 12 | 12 |

A pulse five scans before the tap leaves only four intervening scans.
Moving it closer gave no advantage over the current rule. Some later
pulses arrived after correction, when neither rule can undo it.

All 16 [lift controls](#83-can-a-lift-alone-look-like-a-retap) kept
their original reports. Replaying all 99 bottom-edge peaks still let
the pause rule correct the four affected starts on scans 186, 184, 182
and 183. Reconstructing the 30 gestures against untouched calibration
gave no corrections in the recorded rows. The lowest reading was −120.

### A new opportunity for false presses

Across the 97 original starts, the only change in screen activity was
one extra scan inside an actual tap, scan 818 of [trial 10](examples/short-retaps-a4.log.gz).
Home activity was unchanged. In [centered trial 6](examples/centered-retaps-a4.log.gz)
the pause rule applied corrections of 230 and 595 to electrodes 52 and
62 on scan 134, after the tap ended. Neither correction was needed to
detect that tap.

On the quiet scan 136, replacing just electrode 62's reading of −672
with −416 gave a peak of 179. At −415 the corrected peak reached 180,
producing a false press. The current rule stayed at 25 in both cases.
Returning both electrodes to zero produced a peak of 595 with pause.
These are injected disturbances. The recording itself stayed clear.

A separate simulation also produced a false press after an ordinary
contact. Five samples at −244 on two screen electrodes or on Home alone
gave a correction of 180. Returning to zero then triggered that region.
The frequency of such drops on real hardware is unknown.

## 86. Does distance protect recovery from a second touch?

**It protects nearby electrodes and Home, but leaves a distant false
press possible.** Keep the firmware unchanged. The [offline rule](docs/experiments/startup.md#86-exclude-the-area-around-a-contact)
resumes the lift search after screen contact, excluding each active
electrode, its physical neighbors and Home from correction.

| Replay | Current | Pause anywhere | Exclude nearby |
|---|---:|---:|---:|
| Retaps detected after an early bottom pulse | 5/14 | 12/14 | 12/14 |
| Active scans within those taps | 12/52 | 44/52 | 44/52 |
| Centered trial 6, peak after setting electrode 62 to zero | 25 | 595 | 25 |
| Temporary drop near earlier press, then release | Clear | Screen | Clear |
| Temporary drop on Home, then release | Clear | Home | Clear |
| Temporary drop far from earlier press, then release | Clear | Screen | Screen |

The two pause rules matched on every retap at all eight pulse times.
Across the 97 original starts, excluding nearby electrodes matched the
current screen and Home reports. It gave up the extra active scan at
818 in [experiment 85](#85-can-recovery-resume-after-another-contact).
In centered trial 6, electrode 66 had reported the tap. Blocking its
neighbors 52 and 62 prevented the later correction and false press.

### What the extra contact changes

All 16 [lift controls](#83-can-a-lift-alone-look-like-a-retap) preserved
their reports. The four with bottom activity regained the exact center
corrections that the current rule would have made in replay **without**
those edge reports. Across 797 scans after the follow-up opportunity,
the highest measured-row peak with those corrections was 52 against 180.

We then raised a single reading on the first scan after that opportunity
until the corrected peak reached 180. These rises were simulated.

| Trial | Scan | Electrode | Original reading | Correction | Rise needed |
|---|---:|---:|---:|---:|---:|
| 5 | 188 | 57 | −479 | 411 | 248 |
| 6 | 186 | 52 | −528 | 446 | 262 |
| 7 | 184 | 67 | −489 | 411 | 258 |
| 8 | 185 | 67 | −521 | 461 | 240 |

With the bottom reports, both pause rules registered all four injected
presses and the current rule registered none. Omitting just the bottom
reports made the current rule register the same four. Resuming recovery
extends an existing risk to starts where a prior contact would have
closed the search. The recordings do not establish how often a signal
of this size occurs without a finger.

## 87. Can a real bottom tap interfere with a center retap?

**Yes on the A4 Lite.** The controller detected all three matched
control retaps and two of three after a bottom-screen tap. The
[distance rule](#86-does-distance-protect-recovery-from-a-second-touch)
restored the missed retap in offline replay. The reader ran the
existing five-scan recovery program throughout.

All 11 [untouched bands](examples/second-contact-idle-a4lite.log.gz)
passed, with a maximum of 39 against 180. In the [gesture recording](examples/second-contact-a4lite.log.gz),
each bottom tap closed recovery on its first report while the center
finger was still down. No trial reported Home.

| Matched pair | Control and bottom trials | Control scans | After bottom tap | After bottom tap in replay |
|---|---|---:|---:|---:|
| 1 | 1 and 2 | 12/12 | 4/4 | 4/4 |
| 3 | 5 and 6 | 3/3 | 0/5 | 5/5 |
| 4 | 8 and 7 | 4/4 | 4/5 | 4/5 |

Counts are active scans within the reference retap. The replay kept
all three control responses and changed no other screen or Home
reports in these pairs. The two detected retaps after a bottom tap
peaked on a neighbor of the original electrode. The missed one peaked
on the original electrode.

### Trial 6 lost sensitivity at the original spot

Bottom reports occupied scans 197–201. The center cleared at 381.
After 134 clear scans, the retap peaked on electrode 62, the same
one that was strongest at startup.

| Reading by scan | 515 | 516 | 517 | 518 | 519 |
|---|---:|---:|---:|---:|---:|
| Untouched reference | 403 | 417 | 475 | 504 | 461 |
| Controller screen peak | 8 | 7 | 6 | 30 | 35 |
| Proposed replay peak | 320 | 339 | 392 | 426 | 378 |

The replay corrected electrode 62 by 561 counts on scan 385. Omitting
the bottom reports while keeping the same center readings gave the
current rule the same correction and the same five tap peaks.

### Why pair 2 is separate

Trial 4's control retap reached 527 on electrode 62 and then 527 on
67. The [pairing rule](docs/experiments/startup.md#87-pair-center-retaps-with-a-second-contact)
requires a unique strongest electrode. Its partner, trial 3, also
missed a retap on the original electrode. The controller peaked at
175 against a reference of 649. Replay recovered all three scans.
Neither trial enters the matched totals.

This is one Lite and a small number of gestures. The probe recorded
four center rows and bottom reports. It lacked the raw bottom waveform.
The proposed correction still needs hardware validation and the
distant false-press risk from experiment 86 remains open.

## 88. Can neighboring sensors distinguish a retap from a rebound?

**One supporting neighbor kept both missed Lite taps in replay. Two
neighbors cost a whole tap on the marked A4.** Both checks still
accepted some simulated false presses. Keep the controller unchanged.

The [offline comparison](docs/experiments/startup.md#88-check-neighbors-after-distant-recovery)
preserves every current report. For a report added by [distant
recovery](#86-does-distance-protect-recovery-from-a-second-touch),
the two checks require one or two physical neighbors above 64 on
that scan. The peak still needs 180.

| Retap scans | Current | Distant | One neighbor | Two neighbors |
|---|---:|---:|---:|---:|
| Lite, three matched bottom trials | 8/14 | 13/14 | 13/14 | 13/14 |
| Lite, trial 3 separately | 0/3 | 3/3 | 3/3 | 2/3 |
| Marked A4, simulated early pulse | 12/52 | 44/52 | 43/52 | 37/52 |

The Lite trials used [real bottom taps](#87-can-a-real-bottom-tap-interfere-with-a-center-retap).
Trial 3 remains outside the matched comparison. On the marked A4,
the four columns detected 5, 12, 12 and 11 of 14 taps respectively.
Requiring two neighbors lost all four scans of [return 2](examples/follow-touch-a4.log.gz).
Its strongest peak reached 396 but never had two supporting neighbors.

### Recorded quiet intervals

| After correction | Clear scans | Highest replay peak | Smallest rise to 180 | Largest observed step |
|---|---:|---:|---:|---:|
| Lite, all four bottom trials | 631 | 63 | 172 | 71 |
| Marked A4, four [lift controls](examples/lift-control-a4.log.gz) with edge reports | 797 | 52 | 219 | 39 |

No extra reports occurred. The last two columns describe corrected
electrodes and can come from different scans. A small change on one
scan does not bound a longer drift.

### Simulated rebounds

Return one or more nearby corrected electrodes to raw zero for a
single quiet scan. Each group includes a correction large enough to
produce a press. Counts combine the two sets of quiet intervals.

| Electrodes changed | Distant | One neighbor | Two neighbors |
|---|---:|---:|---:|
| One | 4,084 | 0 | 0 |
| Two | 6,450 | 6,450 | 0 |
| Three | 3,594 | 3,594 | 3,594 |

These are constructed cases sharing the same recordings. They show
what each check admits and cannot estimate a false-press rate.

Even a partial rebound can pass. In Lite trial 6, on scan 387, set
the raw differences on 62, 52 and 67 to −381, −306 and −156. The
current replay peaks at 3. Corrections of 561, 371 and 221 bring the
three readings to 180, 65 and 65. Both checks report a press.

## 89. Does a bottom tap cause a false press after lift?

**No screen or Home reports followed the lift in any of six Lite
rounds.** In the five rounds where the bottom tap closed recovery,
[distant recovery](#86-does-distance-protect-recovery-from-a-second-touch)
also produced no extra reports in replay.

All 11 [idle checks](examples/second-lift-idle-a4lite.log.gz) passed.
The [six recordings](examples/second-lift-a4lite.log.gz) each include
1,025 consecutive scans after calibration. In round 1, screen reports
started near the center on scan 207, before the first bottom report
on scan 242. That round cannot tell us what happens when the bottom
tap is the first report. Its 642 scans from lift onward remain in the
device result.

| Lite rounds 2–6 | Result |
|---|---:|
| Scans after the replay correction and follow-up | 3,292 |
| Highest replay screen peak in that window | 40 |
| Smallest additional rise to reach 180 on a corrected electrode | 173 |
| Largest single step up on a corrected electrode | 46 |
| Largest rise shared by adjacent electrodes | 39 |
| Largest shared rise after subtracting the median step | 25 |

The [partial rebound in experiment 88](#88-can-neighboring-sensors-distinguish-a-retap-from-a-rebound)
increased three readings by 278, 158 and 149 in one sample. Even the
largest shared rise here was much smaller. The [comparison](docs/experiments/startup.md#89-lift-after-a-bottom-tap)
covers four recorded rows on one Lite. It leaves slower drift and rare
disturbances open. The proposed correction still needs a controller test.

## 90. Does distant recovery work across the full grid?

**The controller missed one of three center retaps. Full-grid replay
with distant recovery detected all three.** All 32 bottom-tap scans
were preserved. Neither rule produced any Home reports or screen
reports after lift outside the cued taps.

The [Lite recording](examples/grid-lifts-a4lite.log.gz) includes all
140 screen electrodes and Home on every scan. Each round started with
a finger held through calibration. A second finger tapped near the
bottom before the first lifted. The current rule closed recovery on
that first report in every round.

| Round | Bottom scans | Center retap scans against untouched baseline | Current | Distant replay |
|---|---:|---:|---:|---:|
| 1 | 5 | — | 0 | 0 |
| 2 | 6 | 5 | 4 | 5 |
| 3 | 4 | 5 | 5 | 5 |
| 4 | 5 | — | 0 | 0 |
| 5 | 5 | — | 0 | 0 |
| 6 | 7 | 3 | 0 | 3 |

In round 6, scans 629–631 peaked at 412, 421 and 365 against the
untouched reference. The controller saw 99, 97 and 67, all below
180. Replay corrected four center electrodes and reached 362, 360
and 316. Round 1 had an additional center report during the hold
on scan 259. Electrode 57 reached exactly 180. Distant recovery
left the baseline unchanged in that round.

Hiding ten rows and substituting a bottom pulse as in
[experiment 89](#89-does-a-bottom-tap-cause-a-false-press-after-lift)
gave the same decisions, shifts and screen and Home activity on all
six rounds. Both [idle trials](examples/grid-idle-a4lite.log.gz)
stayed clear. These [checks](docs/experiments/startup.md#90-record-the-full-grid-through-lift)
cover one Lite. [Experiment 94](#94-does-the-lite-recover-real-retaps-after-a-bottom-tap)
runs distant recovery on the controller.

## 91. Does the SPARC implementation match distant recovery?

**Yes in simulation.** The [experimental program](firmware/distant.s)
matched the Python model on 14,350 scans in QEMU. This includes
all six [Lite held starts](examples/grid-lifts-a4lite.log.gz) from
[experiment 90](#90-does-distant-recovery-work-across-the-full-grid)
and eight fixed sequences, each run for 1,025 scans.

The live variant received the recorded differences through simulated
scan buffers. It preserved all 32 bottom scans and reported all 13
center retap scans, including the three missed in round 6. The extra
center report during the first hold remained. No extra screen or Home
reports appeared after lift.

A screen contact now restarts the five quiet scans within the original
deadline. Every screen cell reaching 180 and its physical neighbors
become ineligible for correction, as does Home. A Home report still
closes recovery. The twelve-channel limit applies before exclusions.

| Fixed sequence | Decision in simulation |
|---|---|
| Shortened Lite round 6 | Four corrections, then all three retap scans |
| Opposite corners and a weaker adjacent cell | Only 62 and 67 corrected |
| Two contacts four quiet scans apart | Correct 62 and 67 on scan 27, add 72 on scan 28 |
| Home with a screen contact | Close immediately |
| Home drop without a prior contact | Correct Home alone |
| Thirteen initial proposals | Close without correcting |
| Thirteen on follow-up | Keep the original two |
| All screen cells active | No correction through expiry |

The [simulator](docs/experiments/startup.md#91-test-distant-recovery-on-the-controller)
checked the published reports, finger IDs, cancellation, recovery state,
peak and interrupt decision on each scan and all 141 final corrections.
The live program grows from 2,752 to 3,004 bytes (22 to 24 pages)
relative to the second-lowest calibration probe. The release program
is unchanged. [Experiment 93](#93-can-the-lite-keep-up-with-distant-recovery)
checks timing on the Lite with fixed inputs and an untouched panel.

## 92. Can a nearby contact prevent recovery?

**Yes. A single reading at the detection threshold could erase the
recovered tap in Lite round 6.** Only four screen electrodes did that
in this recording. Home also prevented recovery, as designed.

The [sweep](docs/experiments/startup.md#92-move-one-reading-before-lift)
changes one reading on the last held scan in each of the three
[recorded Lite retaps](examples/grid-lifts-a4lite.log.gz). It keeps
the bottom tap, release and retap intact. At 179, no change affected
the correction or the retap. At 180, the result depended on location.

| Round | Retap scans without added contact | Screen locations shortening the retap | Screen locations losing the tap | Retap scans after a Home pulse |
|---|---:|---:|---:|---:|
| 2 | 5 | 8 | 0 | 4 |
| 3 | 5 | 0 | 0 | 5 |
| 6 | 3 | 0 | 4 | 0 |

In round 6, the four electrodes normally corrected form a two-by-two
square on the upright grid. A report from any one excludes all four
from correction because they are physical neighbors. A report one
cell outside the square leaves at least two eligible, enough to
restore the tap. The numbers below are electrode IDs.

```text
62 67
52 57
```

In round 2, the affected locations were 52, 53, 57, 62, 63, 67, 72
and 77. Each cost only the fifth scan. In round 3, four locations
delayed correction from scan 395 to 409 without losing a tap scan.

QEMU and Python agreed across 846 cases and 867,150 scans. There
were no extra screen or Home reports after lift outside the retap.
These are controlled changes to three recordings. A real finger can
affect several electrodes across multiple scans, so these counts
cannot predict how often readers will miss a tap. Keep the exclusion
rule unchanged pending live checks.

## 93. Can the Lite keep up with distant recovery?

**Yes for all eight fixed cases and both untouched starts.** The
Lite's controller finished every recorded scan with time left to
wait for the next sensor update. No scan was lost.

The [fixed inputs](examples/distant-replay-a4lite.log.gz) matched
the Python model on all 112 scans. In the shortened replay of
[round 6](#90-does-distant-recovery-work-across-the-full-grid), the
controller reported both bottom samples, corrected electrodes 52,
57, 62 and 67 on scan 25 and detected all three center retap samples
on scans 27–29. It reported release on scan 30.

The [untouched panel](examples/distant-idle-a4lite.log.gz) produced
no corrections, screen points or Home reports. Across the two
1,025-scan trials, the largest screen and Home readings above each
trial's own baseline were 42 and 37. Both stayed below 180.

| Input | Scans | Minimum wait loop iterations |
|---|---:|---:|
| Shortened Lite round 6 | 14 | 16,493 |
| Six other fixed cases | 84 | 16,502 |
| All 140 screen cells active on the first scan | 14 | 13,924 |
| Two untouched references | 64 | 17,912 |
| Two untouched trials through expiry | 2,050 | 17,912 |

The [hardware check](docs/experiments/startup.md#93-check-distant-recovery-on-the-lite)
measured spare loop iterations on these inputs. The retap came from a
recording. [Experiment 94](#94-does-the-lite-recover-real-retaps-after-a-bottom-tap)
repeats the gestures with the live program.

## 94. Does the Lite recover real retaps after a bottom tap?

**The controller detected all three retaps. Ordinary recovery replayed
on the same readings detected two.** Both kept all 41 bottom scans.
Neither produced extra screen reports after lift or any Home reports.

The [six rounds](examples/distant-lifts-a4lite.log.gz) started with a
finger held through calibration. A second finger tapped near the bottom
before the first lifted. We used a fresh untouched reference to count
the scans in each center retap.

| Round | Bottom scans | Other scans reported during hold | Reference retap | Ordinary replay | Live distant recovery |
|---|---:|---:|---:|---:|---:|
| 1 | 4 | 310 | — | 0 | 0 |
| 2 | 6 | 0 | 5 | 5 | 5 |
| 3 | 10 | 0 | 5 | 0 | 5 |
| 4 | 4 | 0 | — | 0 | 0 |
| 5 | 6 | 0 | — | 0 | 0 |
| 6 | 11 | 5 | 12 | 10 | 11 |

Round 3 shows the benefit. Ordinary recovery stopped at the bottom tap.
Its center retap peaked at 95, below the threshold of 180. The controller
corrected electrodes 52 and 62 on scan 377, then 57 and 67 on scan 378.
All five retap scans reached 421–530.

**Two holds had extra center activity.** In round 1 the signal moved
from electrode 77 toward its neighbors. Electrodes 67 and 63 produced
two runs of reports on scans 55–210 and 237–390. No correction followed.
In round 6, electrode 73 reached 182–186 on five scans. The controller
later corrected 72 and 82. It gained the first retap scan and missed
the last one at 165. These counts include both flagged rounds.

Both rules gave identical peaks before lift. The extra reports preceded
any correction. The recordings alone cannot distinguish finger motion
from changes in contact pressure. Check small movements during a held
start before adopting this rule.

Both [idle trials](examples/distant-lifts-idle-a4lite.log.gz) stayed
clear. The [recorder](docs/experiments/startup.md#94-repeat-the-bottom-tap-with-live-recovery)
missed no scans. QEMU matched the Python model on all 6,150 held-start
scans, including the full reports and interrupt decisions. The hardware
log checks the strongest screen point before tracking.

## 95. Can median subtraction suppress extra reports during a hold?

**It removed six isolated reports but left both long runs.** Subtracting
a quarter of the screen median preserved all bottom taps and recovered
the last center retap scan. It also lost a borderline touch onset in
an earlier recording. Keep the firmware unchanged.

[Offline replay](docs/experiments/startup.md#95-subtract-the-screen-median-during-recovery)
used distant recovery on all twelve Lite rounds from
[experiment 90](examples/grid-lifts-a4lite.log.gz) and
[experiment 94](examples/distant-lifts-a4lite.log.gz). Placement is the
center hold before reset. Extra hold scans are reports away from the
bottom while that finger remains down after reset. A run is one or
more consecutive extra hold scans.

| Median subtracted | Placement scans | Bottom scans | Extra hold scans | Runs | Retap scans |
|---|---:|---:|---:|---:|---:|
| None | 192 | 73 | 316 | 8 | 34 of 35 |
| Full for reports only | 191 | 72 | 307 | 2 | 34 of 35 |
| Quarter throughout | 192 | 73 | 309 | 2 | 35 of 35 |
| Half throughout | 191 | 73 | 308 | 3 | 35 of 35 |
| Full throughout | 191 | 72 | 307 | 2 | 35 of 35 |

In experiment 94 round 6, five readings on electrode 73 barely crossed
180. Subtracting a quarter of the median kept them below threshold.
That left electrode 77 eligible for correction. On the last retap scan
(611), the strongest corrected signal reached 181 instead of 165.
Filtering reports alone hid the five readings but left the original
exclusion in place and still missed that scan.

Round 1 still produced 307 of its 310 extra reports even
with full subtraction. Both sustained runs survived. The shared offset
alone cannot explain them. Half subtraction dropped scan 56 but kept
55 and 57, splitting one run in two. Full subtraction clipped the first
placement scan and the last bottom scan in round 5.

All five variants kept all six retaps visible, added no screen reports
outside them after lift and produced no Home reports. All 6,342 idle
and reference scans stayed clear. The quarter setting still lowered
[experiment 39](#39-should-we-subtract-the-screen-median)'s first
[touch sample](examples/two-finger-touch.log.gz) at scan 602 from 180
to 176. The next sampled scan was active. These logs cannot establish
the effect on a shorter touch or how much the finger moved.

## 96. Can a firmer hold or small slide hide the next tap?

**Yes. Both firmer holds and both slides produced screen reports
before lift. The controller missed one of the two retaps after a
firmer hold and shortened both retaps after slides.** Both steady
holds stayed quiet.

We repeated the [six rounds](examples/distant-movement-a4lite.log.gz)
after clarifying that each action was required. Only the repeat is
included. There was no second finger. The table compares the final
part of each hold with its start. Downward movement is in electrode
spacings. Signal is the ratio of summed contact weights. The last
three columns count scans of the retap.

| Round | Cue | Down | Signal | Reports before lift | Reference | Live | Pause replay |
|---|---|---:|---:|---:|---:|---:|---:|
| 1 | Still | 0.00 | 1.06 | 0 | 6 | 6 | 6 |
| 2 | Firmer | 0.28 | 2.31 | 163 | 5 | 0 | 5 |
| 3 | Slide | 0.23 | 1.09 | 68 | 5 | 3 | 5 |
| 4 | Slide | 0.35 | 1.08 | 79 | 6 | 3 | 6 |
| 5 | Firmer | 0.30 | 2.07 | 191 | 7 | 7 | 7 |
| 6 | Still | 0.00 | 1.08 | 0 | 6 | 5 | 5 |

In round 2, the extra reports made electrodes 52, 62 and 67 ineligible
for correction. The retap peaked at 168 against the held baseline,
below the threshold of 180. [Pause replay](#85-can-recovery-resume-after-another-contact)
without the exclusion corrected those three electrodes on scan 405
and recovered all five retap scans. That rule also allowed a false
press in experiment 85. Keep the exclusion while testing alternatives.

Both firmer presses shifted the signal center about as far down as
the slides. Neither action reproduced the large neighboring drops from
[experiment 94](#94-does-the-lite-recover-real-retaps-after-a-bottom-tap).
There, a neighbor of the strongest cell fell at least 180 counts below
baseline on 294 of 310 extra scans in round 1. Here that happened on
zero of 501 scans. We cannot attribute that earlier event to one
action or use this drop alone to recognize a slide.

Both [idle starts](examples/distant-movement-idle-a4lite.log.gz)
stayed clear. Neither rule produced extra reports after lift or any
Home reports. [Simulation](docs/experiments/startup.md#96-vary-one-held-finger-before-lift)
matched the model on all 6,150 held-start scans. This is one Lite
with two trials per cue. The release program is unchanged.

## 97. Can a raw neighbor confirm the missed retap?

**Yes in replay, but two disturbed electrodes can also pass the check.**
Keep the firmware unchanged. This [offline experiment](docs/experiments/startup.md#97-check-raw-support-for-a-restored-retap)
scores whether the screen reports a contact on each scan.

In [experiment 96](#96-can-a-firmer-hold-or-small-slide-hide-the-next-tap)
round 2, distant recovery missed the entire retap after a firmer hold.
Allowing nearby corrections restored electrode 62 on scan 405. It
became the strongest corrected cell on all five retap scans. The
larger raw reading on its uncorrected neighbors 56 and 66 was 66,
125, 168, 168 and 70 respectively. All exceeded the existing
64-count cutoff for centroid weights.

We compared two ways to use those readings. **Raw support** allows
nearby corrections but requires an original reading above 64 at the
corrected peak or a neighbor for each new report after a press.
**Fallback** keeps every distant report and uses that check only on
otherwise quiet scans. **Independent fallback** requires the support
to come from a neighbor with no correction of its own.

| Rule | Lite retaps (12) | Lite scans (70) | Marked A4 retaps (14) | Marked A4 scans (52) |
|---|---:|---:|---:|---:|
| Ordinary | 9 | 48 | 5 | 12 |
| Distant | 11 | 58 | 12 | 44 |
| Raw support | 12 | 64 | 9 | 30 |
| Fallback | 12 | 66 | 12 | 44 |
| Independent fallback | 12 | 63 | 12 | 44 |

The Lite rounds used recorded gestures. The marked A4 comparison
injected an early bottom pulse. No rule changed activity during
these holds or outside the retap windows. The extra reports during
the firmer holds and slides remain. Across the separate 97 original
starts, both fallbacks added only scan 818 inside a known retap.

### False presses

* On [round 2](examples/distant-movement-a4lite.log.gz)'s quiet scan
  407, changing electrode 62 from −765 to 65 let it confirm itself.
  Independent fallback rejected that case. Returning 62 to zero and
  raising neighbor 66 from −192 to 65 fooled both fallbacks. At 64
  on the neighbor, both stayed clear.
* The [centered rebound](#85-can-recovery-resume-after-another-contact)
  and the nearby and Home drops stayed clear. Both fallbacks inherited
  the [distant drop](#86-does-distance-protect-recovery-from-a-second-touch)
  and all 14,128 simulated returns to zero from
  [experiment 88](#88-can-neighboring-sensors-distinguish-a-retap-from-a-rebound).
  Raw support alone rejected all 14,128 but lost three marked A4 taps.

These injections establish possible failure cases. They do not tell
us how often a real panel produces those changes.

## 98. Can simultaneous rises confirm a retap on its first scan?

**Three rising neighbors kept every recorded report from
[experiment 97](#97-can-a-raw-neighbor-confirm-the-missed-retap)
and rejected the simulated pair, even when it lasted two scans.**
A larger disturbance still passed. Keep the firmware unchanged.

The [offline replay](docs/experiments/startup.md#98-compare-neighbor-rises-with-waiting)
kept ordinary reports. For additional presses we checked how much
the corrected peak and its neighbors rose together since the previous
scan, after subtracting the median change. Three requires at least 64
counts at the peak and two neighbors, plus 32 at a third neighbor.
Strong raises that last requirement to 64.

| Rule | Lite scans (70) | Marked A4 scans with early pulse (52) | Earlier Lite bottom trials (17) |
|---|---:|---:|---:|
| Independent fallback | 63 | 44 | 16 |
| Wait for a second scan | 59 | 37 | 14 |
| Two neighbors | 63 | 44 | 16 |
| Three neighbors | 63 | 44 | 16 |
| Strong | 63 | 44 | 11 |

All five rules detected 12/12 full-grid Lite retaps and 12/14 marked
A4 retaps with the simulated pulse. Strong lost the entire five-scan
retap in [earlier Lite trial 6](examples/second-contact-a4lite.log.gz).
Its third neighbor rose 52 counts at onset. Across 97 original starts
only Wait changed a report, missing scan 818 of short-retaps-a4 trial 10.

### Short taps and false presses

In [the firmer-hold trial](examples/distant-movement-a4lite.log.gz),
scan 618 had rises of 435 at the peak and 217, 189 and 75 nearby.
All three neighbor checks kept that scan when we **simulated** an
immediate lift. Wait missed the shortened tap and accepted the second
scan of the simulated pair at 407–408. Returning a third electrode to
zero at 407 fooled Two. A fourth fooled all three neighbor checks.

We repeated all 14,128 single-scan returns to zero. Of these, 14,095
followed a clear scan under independent fallback.

| Electrodes changed after clear | Independent | Wait | Two | Three | Strong |
|---|---:|---:|---:|---:|---:|
| One | 4,075 | 0 | 0 | 0 | 0 |
| Two | 6,435 | 0 | 1 | 0 | 0 |
| Three | 3,585 | 0 | 3,585 | 4 | 0 |

All four Three failures were different injections on scan 526 of
Lite trial 2, one scan before the reference tap. The third neighbor
rose 59 counts. Raising the cutoff enough to reject those cases would
also reject the 52-count onset above.

The other 33 injections immediately followed contact. Three accepted
all 33 as extensions because it only checks onset. These cases expose
a release risk. The simulations do not measure how often a panel
produces such disturbances.

## 99. Can a retap end on time after a rebound?

**Checking three neighbors throughout a press rejected all 33 simulated
extensions from [experiment 98](#98-can-simultaneous-rises-confirm-a-retap-on-its-first-scan)
and kept every recorded screen report.** Four disturbed electrodes
could still delay release. Keep the firmware unchanged.

The [offline replay](docs/experiments/startup.md#99-check-retaps-against-the-last-clear-scan)
used the same three-neighbor check to start each extra press. To
continue it, we compared the current readings with the last clear
scan before the press. Ordinary reports always passed.

| Continuation | Delayed releases (33 injections) | Lite retap scans (70) | Marked A4 scans with early pulse (52) |
|---|---:|---:|---:|
| Accept while recovery reports contact | 33 | 63 | 44 |
| Two neighbors | 9 | 63 | 44 |
| Three neighbors | 0 | 63 | 44 |
| Strong | 0 | 63 | 41 |

Three kept 12/12 Lite and 12/14 marked retaps. No tap split. The
earlier Lite bottom trials kept 16/17 scans, all 97 original starts
agreed across rules, and the simulated one-scan tap survived. Strong
dropped the last scan of three marked retaps. Their third neighbors
rose 55, 62 and 57 counts, below Strong's 64.

### How much margin remains?

The 33 cases came from just **three recorded releases** in the
[Lite bottom trials](examples/second-contact-a4lite.log.gz).
Setting one, two or three corrected electrodes to zero gave 9, 15
and 9 cases. Two accepted every three-cell disturbance. Extending
each injection to three scans gave the same counts, with each
accepted disturbance delaying release by all three scans.

Both four-cell returns delayed release under every rule. Even a
small change on the fourth electrode could matter. On trial 3,
scan 524, we set 67, 72 and 77 to zero. Raising electrode 62 from
−606 to −600 left its rise at 31 and Three released. At −599 the
rise reached 32 and Three reported one extra scan.

The four early triggers on scan 526 of trial 2 and the separate
four-cell false press on scan 407 still passed. The continuation
check leaves onset unchanged. The frequency of such disturbances on a
reader remains unknown.

## 100. Can Home or a nearby contact still hide a retap?

**Yes. Home just before lift stopped recovery. Nearby screen contacts
could leave the two onset checks passing on different scans.** The
[offline replay](docs/experiments/startup.md#100-check-home-and-nearby-contacts)
preserved all ordinary reports on the same inputs. Keep the firmware
unchanged.

### Recorded Home overlaps

Across five held starts on the marked A4 and Lite, the
[three-neighbor rule](#99-can-a-retap-end-on-time-after-a-rebound)
matched all 4,834 recorded Home flags. Home was active on 2,128 scans,
including 1,052 with a center report. The two recorded center rows
gave the same reports as ordinary replay. Both still missed the
[center touch on scan 566](examples/combined-touch.log.gz) while
Home was down. These rows cannot resolve bottom-edge contacts.

### Simulated short contacts

We added a threshold pulse to 18 full-grid Lite recordings. Twelve
included a retap and six ended after lift. The nearby sweep tested
the held electrode and its eight physical neighbors separately.

| Pulse | Retap cases | Ordinary taps | Three-neighbor taps | Three-neighbor scans |
|---|---:|---:|---:|---:|
| Home at retap onset | 12 | 9 | 12 | 63/70 |
| Home just before lift | 12 | 8 | 8 | 40/70 |
| Nearby screen just before lift | 108 | 72 | 92 | 495/630 |

The one- and three-scan pulses before lift gave identical counts.
Each row above counts one duration. No extra screen activity appeared
outside the pulses and retaps. Home followed each injected Home pulse
exactly. A 179-count Home reading before lift changed nothing.
At 180, Home closed the search for a lift correction. The same pulse
at retap onset left the existing correction intact.

### Why did 16 nearby placements lose a tap?

| Recording | Placements losing the tap | Strongest uncorrected neighbor at onset with a pulse at center |
|---|---:|---:|
| [90, round 6](examples/grid-lifts-a4lite.log.gz) | 4/9 | 43 |
| [94, round 3](examples/distant-lifts-a4lite.log.gz) | 6/9 | 61 |
| [96, round 6](examples/distant-movement-a4lite.log.gz) | 6/9 | 34 |

With the pulse at the held center, all three first scans passed the
simultaneous-rise check. None had an uncorrected neighbor above 64.
In the last two recordings that neighbor cleared 64 later, when
the rise was already too small. The checks never passed together.
These are repeated perturbations of three gestures. They cannot
estimate the probability of a missed tap in use.

## 101. Can simultaneous rises replace the raw neighbor cutoff?

**Removing the cutoff recovered all 16 missed placements and admitted
six new false reports in simulation.** Keep the firmware unchanged.

The [offline replay](docs/experiments/startup.md#101-remove-the-raw-neighbor-cutoff)
kept the threshold of 180 and the three-neighbor rise check at onset
and throughout contact. Only the nearby correction changed. It could
now report a tap without an uncorrected neighbor above 64.

| Replay | With cutoff, taps | Rises alone, taps | Active scans with cutoff → without |
|---|---:|---:|---:|
| Lite, original full grids | 12/12 | 12/12 | 63 → 69 of 70 |
| Lite, nearby pulse | 92/108 | 108/108 | 495 → 621 of 630 |
| Marked A4, early bottom pulse | 12/14 | 12/14 | 44 → 44 of 52 |

One- and three-scan nearby pulses gave the same totals. The 108 cases
per duration come from nine placements on each of twelve recorded
retaps. All gains were inside the retap windows. Neither rule split
a tap. The 97 original starts agreed scan for scan and the shortened
one-scan tap survived.

### What the cutoff protected

Repeat the center pulse in the three recordings that lost taps in
[experiment 100](#100-can-home-or-a-nearby-contact-still-hide-a-retap).
On a single scan, return corrected electrodes to raw zero. Test
once after the correction settles and separately on the first scan
after the reference tap.

| Recording | New false press before tap | New report after tap |
|---|---:|---|
| [90, round 6](examples/grid-lifts-a4lite.log.gz) | 391 | 632, delayed release |
| [94, round 3](examples/distant-lifts-a4lite.log.gz) | 379 | 596, delayed release |
| [96, round 6](examples/distant-movement-a4lite.log.gz) | 395 | 599, new press |

Both rules rejected all 76 one- to three-electrode cases. Returning
52, 57, 62 and 67 together supplied the peak and all three rising
neighbors. The cutoff rejected all six cases. Rises alone accepted
all six. In round 6 of experiment 96 the screen had already reported
clear on scan 598, so scan 599 started a separate press.

Both rules still rejected the [33 delayed releases](#99-can-a-retap-end-on-time-after-a-rebound)
with up to three disturbed cells, including the three-scan repeats.
Both retained the earlier four triggers at scan 526, the four-cell
false press at scan 407 and the two four-cell release failures.
These injections show a failure mode. Its frequency on a reader is
unknown.

## 102. Can a rise on an uncorrected neighbor reject rebounds?

**A 24-count rise kept all 16 recovered placements and rejected the
six failures from [experiment 101](#101-can-simultaneous-rises-replace-the-raw-neighbor-cutoff).
A wider sweep found an early report and two ways to miss the next tap.**
Keep the firmware unchanged.

The [offline replay](docs/experiments/startup.md#102-require-a-rise-on-an-uncorrected-neighbor)
required at least one neighbor without a lift correction to rise with
the corrected peak. We measured change since the last clear scan,
subtracting the median screen change. Ordinary and distant reports
kept their existing rules.

| Nearby check | Retaps (108) | Tap scans (630) | Rebounds accepted (1,947) |
|---|---:|---:|---:|
| Raw reading above 64 | 92 | 495 | 0 |
| No independent check | 108 | 621 | 1,947 |
| Rise ≥ 16 | 108 | 621 | 12 |
| Rise ≥ 24 | 108 | 603 | 1 |
| Rise ≥ 32 or ≥ 64 | 104 | 591 | 0 |

The retap columns count nine placements on each of twelve Lite
gestures. One- and three-scan pulses gave identical totals. The last
column counts separate simulations that returned all four corrected
electrodes to zero for one scan in the three affected recordings.

### Why the threshold alone falls short

The strongest uncorrected neighbor rose **28 counts** on the first
scan of the real tap in [round 6 of experiment 90](examples/grid-lifts-a4lite.log.gz).
It also rose 28 on a simulated rebound at scan 590 in
[round 3 of experiment 94](examples/distant-lifts-a4lite.log.gz),
one scan before the reference tap. At 24 the latter started early.
At 32 we lost all four recovered placements of the first tap.

At 24, moving the rebound from two scans before the tap to the
immediately preceding scan changed the result. In experiment 90
round 6 and [experiment 96 round 6](examples/distant-movement-a4lite.log.gz),
the rule rejected the rebound and used that disturbed reading as
its last clear scan. The real tap then failed the rise check. With
one intervening clear scan the rule kept both taps.

All four rise thresholds preserved the simulated one-scan tap,
matched all 97 historical starts and kept 12/14 marked A4 retaps.
They rejected the 33 earlier release extensions and retained the
known early triggers at scan 526, the four-cell false press at 407
and the two four-cell release failures. This replay cannot estimate
how often the panel produces a rebound.

## 103. Can the previous clear scan save the next tap?

**Keeping the reference for one extra scan recovered both taps lost
after a single rejected rebound. Two disturbed scans could still
hide a tap or start it early.** Keep the firmware unchanged.

The [offline comparison](docs/experiments/startup.md#103-retain-the-previous-clear-scan)
kept the [24-count neighbor check](#102-can-a-rise-on-an-uncorrected-neighbor-reject-rebounds).
If the nearby peak and three neighbors rose together while the screen
was clear, but no uncorrected neighbor rose enough, we kept the last
clear reading for one more decision. A second rejection replaced it.
We never delayed release to wait for another scan.

### Recorded retaps

Both rules kept all 12 Lite taps. Retaining the reference increased
active scans from 67 to 68 of 70. Only [round 3 of experiment 96](examples/distant-movement-a4lite.log.gz)
changed. The independent neighbor rose 23 counts on scan 620. On
scan 621 it rose 13 relative to scan 620, but 35 relative to scan
619. The first report moved from scan 622 to 621. Release stayed
at 625.

Both nearby pulse durations kept 108/108 tap placements, with active
scans increasing from 603 to 612 of 630. The marked A4 pulse replay
stayed at 12/14 taps and 44/52 scans. All 97 historical starts agreed.

### Simulated returns to zero

Return the four corrected electrodes to zero immediately before the
reference tap. Each cell below counts active scans inside that tap,
from the previous rule to the new rule.

| Disturbed scans | Experiment 90, round 6 | Experiment 94, round 3 | Experiment 96, round 6 |
|---|---:|---:|---:|
| One, then one clear scan | 3 → 3 | 5 → 5 | 5 → 5 |
| One | 0 → 3 | 5 → 5 | 0 → 5 |
| Two | 0 → 0 | 0 → 5 | 0 → 0 |
| Three | 0 → 0 | 0 → 0 | 0 → 0 |

The same taps survived when shortened to a single scan. The five
scans recovered after **two** disturbances came with an early report.
Across all quiet intervals in the three recordings, the only early
reports were on [scan 590](examples/distant-lifts-a4lite.log.gz),
one scan before the reference tap.

| Simulated duration | Placements | Previous rule accepted | Retained reference accepted |
|---|---:|---:|---:|
| One scan | 1,947 | 1 | 1 |
| Two scans | 1,941 | 0 | 1 |
| Three scans | 1,935 | 0 | 0 |

The single disturbance at 590 still passed with a 28-count rise.
With both 589 and 590 disturbed, keeping scan 588 as the reference
let the second reading pass. The earlier release controls were
unchanged, including the two known four-cell failures. These
simulations cannot estimate how often a reader produces a rebound.

## 104. Can screen recovery resume after Home?

**Pausing recovered all four taps hidden by a simulated Home press
just before lift. A simulated return to zero could also start a
touch early.** Keep the change in [offline replay](docs/experiments/startup.md#104-pause-screen-recovery-during-home).

### Recorded starts

Both policies agreed on all 97 original starts. In the five
[Home overlap trials](#100-can-home-or-a-nearby-contact-still-hide-a-retap),
both matched all 4,834 recorded Home flags. Home was active on 2,128
scans, including 1,052 with a center report. The same two center rows
still missed scan 566 on the marked A4.

### Simulated Home presses

Each entry counts detected taps out of 12 and active scans out of 70
on the Lite. Closing ends recovery at the first Home report. Pausing
discards the quiet history and keeps the original deadline.

| Home input | Close | Pause |
|---|---:|---:|
| Below threshold or at retap onset | 12 / 68 | 12 / 68 |
| One or three scans just before lift | 8 / 40 | 12 / 68 |
| Same pulse with a simultaneous center press | 8 / 40 | 12 / 68 |
| Held through lift, four scans left before retap | 8 / 40 | 8 / 40 |
| Five scans left | 8 / 40 | 10 / 50 |
| Six scans left | 8 / 40 | 12 / 67 |

Five quiet scans are necessary, but their readings must also be
stable. In [round 3 of experiment 94](examples/distant-lifts-a4lite.log.gz),
channels 62 and 67 spanned 67 and 77 counts over scans 586–590.
In [round 2 of experiment 96](examples/distant-movement-a4lite.log.gz),
channel 62 spanned 75 over scans 613–617. Each exceeded the 64-count
limit. Starting one scan earlier let both corrections take effect.
The six trials without retaps gained no unexpected screen reports.

### Simulated returns to zero

After a Home pulse alone, all three four-cell returns triggered a
report one scan early. The distant recovery path had no screen
contact to exclude. With a simultaneous center pulse, the nearby
path required a rise on an uncorrected neighbor. Only
[scan 590](#103-can-the-previous-clear-scan-save-the-next-tap)
still passed. Returning just three cells produced no early reports
but hid all three taps in both setups. These are constructed inputs.
The recordings cannot tell us how often this happens on a reader.

## 105. Can a neighbor reject rebounds after Home?

**Checking an uncorrected neighbor on every scan rejected 1,946
of 1,947 simulated four-cell returns. It also shortened one real
tap when we simulated a long Home press.** Checking only at onset
kept the full tap but allowed two delayed releases. Keep the
firmware unchanged.

The [offline comparison](docs/experiments/startup.md#105-check-a-neighbor-after-home)
applied the existing 24-count rise check to extra screen reports
after Home alone paused recovery. All three rules agreed on the
97 recorded starts and matched all 4,834 Home flags in the overlap
trials. The 1,024-scan deadline stayed fixed.

### Retaps on the Lite

Each entry gives taps out of 12 and active scans out of 70. The
short pulses gave the same result with simultaneous center contact.
None of the six no-retap trials gained a screen report.

| Simulated Home press | [Pause](#104-can-screen-recovery-resume-after-home) | Check every scan | Check onset only |
|---|---:|---:|---:|
| One or three scans before lift | 12 / 68 | 12 / 68 | 12 / 68 |
| Held through lift, four scans left before retap | 8 / 40 | 8 / 40 | 8 / 40 |
| Five scans left | 10 / 50 | 10 / 48 | 10 / 50 |
| Six scans left | 12 / 67 | 12 / 65 | 12 / 67 |

Both losses came from [round 6 of experiment 90](examples/grid-lifts-a4lite.log.gz).
The neighbor passed on scan 629 but rose only 21 counts on 630.
Checking every scan ended the three-scan tap after its first report.

### Returns to zero after a short Home pulse

We independently returned all four corrected electrodes to zero
for one scan at each quiet position in three recordings. Pausing
alone accepted all 1,947. Both checks still accepted
[scan 590](examples/distant-lifts-a4lite.log.gz) one scan early.
Checking only at onset also accepted scans 632 and 596 immediately
after lift in experiments 90 and 94. When those returns lasted three
scans, the extra reports lasted all three. Checking every scan
stopped both extensions.

Returning **three** cells immediately before the tap hid it in
9 of 12 placements under every rule. Two triples at 590 triggered
early reports. Only the return of 52, 57 and 67 at
[scan 592](examples/distant-movement-a4lite.log.gz) preserved the
tap without an early report under the new checks. Simultaneous Home
and center contact gave the same results under both checks.
The frequency of these disturbances on a reader remains unknown.

## 106. Can a partial rise preserve the next tap?

**Holding the clear reference for one more scan recovered all nine
missed taps after a single simulated three-cell return. With repeated
disturbances around the tap, four cases started early and ended late.**
Keep the firmware unchanged.

The [offline replay](docs/experiments/startup.md#106-retain-the-reference-after-a-partial-rise)
kept [experiment 105’s every-scan check](#105-can-a-neighbor-reject-rebounds-after-home).
When the corrected peak and two neighbors rose together but the third
neighbor fell short, the screen stayed clear. We compared the next scan
with the last clear reading before that disturbance.

### Three cells returning to zero just before a tap

We used four groups of three electrodes on each of three recorded Lite
taps. Each column counts placements out of 12. A tap can start early
and still register during the reference interval.

| Disturbed scans | Previous taps | New taps | Previous early starts | New early starts |
|---|---:|---:|---:|---:|
| One | 3 | 12 | 2 | 2 |
| Two | 0 | 4 | 0 | 4 |
| Three | 0 | 0 | 0 | 0 |

With one disturbed scan, reports inside the tap rose from 15 to 52
of 56 reference scans. Adding simultaneous center contact to the
Home pulse gave identical results. All four taps recovered after two
disturbed scans started one scan early. Returning all four electrodes
to zero gave the same results under both rules.

### Where the early reports occurred

Across 29,115 simulated windows before and after the taps, the new rule
reported activity in eight windows, up from four. Every one ended on
[scan 590 of experiment 94](examples/distant-lifts-a4lite.log.gz).
The original peak against the untouched baseline rose from 21 to 61 to
491 counts on scans 589–591. The reference tap starts at 180 counts,
so scan 590 counts as early. These simulations cannot establish when
the finger first touched the glass. Disturbing the readings only
after lift produced no reports.

### Disturbing both ends of the same tap

We replayed 45 combinations with the same electrodes disturbed
before and after the tap. The previous rule extended one tap. The
new rule extended five, including that one. All five started at
scan 590 and ended on 596 instead of the reference interval 591–595.

Disturbing scans 589 and 590 let the new rule carry scan 588 through
the tap. At 596, an uncorrected neighbor rose exactly 24 counts
relative to that older reading, enough to continue reporting contact.
With disturbance only after lift, the reference was scan 590 and
the strongest such rise was at most 11.5 counts. Testing each end
separately missed this interaction.

The 97 original starts, 4,834 recorded Home flags and earlier Home
timing comparisons stayed unchanged. The shorter tap after a long
Home press remains unresolved.

## 107. Can recovery report a touch when no retap follows?

**All 3,924 recorded scans after lift were clear. Both replay rules
could produce a false touch when we forced four corrected electrodes
back to zero together.** Keep the firmware unchanged.

### Recorded lifts

Rounds 1, 4 and 5 in [experiment 90](examples/grid-lifts-a4lite.log.gz)
and [experiment 94](examples/distant-lifts-a4lite.log.gz) ended after
the center finger lifted. The [every-scan check](#105-can-a-neighbor-reject-rebounds-after-home)
and the [partial-rise rule](#106-can-a-partial-rise-preserve-the-next-tap)
matched the recorded silence. Adding a one-scan Home pulse before
lift left the screen clear and the corrections unchanged.

### Simulated returns to zero

The [sweep](docs/experiments/startup.md#107-check-lifts-without-a-retap)
used each recording’s own corrections. Both rules gave the same counts.
Round 1 in each experiment had no distant correction. The nearby rule
still corrected four electrodes in each of those rounds.

| Recovery path | Windows per condition | Active without Home | Active with Home |
|---|---:|---:|---:|
| Nearby only, two rounds | 57,240 | 0 | 0 |
| Distant, four rounds | 70,506 | 1,962 | 0 |

Every positive result came from round 5 of experiment 94. Returning
electrodes 62, 67, 72 and 77 together triggered a report on every
disturbed scan across all 655 one-scan, 654 two-scan and 653
three-scan placements. Every smaller group stayed clear.

Without Home, the corrected peak and its three corrected neighbors
could confirm one another. After Home, an uncorrected neighbor also
had to rise by 24 counts. Its largest rise at onset was 14. The
difference comes from that extra check in replay. The experiment
does not establish how often four electrodes rebound together on a
reader.

## 108. Can distant recovery require an uncorrected neighbor?

**Both thresholds rejected all 1,962 simulated false touches from
[experiment 107](#107-can-recovery-report-a-touch-when-no-retap-follows).
Requiring 24 counts also lost a marked A4 tap after a simulated bottom
contact. At 15 counts that tap survived by a single count over the
strongest idle disturbance.** Keep the firmware unchanged.

The [offline comparison](docs/experiments/startup.md#108-check-distant-recovery-without-home)
changed only extra reports from distant recovery without Home.
All 97 original starts agreed, including 4,834 recorded Home flags.
Both reference rules kept 12/12 Lite retaps (68/70 scans) and 12/14
marked A4 retaps (44/52 scans) on unmodified input. There were no
spontaneous reports after lift in the six no-retap trials.

### A narrow gap on the marked A4

With a simulated bottom pulse at startup, only [marked A4 trial 5](examples/follow-touch-a4.log.gz)
changed. All eight neighbors of the peak on electrode 82 were recorded.
The strongest uncorrected neighbor rose 17, 21, 15 and 22 counts on
scans 138–141 against the previous rule’s clear reference.

| Required rise | Active scans in that tap | False windows in the affected Lite group |
|---|---:|---:|
| None | 4 | 1,962 |
| 14 | 4 | 3 |
| 15 | 4 | 0 |
| 16 | 2 | 0 |
| 24 | 0 | 0 |

The full sweep at 15 and 24 stayed clear in all 127,746 windows per
threshold. We chose 15 after seeing these recordings. The one-count
gap needs independent validation.

### Disturbances on both sides of a tap

In 30 simulations without Home, a prior bottom touch left distant
recovery responsible for the next tap. Each entry gives the number
of trials with the specified activity. The last column requires a
report inside the reference interval and none before or after it.

| Reference rule | Required rise | Early | In tap | Late | In tap only |
|---|---:|---:|---:|---:|---:|
| Every scan | None | 8 | 8 | 8 | 0 |
| Every scan | 24 | 4 | 5 | 1 | 1 |
| Every scan | 15 | 4 | 5 | 5 | 0 |
| Partial rise | None | 12 | 18 | 13 | 5 |
| Partial rise | 24 | 8 | 15 | 5 | 7 |
| Partial rise | 15 | 8 | 15 | 10 | 5 |

Both thresholds lost activity inside three taps. In all three the old
rule had reported a continuous touch through the disturbances on both
sides. Neither threshold removed a tap that previously stayed within
its reference interval.

In the other 15 simulations without Home, ordinary recovery already
reported the disturbances. All 15 started early and ended late under
every variant. Adding Home left all 45 [paired controls](#106-can-a-partial-rise-preserve-the-next-tap)
unchanged because they already required 24 counts.

## 109. Do real readings resemble the simulated rebounds?

**No corrected electrode reached 180 outside a reference tap in
15,168 scans with a correction in effect.** The highest value was
54, just after a Lite tap. Keep the simultaneous returns to zero
as stress tests. Prioritize the recorded short-gap misses before
tuning the neighbor threshold further.

### How close did four electrodes come to zero?

In [Lite experiment 94, round 5](examples/distant-lifts-a4lite.log.gz),
forcing electrodes 62, 67, 72 and 77 to zero together had triggered
[1,962 simulated false touches](#107-can-recovery-report-a-touch-when-no-retap-follows).
The closest recorded group was on scan 991. Its readings relative to
held startup were −441, −439, −420 and −426. Even the closest scan
would have required a change of 441 counts on one cell.

The [measurement](docs/experiments/startup.md#109-measure-recorded-rebounds)
uses the largest absolute reading in each group. A smaller distance
means all four cells were closer to zero together. Shared rise is
the largest increase made by **all four** cells over the same one
to three scans after subtracting common movement. Distance and rise
are independent extremes. The peak column includes all corrected
electrodes, even when fewer than four were available.

| Reader and interval | Scans with correction | Highest corrected value | Scans with four-cell groups | Closest distance | Largest shared rise |
|---|---:|---:|---:|---:|---:|
| Lite, no retap | 3,894 | 10 | 1,932 | 441 | 8 |
| Lite, quiet around retap | 7,642 | −15 | 3,825 | 493 | 15 |
| Lite, three scans before tap | 36 | 51 | 18 | 418 | 45 |
| Lite, tap | 70 | 737 | 38 | 80 | 313 |
| Lite, three scans after tap | 36 | 54 | 18 | 452 | −5 |
| A4, no retap | 2,421 | −12 | 1,218 | 431 | 14 |
| A4, no retap after edge reports | 801 | −39 | 401 | 459 | 5 |
| A4, quiet around retap | 288 | −44 | 82 | 369 | 7 |
| A4, three scans before tap | 17 | −6 | 6 | 300 | 48.5 |
| A4, tap | 41 | 629 | 11 | 105 | 201.5 |
| A4, three scans after tap | 33 | 46 | 9 | 298 | −2 |

In quiet intervals and no-retap trials, the largest shared rise was
18 counts for three cells and 15 for four. These describe corrected
groups. The [15-count check](#108-can-distant-recovery-require-an-uncorrected-neighbor)
measures a different signal on an uncorrected neighbor.

### What still needs work?

Of 52 marked A4 tap scans, 11 had no correction yet. Both fully missed
[centered retaps](examples/centered-retaps-a4.log.gz) ended on scan
132. The first correction became usable on 139 in trial 4 and 138 in
trial 8. A check applied only to corrected reports cannot recover
either tap. Trial 6 registered three scans without a correction.

These are replay measurements of 48 recorded starts. They cover
short periods after lift. A large disturbance could itself cross
the reference threshold, so these results cannot establish a false
touch rate. The [no-retap controls](#83-can-a-lift-alone-look-like-a-retap)
are the strongest evidence about release alone.

## 110. Can four stable scans recover both centered taps?

**Yes in replay.** Waiting for a fifth stable scan missed both
[marked A4 taps](examples/centered-retaps-a4.log.gz). Using the first
four scans for a temporary correction recovered all seven reports.
A strong simulated disturbance can still look like a tap. Keep this
in the lab.

### Which reports changed?

The [comparison](docs/experiments/startup.md#110-recheck-the-four-scan-gap)
covered 97 starts and 48,892 scans. Both new checks raised clean
retaps from 83 to 85 of 91. Their only additions were scans 130–132
in centered trial 4 and 129–132 in trial 8. Neither changed Home,
persistent corrections or any existing screen report, including
[trial 7 scan 797](examples/second-retaps-a4.log.gz), which a permanent
switch to four scans lost.

The first check looks for several electrodes rising together. The
second also requires a rising neighbor without a correction to reach
116 counts above background at onset and 64 thereafter. The lower
continuation threshold matters on the last scan of trial 8.

| Centered trial | Neighbor at onset | Neighbor on subsequent scans |
|---|---:|---|
| 4 | 148 | 170.5, 150 |
| 8 | 137 | 151, 157, 83 |

Raising electrode 52 by five counts at onset in trial 8 still gave
four reports with either check. That change lost the entire tap in
[experiment 81](#81-why-did-the-four-scan-retap-disappear).

### What can fool the check?

Replace the tap in trial 8 with electrodes 52 and 57 at −128 and
raise 62 and 67 together from the last clear scan. Rises alone
accepted even +64. The level check rejected +143 and +194, then
reported every injected scan at +195. At that boundary the strongest
qualifying neighbor moved from 115.5 to 116.5 above background.
The same boundary held for one and four injected scans.

The stricter check also gave up seven reports that rises alone added
in two artificially shortened gestures. The two real taps provide
little evidence about how well the level check generalizes.

### What stayed the same?

- All 16 marked A4 lift controls stayed clear after lift. Across the
  18 full-grid Lite recordings, all three versions reported 48 of
  70 reference tap scans.
- All 90 [paired simulations](#106-can-a-partial-rise-preserve-the-next-tap)
  matched ordinary five-scan recovery. Without Home, the 45 simulations
  produced 30 early, 75 in-tap and 45 late reports in total. With Home,
  the other 45 produced none, even during the taps. The temporary
  correction had no opportunity left when those disturbances arrived.
  These runs check for regressions. They do not test the separate
  recovery paths that pause during other touches.

## 111. Does the four-scan rule transfer to Lite taps?

**The 116-count cutoff missed all four tap shapes that needed
recovery in the isolated test.** Rises alone detected all four,
but [experiment 110](#110-can-four-stable-scans-recover-both-centered-taps)
showed that a simulated disturbance could also pass that check.
Keep both rules in replay.

### What happened with the original history?

The twelve [Lite recordings](docs/experiments/startup.md#111-shorten-lite-retap-gaps)
had 198–253 clear scans between lift and retap. All three rules
detected nine taps and 48 of 70 tap scans at those timings. These
are projections using ordinary five-scan recovery as the comparison.
The later recordings used a different program on the controller.

We then shortened the gaps to four, five or six scans while keeping
each tap on its original sensor bank. Only **one** retap could use
the temporary correction immediately.

- Earlier screen activity had already closed recovery in ten starts.
  Six included a bottom tap and four had center activity during
  a firmer hold or slide.
- In [experiment 96](examples/distant-movement-a4lite.log.gz) round 1,
  moving the tap to the first opportunity would have removed 249 scans
  and swapped banks. Removing 248 put it one scan too late.
- In round 6, removing 200 scans moved the tap from scan 593 to 393,
  immediately after the decision on 392. Rises alone recovered the
  first five of six scans. The strongest qualifying neighbor reached
  only 33 counts above background. The level check missed the tap.

### What if all twelve shapes had a chance to qualify?

Start replay with just the four stable scans before each shortened
tap. This deliberately removes earlier contacts and decisions. The
table counts missed, partial and complete taps, then detected scans
out of 70. A partial tap has at least one report but misses some scans.

| Full grid | Rule | Missed | Partial | Complete | Scans |
|---|---|---:|---:|---:|---:|
| Shortened, history kept | Five scans | 4 | 5 | 3 | 40 |
| Shortened, history kept | Rises | 3 | 6 | 3 | 45 |
| Shortened, history kept | Rises and level | 4 | 5 | 3 | 40 |
| Isolated | Five scans | 4 | 5 | 3 | 40 |
| Isolated | Rises | 0 | 5 | 7 | 65 |
| Isolated | Rises and level | 4 | 5 | 3 | 41 |

On the four missed shapes, the qualifying neighbors reached 17, 59,
68 and 33 counts at onset. The level check gained one scan on an
already detected tap. No replay produced a split tap, an early report
between lift and tap, a delayed release or a Home report. These are
artificial timing changes. They cannot show how a real finger would
affect the sensors so soon after lift.

### What did four rows hide?

Restricting replay to four rows hid the activity that closed recovery
in five starts. At the original timings this raised apparent detection
from 9 to 11 taps and from 48 to 57 scans. In the isolated test the
four rows and full grid agreed on every tap scan under every rule.
The difference came from losing earlier contact history.

## 112. Can a bottom tap also interrupt recovery on the marked A4?

**Yes.** In two trials the bottom tap closed recovery while the
center finger was still down. Replaying the same center readings
without the bottom reports restored both missed retaps. Two control
retaps also failed, so a bottom tap explains only some misses.

The [idle check](examples/second-contact-idle-a4.log.gz) passed all
11 bands with a peak of 31 against 180. All four pairs in the
[gesture recording](examples/second-contact-a4.log.gz) met the
[Lite matching criteria](docs/experiments/startup.md#87-pair-center-retaps-with-a-second-contact).
The RAM probe used the experimental second-lowest calibration with
ordinary five-scan recovery. It counted screen reports before finger
tracking. These results describe held starts on one marked A4.

### Which taps registered?

Each cell counts active scans during the retap divided by scans in
the untouched reference. The last column replays the [distance rule](#86-does-distance-protect-recovery-from-a-second-touch)
on the recorded center rows using the observed bottom reports.

| Pair | Control and bottom trials | Control | After bottom tap | After bottom tap in replay |
|---|---|---:|---:|---:|
| 1 | 1 and 2 | 1/3 | 0/6 | 4/6 |
| 2 | 4 and 3 | 3/6 | 0/5 | 5/5 |
| 3 | 5 and 6 | 0/6 | 0/6 | 0/6 |
| 4 | 8 and 7 | 0/5 | 1/4 | 1/4 |

Each bottom tap closed recovery on its first report. On trials 2 and
3 the center retap peaked on electrode 62, the same one held during
startup. The controller peaked at 102 and 128 against untouched peaks
of 314 and 365. The distance rule corrected the center on scans 363
and 362 respectively. Omitting the bottom reports in ordinary replay
gave the same corrections and tap peaks. No control response changed.
There were no Home reports or extra reports after lift.

### Why did three retaps still fail in replay?

- **Trial 5, control.** The controller corrected electrodes 62 and 67.
  The retap peaked on neighboring 57, which retained 148 counts of
  bias on that scan. Its reference peak of 292 became 144, below 180.
- **Trials 6 and 8, bottom and control.** Only one recorded electrode
  qualified in any five-scan window between lift and retap, 57 in
  trial 6 and 62 in trial 8. Screen recovery needs two. Removing the
  bottom reports in trial 6 still gave no correction.

The [Lite](#87-can-a-real-bottom-tap-interfere-with-a-center-retap)
also missed a same-spot retap after bottom contact. Both experiments
recorded only four center rows plus bottom reports. The [replay](docs/experiments/startup.md#112-pair-center-retaps-on-the-marked-a4)
cannot establish how a different controller program would respond
to the full grid. Keep the release unchanged.

## 113. Does second-lowest calibration work on the A4 Lite?

**The Lite detected eight first and edge taps and all ten retaps.**
Both held starts recovered after lift. Two subsequent holds started
one scan late. Neither split. These USB tests used the experimental
[second-lowest of eight readings per bank](firmware/combined_second.s)
and ordinary five-scan recovery.

### How quickly was touch ready?

| Lite calibration | Median reset to first report | p95 | Highest idle screen peak |
|---|---:|---:|---:|
| [Mean of 32](examples/starts-idle-a4lite.log.gz) | 1,813.92 ms | 1,814.74 ms | 26 |
| [Mean of 8](examples/starts-short-idle-a4lite.log.gz) | 924.72 ms | 925.32 ms | 34 |
| [Second-lowest of 8](examples/starts-second-idle-a4lite.log.gz) | 925.59 ms | 926.39 ms | 42 |

Each run timed 30 controller resets at 100 kHz. With second-lowest,
median upload took 272.37 ms. All 3,905 reports were clear and the
recovery window closed at scan 1,041. GPIO9 stayed quiet for another
120.19 seconds while the counter advanced to 7,517. The [retap
recorder](examples/second-idle-a4lite.log.gz) also passed its own
30 resets and full idle window.

### What happened during contact?

[Two rounds](examples/first-taps-second-touch-a4lite.log.gz) of gentle
center, left, right and bottom taps produced eight continuous contacts
with releases and no Home reports or cancellations. First contact came
3.29 and 3.07 seconds after readiness. These taps did not overlap
calibration.

| Held through reset | Correction after lift | Channels | Continuous overlap |
|---|---:|---|---:|
| [Home](examples/starts-second-home-a4lite.log.gz) | Scan 210 | 140 | 276 scans |
| [Screen center](examples/starts-second-center-a4lite.log.gz) | Scan 210 | 67, 72, 77 | 281 scans |

Both starts stayed clear until retouch. Each remaining finger kept
its ID after the first lift and released cleanly.

### Did the next hold split?

The [retap probe](examples/second-retaps-a4lite.log.gz) reported every
scan of the six quick retaps (24/24, gaps of 6–8 scans) and the four
after longer holds (34/34, gaps of 102–118). Each tap produced one
uninterrupted contact without early or late points or Home activity.

Before each reset the probe also checked 16 scans of the new hold
using the preceding calibration. Eight holds covered all 16 scans.
Holds 3 and 6 missed only the first scan. On electrode 67 the
untouched reference peaked at 218 and 226, while the corrected
readings were 153 and 156, below 180. The next scans reached 487
and 472. On the [marked A4](#63-does-second-lowest-calibration-preserve-quick-retaps)
one hold split after the controller left electrode 67 uncorrected.
On the Lite that electrode had a correction in both cases.

The [retap comparison](docs/experiments/startup.md#113-check-second-lowest-calibration-on-the-lite)
measures screen points before tracking on one reader. The shortest
gap was six scans. Shorter gaps, interference from a second touch
and overnight stability remain separate checks. The release still
uses 32 readings per bank.

## 114. Which recovery rules work together?

**Keep the release unchanged.** Guard recovered all 12 full-grid
Lite retaps and kept the no-retap recordings quiet. It still missed
two marked A4 retaps after bottom contact. The only combination that
repaired the split hold also turned a simulated disturbance into
111 consecutive screen reports.

### Recorded contacts

Each cell counts continuous retaps with no extra reports in the
surrounding check. Parentheses show active scans within those
reference windows, including taps with extra reports.
The [replay](docs/experiments/startup.md#114-compare-recovery-combinations)
scores screen presence before tracking. The groups overlap and
should be read separately.

| Rule | Earlier taps (91) | Lite full grid (12) | Lite after bottom (3) | A4 after bottom (4) |
|---|---:|---:|---:|---:|
| Five | 83 (1,771) | 9 (48) | 2 (8) | 1 (1) |
| Distance | 83 (1,771) | 11 (58) | 3 (13) | 3 (10) |
| Guard, Partial or Lower | 83 (1,772) | 12 (68) | 3 (13) | 2 (6) |
| Level or Rise | 85 (1,779) | 12 (68) | 3 (13) | 2 (6) |
| Settle | 86 (1,784) | 12 (68) | 3 (13) | 2 (6) |

Guard covered 68 of 70 Lite grid scans. Ten taps were complete and
two started or ended short. Without the bottom tap every rule detected
three of three Lite and two of four A4 controls.

On the earlier 59 setup holds, Five gave 57 full holds, one short
and one split. Only Settle gave 59 full holds. All rules preserved
[experiment 113](examples/second-retaps-a4lite.log.gz)'s 58/58 tap
scans and the two one-scan delays in its ten setup holds. The five Home
overlap recordings and 16 marked lift controls matched the recorded
reports. All six Lite lifts without a retap stayed quiet after lift.

### Why did Guard lose a marked A4 tap?

In [trial 2](examples/second-contact-a4.log.gz) Distance recovered
four of six scans. On scan 488 the untouched reference reached 263
but the corrected peak was only 152. Guard treated that scan as
clear. By scan 489 the peak reached 196, above 180. The rise after
subtracting common drift was now just 42 against a required 64.
Lowering the separate neighbor cutoff from 24 to 15 could not help.

Measured from scan 487 instead, the peak rose 299 and the three
strongest neighbors rose 192, 124 and 76. Test whether keeping that
earlier reference for one scan can preserve the onset without
accepting extra reports before or after the tap.

### Simulated changes

- With [shortened Lite gaps](#111-does-the-four-scan-rule-transfer-to-lite-taps),
  Rise recovered 10/12 taps (51 scans). Removing the earlier history
  raised that to 12/12 (65 scans). Level gave 9/12 and 8/12.
- After a simulated bottom pulse, Lower gained one marked tap over
  Partial (12/14 versus 11/14). In 45 paired disturbances without Home
  it also raised late reports from 50 to 55. Partial gave seven clean
  taps against Guard's one, but produced 38 early and 50 late scans
  against Guard's 34 and 46.
- Returning four electrodes to zero during a quiet lift produced three
  reports with Distance. Guard and Partial stayed quiet. Rise accepted
  all four scans of a +64 disturbance. Level rejected it but accepted
  all four at +195. Settle also accepted the entire 111-scan disturbance
  after a retap.

These are deliberate stress cases. [Measured rebounds](#109-do-real-readings-resemble-the-simulated-rebounds)
were much smaller. No new controller code ran on either reader.

## 115. Can a rise below threshold recover the marked retap?

**Yes, on the recorded tap.** Keeping one older reference restored
scans 489–492 in [marked A4 trial 2](examples/second-contact-a4.log.gz).
Detection after a bottom tap went from two to three of four trials.
The strongest check had only three counts of margin on one neighbor.
Keep this in replay until we have independent examples.

### What changed on the recordings?

[Guard](#114-which-recovery-rules-work-together) saw a corrected
peak of 152 on scan 488 and treated it as clear. When that peak
crossed 180 on scan 489, the rise from 488 was too small. Comparing
with scan 487 recovered four of the six tap scans. The first and
last stayed below threshold. No report was backdated.

Three variants checked that the same peak was already rising on
488. Across the entire experiment 114 comparison, including the
shortened gaps and 90 paired disturbances, **only those four
reports changed** for each variant. This preserved all 12 Lite grid
taps (68/70 scans), the Home and release controls, and the existing
misses and split hold. Retrying without checking the earlier rise
added four early and four late reports across the paired disturbances.

### How much evidence was there?

| Electrode | Role | Rise to 488 | Rise to 489 |
|---|---|---:|---:|
| 62 | Corrected peak | 256 | 42 |
| 67 | Uncorrected neighbor | 163 | 28 |
| 52 | Uncorrected neighbor | 96 | 27 |
| 57 | Uncorrected neighbor | 62 | 13 |

These rises exclude common movement. Two neighbors rose by at
least 24 on both steps. Reducing electrode 52 by three counts on
scan 489 kept all four recovered reports. Reducing it by four lost
all four with the two-neighbor rule.

### Could a disturbance do the same?

We imposed the same two peak levels on a [quiet Lite lift](examples/distant-lifts-a4lite.log.gz)
and varied the uncorrected neighbors. The table counts false scans
out of three. Results were identical with and without a Home pulse.
Guard stayed quiet throughout.

| Added neighbor movement, first then later | Retry | Onset | Continuing | Two |
|---|---:|---:|---:|---:|
| None | 0 | 0 | 0 | 0 |
| One, 0 then 64 | 3 | 0 | 0 | 0 |
| One, 32 then 32 or 64 then 64 | 3 | 3 | 0 | 0 |
| One, 32 then 64 | 3 | 3 | 3 | 0 |
| Two, each 32 then 64 | 3 | 3 | 3 | 3 |

The [simulation](docs/experiments/startup.md#115-test-a-rise-below-threshold)
deliberately makes four corrected electrodes rise together. The
[earlier quiet recordings](#109-do-real-readings-resemble-the-simulated-rebounds)
never reached these levels. The table shows what can fool a rule,
without estimating how often that happens on a reader.

## 116. Does the older reference help on fresh A4 retaps?

**No additional tap in this recording.** All three detected taps
started below 180 and then crossed it without help. None of the three
misses repeated [experiment 115](#115-can-a-rise-below-threshold-recover-the-marked-retap)'s
weak crossing. This leaves too little evidence to add that fallback
to the controller.

The [marked A4 recording](examples/grid-onsets-a4.log.gz) used ordinary
five-scan recovery after a finger was held through calibration. All
three pairs matched by location. The untouched calibration provides a
separate reference for each round. These six deliberately gentle
retaps measure recovery from held startup on one reader.

| Round | Bottom tap | Reference peak | Live screen levels during retap | Active scans |
|---|---|---:|---|---:|
| 1 | No | 198 | 122 | 0/1 |
| 2 | Yes | 282 | 152, 182, 196, 185 | 3/4 |
| 3 | Yes | 213 | 127, 119, 123 | 0/3 |
| 4 | No | 280 | 147, 175, 205, 205, 137 | 2/5 |
| 5 | No | 376 | 120, 256, 289, 310, 311, 265 | 5/6 |
| 6 | Yes | 369 | 31, 78, 93, 77 | 0/4 |

Guard and all four experiment 115 variants reproduced the live
counts, 10 of 23 reference scans. There were no early, late, split
or Home reports. Both lift-only controls stayed quiet after lift.
Both [idle windows](examples/grid-onsets-idle-a4.log.gz) reached
scan 1,041 without a report.

### Why did three taps disappear?

- Round 1 lasted one reference scan. Electrode 67 still had 76 counts
  of bias after correction. Its peak of 122 could never trigger a retry.
- In round 3 only electrode 67 qualified for correction in the stable
  windows between lift and retap. Recovery needs two screen electrodes.
  The retap peaked on neighboring 62.
- In round 6 the bottom tap closed ordinary recovery. Replaying Distance
  corrected electrodes 62 and 67 and recovered all four scans. On scan
  605 the corrected peak jumped from −41 to 202. After subtracting common
  movement the three largest neighbor rises were 82, 75 and 28. Guard
  required 32 on the third. The previous scan was already clear, so
  looking back an extra scan did not help.

In a separate [replay](docs/experiments/startup.md#116-record-gentle-retaps-on-the-marked-a4),
the existing [partial-rise rule](#106-can-a-partial-rise-preserve-the-next-tap)
kept the reference from scan 604 after the failed check on 605. It
recovered scans 606–608 with a clean release. This is one measured
gain. The extra reports under [simulated disturbances](#114-which-recovery-rules-work-together)
still matter when deciding whether to use it.

## 117. Can an uncorrected neighbor confirm a partial rise?

**Both checks recovered the marked A4 tap. Neither ruled out a
delayed disturbance.** Keep this in replay. The real gain comes
from one tap during recovery from a held start.

### Recorded contacts

In [round 6](examples/grid-onsets-a4.log.gz), the third neighbor
rose 28 counts on scan 605, short of the required 32. Electrode 57
had no correction and rose 82 counts. Requiring an uncorrected
neighbor to rise by either 24 or 64 therefore allowed the controller
model to keep scan 604 as its reference for one more decision.

Both rules recovered scans 606–608 and released on time. That raised
detection from 3/6 to 4/6 gentle retaps on the marked A4, with 13/23
active scans. The two other misses stayed below threshold. Every
other recorded screen decision matched [Guard](#114-which-recovery-rules-work-together),
including all lift-only and Home controls on the two readers.

### Simulated disturbances

Each row covers the same 45 placements without Home and another
45 with Home. A clean tap has one continuous run with no early or
late reports. Early and late columns count scans across all 90.

| Rule | Clean without Home | Clean with Home | Early | Late |
|---|---:|---:|---:|---:|
| Guard | 1 | 3 | 38 | 47 |
| Partial | 7 | 12 | 46 | 55 |
| Witness24 | 3 | 5 | 38 | 47 |
| Witness64 | 1 | 3 | 38 | 47 |

Neither new check lost any Guard report. The four extra clean
cases for Witness24 all used the **same Lite tap** in [94, round 3](examples/distant-lifts-a4lite.log.gz).
Two electrode groups disturbed scan 590, each with and without Home.
The largest uncorrected neighbor rise was 28. Witness24 retained the
reference and restored scans 591–595. Witness64 dropped it. Both
checks stayed quiet in all 12 [two-step controls](#115-can-a-rise-below-threshold-recover-the-marked-retap).

### What still fooled the checks?

We changed a [quiet Lite lift](docs/experiments/startup.md#117-check-neighbor-support-before-retaining-a-partial-rise)
to cross 180 immediately, then strengthened the third neighbor one
scan later. Results were identical with and without a Home pulse.

| Artificial signal | Guard | Partial | Witness24 | Witness64 |
|---|---:|---:|---:|---:|
| Three corrected electrodes, one uncorrected neighbor | 0 | 3 | 3 | 0 |
| Two corrected electrodes, two uncorrected neighbors | 0 | 3 | 3 | 3 |

These are false scans in four-scan simulations. The corrected peak
stayed at 202. In the measured A4 tap it rose from 202 to 282 on
the second scan. Check that difference before changing the firmware.

## 118. Does peak growth confirm a partial rise?

**A rising peak still allowed false touches, and a real tap could
start while the peak fell.** Keep the firmware unchanged.

We repeated [experiment 117](#117-can-an-uncorrected-neighbor-confirm-a-partial-rise)
with one extra check on Witness24. Grow1 and Grow64 require the
corrected peak to increase by at least 1 or 64 counts on the next scan.

### What changed on the readers’ recordings?

- On the [marked A4](examples/grid-onsets-a4.log.gz), the corrected
  peak rose from 202 to 282. Both checks kept scans 606–608 in round
  6 and released on time. Both detected 4/6 taps (13/23 scans). The
  two lift-only controls stayed quiet.
- In four simulations using [Lite 94, round 3](examples/distant-lifts-a4lite.log.gz),
  the disturbance ended just as the finger landed. The peak fell
  from 571 to 426. Both rules lost all five scans (591–595) that
  Witness24 recovered in each simulation. These are four variations
  of one measured tap.
- Across the 90 paired disturbances both rules matched Guard, with
  four clean taps, 38 early scans and 47 late scans. Across the
  entire 114–116 replay each added only the three marked A4 scans
  and lost no Guard reports.

### Can a rising disturbance pass?

Yes. We [raised electrode 67](docs/experiments/startup.md#118-test-peak-growth-after-a-partial-rise)
on the second scan of the delayed disturbance. Each row gives false
scans per four-scan window. Both electrode groups gave identical
results with and without Home.

| Peak increase | Guard | Witness24 | Grow1 | Grow64 |
|---|---:|---:|---:|---:|
| 0 | 0 | 3 | 0 | 0 |
| 1 or 63 | 0 | 3 | 3 | 0 |
| 64 or 80 | 0 | 3 | 3 | 3 |

The 80-count step matches the measured A4 increase. Raising the
minimum past that would also reject the tap. A separate signal worth
testing is whether multiple neighbors rise together on the second
scan, even when the peak falls.

## 119. Can rising neighbors confirm a retap when the peak falls?

**Two neighbors rising by 24 counts kept both retaps and rejected
all 20 delayed disturbances from experiment 118.** Adding a 40-count
step on one more electrode produced three false scans per window.
These broader disturbances are simulations. We have no estimate of
how often they occur on a reader. Keep the firmware unchanged.

### Recorded and disturbed taps

On the [marked A4](examples/grid-onsets-a4.log.gz), the three largest
neighbor rises on scan 606 were 53, 43 and 17 after subtracting common
movement. Only Two24 kept scans 606–608. Both lift controls stayed
quiet. The two misses below threshold remained.

On [Lite 94/3](examples/distant-lifts-a4lite.log.gz), the simulated
disturbance ended as the real tap began. The peak fell from 571 to
426, but three neighbors rose by at least 64. All three checks kept
scans 591–595 in each of the four variations of this single tap.

| Rule | Marked retaps (scans) | Clean paired cases without Home | With Home |
|---|---:|---:|---:|
| Guard | 3/6 (10/23) | 1/45 | 3/45 |
| Two24 | 4/6 (13/23) | 3/45 | 5/45 |
| Three24 | 3/6 (10/23) | 3/45 | 5/45 |
| Two64 | 3/6 (10/23) | 3/45 | 5/45 |

Across the [114–116 replay](#114-which-recovery-rules-work-together),
no check lost a Guard report. The 90 paired cases still had 38 early
and 47 late scans for each rule.

### Broader disturbances

The [quiet Lite lift](docs/experiments/startup.md#119-test-neighbor-growth-after-a-partial-rise)
gave the same results for both electrode groups with and without Home.
Counts are false scans per four-scan window.

| Extra change from scan two | Windows | Guard | Two24 | Three24 | Two64 |
|---|---:|---:|---:|---:|---:|
| None (118) | 20 | 0 | 0 | 0 | 0 |
| Add 40 on 63 | 8 | 0 | 3 | 0 | 0 |
| Add 80 each on 63 and 73 | 8 | 0 | 3 | 3 | 3 |

The stricter checks gave up the marked tap and still accepted the
widest disturbance. Measure how often neighboring electrodes rise
together after real lifts before choosing another threshold.

## 120. How often do neighbors rise together after real lifts?

**One of 16,618 quiet scans reached the two-neighbor cutoff. Neither
Guard nor Two24 reported a touch there.** The only partial retry in
these 26 recordings occurred during a real retap on the marked A4.

### Screen-wide check

We counted a scan once if any screen electrode had two physical
neighbors rising by at least 24 counts after subtracting common
movement. The maximum is the largest second-neighbor rise anywhere
on the panel. The [replay](docs/experiments/startup.md#120-measure-neighboring-rises-after-real-lifts)
also checks the original hold location separately.

| Interval | Marked A4 hits/scans | Maximum | Lite hits/scans | Maximum |
|---|---:|---:|---:|---:|
| First eight after either lift | 0/112 | 11 | 0/240 | 20 |
| Quiet before a retap or after a lift alone | 0/2,709 | 14 | 1/6,322 | 24 |
| Last eight before a retap | 0/48 | 23 | 10/96 | 86 |
| Reference retap | 8/23 | 136 | 33/70 | 511 |
| Quiet after a retap | 0/2,541 | 16 | 0/5,046 | 23 |

The quiet exception was [Lite 90/1](examples/grid-lifts-a4lite.log.gz),
scan 579. Neighbors 52 and 57 of the held electrode 67 rose by 25
and 24. The untouched reference peaked at 35 against a contact
threshold of 180. All ten Lite approach hits came exactly one scan
before the reference contact began. Eight also met the cutoff around
the held electrode.

### Which readings would become touches?

Neither replay rule produced a screen report outside the reference
retaps after lift. No extra contact was even proposed in those
intervals. The [broader simulations](#119-can-rising-neighbors-confirm-a-retap-when-the-peak-falls)
forced a corrected peak of 202 before the neighbors rose. The one
quiet coincidence lacked that preceding proposal.

On [A4 round 6](examples/grid-onsets-a4.log.gz), Two24 retried on
scan 606, with a second-neighbor rise of 43 at the held location.
It kept scans 606–608, raising coverage from 10 to 13 of 23 retap
scans. Both rules covered 68 of 70 on the Lite. These short held-start
recordings establish one recovery gain and cannot estimate a daily
false-touch rate. Keep the firmware unchanged and check the same
rule on independent gentle retaps.

## 121. Do gentle Lite retaps need the partial retry?

**Guard detected all six Lite retaps in replay. Two24 had no
opportunity to retry.** Ordinary five-scan recovery on the reader
missed one tap. Guard recovered it and detected two other taps
earlier, by two scans in round 3 and four in round 6. Keep the controller firmware unchanged.

Both [idle starts](examples/grid-onsets-idle-a4lite.log.gz) ran
through scan 1041 with no screen or Home reports. The two screen
peaks were 39 and 38 against a threshold of 180.

### After a held start

All three pairs matched by location in the [eight Lite rounds](examples/grid-onsets-a4lite.log.gz).
The untouched calibration defined each retap independently. Counts
are active scans during that reference contact.

| Round | Bottom tap | Reference peak | Reference scans | Live Five | Guard | Two24 |
|---|---|---:|---:|---:|---:|---:|
| 1 | No | 525 | 6 | 5 | 5 | 5 |
| 2 | Yes | 587 | 6 | 0 | 6 | 6 |
| 3 | Yes | 757 | 6 | 3 | 5 | 5 |
| 4 | No | 776 | 7 | 6 | 6 | 6 |
| 5 | No | 675 | 6 | 6 | 6 | 6 |
| 6 | Yes | 472 | 7 | 2 | 6 | 6 |
| Total | | | 38 | 22 | 34 | 34 |

In round 2 the live screen peak reached only 41. Guard accepted all
six extra reports on scans 610–615. It also accepted 602–603 in
round 3 and 604–607 in round 6. All 12 gains followed a bottom tap.
There were no early, late, split or Home reports. Both lift-only
controls stayed quiet after release.

### What did the retry add?

The [same replay](docs/experiments/startup.md#121-repeat-gentle-retaps-on-the-a4-lite)
reproduced the one partial retry from [120](#120-how-often-do-neighbors-rise-together-after-real-lifts)
on marked A4 round 6. Two24 gained scans 606–608 there. On the Lite
every proposed extra report passed Guard immediately, so this run
cannot confirm a second gain from Two24.

The reference peaks here ranged from 472 to 776. The [marked A4
retaps](#116-does-the-older-reference-help-on-fresh-a4-retaps) ranged
from 198 to 376 under the same cues. The ranges do not overlap, so
these recordings cannot isolate a difference between the readers.

## 122. Does Guard need both correction paths?

**Take the nearby path alone into the next controller study.**
It matched every Guard screen decision across the recordings and
simulations. The distant path alone lost a complete Lite retap.
Keep ordinary reports, Home handling and the existing publication
checks. This [offline comparison](docs/experiments/startup.md#122-isolate-the-guard-correction-paths)
does not change the firmware.

### What each path recovered

Cells count retaps with one continuous response and no extra reports
in the scoring window. Parentheses give active scans during the
reference taps. Five is ordinary recovery. Far excludes electrodes
that previously reported contact and their neighbors. Near keeps
those screen electrodes eligible. Guard tries Far first.

| Recorded group | Five | Guard | Far | Near |
|---|---:|---:|---:|---:|
| Earlier Lite full grids, 12 taps | 9 (48) | 12 (68) | 11 (58) | 12 (68) |
| [Lite gentle](#121-do-gentle-lite-retaps-need-the-partial-retry), 6 | 5 (22) | 6 (34) | 6 (34) | 6 (34) |
| [Marked A4 gentle](#116-does-the-older-reference-help-on-fresh-a4-retaps), 6 | 3 (10) | 3 (10) | 3 (10) | 3 (10) |
| Earlier Lite after bottom contact, 3 | 2 (8) | 3 (13) | 3 (13) | 3 (13) |
| Earlier marked A4 after bottom contact, 4 | 1 (1) | 2 (6) | 2 (6) | 2 (6) |

Far missed scans 618–622, the entire retap in [96, round 2](examples/distant-movement-a4lite.log.gz).
It also missed scan 621 in round 3, scans 621, 622 and 626 in round 4,
and scan 611 in [94, round 6](examples/distant-lifts-a4lite.log.gz).
Of the other six scans Far lost against Guard, one came from the
91 earlier taps and five from the shortened-gap simulation. These
groups reuse recordings.

### Did the coordinates match?

Across 34 original full-grid trials Near kept all 32 reports Guard
added to Five. Their calculated positions agreed on 31. At scan 600
in 94/6, Guard selected Far at (288, 413). Near gave (315, 416),
closer to the untouched reference at (311, 420). These are sensor
coordinates before tracking. The reference uses a different
calibration of the same readings.

### What remains open?

Both single paths preserved the recorded Home overlaps and stayed
quiet after the ten full-grid lifts without retaps. All 12 ramp and
36 delayed-neighbor controls stayed quiet. In the 90 [paired
disturbances](#114-which-recovery-rules-work-together), each guarded
variant still produced 38 early and 47 late scans, versus 30 and 45
for Five. Simplifying the paths leaves that risk open.

Near avoids tracking a set of blocked screen electrodes. The replay
still computes ordinary recovery separately. Check whether one
controller state can preserve those decisions before trying it in RAM.

## 123. Can one recovery state reproduce the nearby path?

**Yes in replay.** One five-scan history, one set of corrections and
a flag recording whether recovery ever paused reproduced [Near from
experiment 122](#122-does-guard-need-both-correction-paths). The
existing checks still need the last clear screen readings.

### Why can we drop the second history?

Before the first pause both rules use identical corrections. If a
screen or Home contact arrives while recovery is still searching,
ordinary recovery closes with zero corrections. From that point the
raw screen readings give exactly the ordinary report and position.
The nearby rule can start a new five-scan check after lift. Use its
corrections only when the raw screen is clear and the proposed extra
report passes the existing rise checks.

A contact after the correction has committed does not count as a
pause. It must leave ordinary corrections in effect.

### What matched?

The [comparison](docs/experiments/startup.md#123-replay-nearby-recovery-with-one-state)
found no differences in screen presence, Home or the strongest
screen point wherever a complete grid was available.

| Inputs | Scans | Ordinary screen scans | Extra screen scans | Home scans | Positions checked |
|---|---:|---:|---:|---:|---:|
| 354 replays including simulations | 263,065 | 10,485 | 143 | 2,198 | 2,714 |
| 34 original full-grid recordings | 34,850 | 1,020 | 32 | 0 | 1,052 |

The second row is a subset of the first. Replays reuse recordings.
Applying resumed corrections to ordinary contacts would have moved
42 of the 1,020 ordinary positions on the original grids. Across
the entire comparison that shortcut would have moved 63 positions.

The 90 paired disturbances still produced 38 early and 47 late
scans. This experiment checks equivalent behavior before contact
tracking. Controller timing, two-finger tracking and interrupt
delivery remain untested for this model. Keep the release unchanged.

## 124. Can the controller pause and resume one recovery history?

**Yes on fixed inputs.** The [A4 Lite recording](examples/single-replay-a4lite.log.gz)
matched the [single-history model](#123-can-one-recovery-state-reproduce-the-nearby-path)
on all 1,151 scans for ordinary reports, strongest position, Home,
recovery state and the recorded correction groups. The probe keeps
extra reports disabled until it can verify the rise in signal.

* Home after four quiet scans restarted the five-scan wait. Channels
  62 and 67 committed on scan 27 and 72 joined on scan 28. Home
  stayed uncorrected. A separate paused search expired on scan 1041.
* With identical final inputs, a contact at channel 0 and Home gave
  (320, 480) after ordinary correction and the raw (32, 864) after
  a pause. Both reported Home. On a later zero grid only the
  ordinary case reported a point and Home.
* Twelve screen drops plus Home closed the initial search. The same
  overflow on the follow-up preserved the first two corrections.
  A corrected peak of exactly 180 blocked an addition even though
  there was no visible touch.
* In the shortened Lite retap, the probe applied all four expected
  corrections. It reported the bottom contact on scans 17–18 and
  suppressed the three proposed center reports on scans 27–29.

The fixed-input program uses 2,964 code bytes in 24 pages (3,096
bytes packed), including the input selector. Every recorded scan
finished before the next update. The shortest wait was 13,982 poll
iterations with all 140 cells active and 16,264 across the other
nine cases. These counts measure spare wait time on this Lite.

The [simulator](docs/experiments/startup.md#124-check-single-recovery-on-the-lite)
also matched contact IDs, both positions, the GPIO decision and
final shifts across ten runs of 1,025 scans. The hardware recording
checks the strongest point and Home. Live retaps, host IRQ delivery
and the cost of the rise checks remain open. The release is unchanged.

## 125. Can the controller recover a retap using neighboring rises?

**Yes on the recorded Lite retap.** On the same ten inputs as
[experiment 124](#124-can-the-controller-pause-and-resume-one-recovery-history),
only three screen reports changed. The controller restored the center
tap on scans 27–29 at (315, 510), (316, 510) and (317, 509). It
released on scan 30. Ordinary positions, Home and correction groups
stayed the same.

The [Lite recording](examples/rise-replay-a4lite.log.gz) matched
experiment 123 on all 1,235 scans across 16 fixed cases. A full rise
with only 23 units of independent support could use the previous
clear reference once. Reaching 24 on the next scan confirmed the tap.
A second miss or an incomplete rise discarded that reference. Both
tested corners rejected a weak third neighbor even with Home active.
A shared rise of 0.5 was enough to reject a borderline point.

The [probe](docs/experiments/startup.md#125-check-the-rise-criteria-on-the-controller)
occupies 3,540 code bytes in 28 pages (3,612 bytes packed), up 576
code bytes from experiment 124. The shortest wait before the next
scan was 13,875 poll iterations with all screen cells active and
15,716 during the recorded retap. Every scan finished in time.

QEMU matched the model for both contact slots, IDs, Home, the GPIO
decision and final shifts. At all 140 screen positions a peak rise
of 63 failed and 64 passed with identical neighboring support.
The hardware test injected differences after calibration. It leaves
live gesture accuracy and host interrupt delivery open. The release
program remains unchanged.

## 126. Can a recovered tap introduce another finger?

**Yes in a synthetic control.** The strongest corrected peak passes
the rise check, then the detector searches the entire corrected grid
for peaks. An isolated spike that fails the check on its own can
therefore appear as a second finger alongside a valid retap. Two
such spikes can cancel the valid contact.

### What happened in the recordings?

The [controller simulation](docs/experiments/startup.md#126-replay-complete-scans-through-contact-tracking)
matched the model on all 34,850 scans from 34 A4 and Lite recordings.
The 1,020 ordinary screen reports and 32 additional reports all used
ID 1. There were 70 release pulses, no second fingers, cancellations
or Home reports. The added scans restored four complete contacts
(90/6, 94/3, 96/2 and 121/2) and extended six others. None joined
two separate contacts.

Only one restored scan had a shifted electrode outside the winning
cell and its immediate neighbors. In [94/6](examples/distant-lifts-a4lite.log.gz)
on scan 600, setting channel 73 to 179, the highest raw reading
below threshold, gave 405 after correction. Its neighbor was at
508. The simulation still reported just (315, 416). This check
varied one channel with the others held fixed.

### What exposed the failure?

All four controls use the same four corrections after Home pauses
recovery. An isolated corrected corner reaches exactly 180 with no
rise on adjacent electrodes. The supported center reaches 220.

| Synthetic input on scan 23 | Controller report |
|---|---|
| Center alone | ID 1 at (288, 480) |
| Bottom corner alone | Clear |
| Center and bottom corner | ID 1 at (32, 864), ID 2 at (288, 480) |
| Center and both corners | Cancellation |

These controls demonstrate a possible failure without estimating
its frequency on hardware. Check secondary peaks independently
before live trials. The release remains unchanged.

## 127. How should we check weaker peaks on recovered scans?

**Try Separate in the lab controller.** Keep the strongest peak's
existing rise check. Before assigning finger IDs, check each weaker
peak for its own rise and neighboring support. Require a rise of 24
on an uncorrected neighbor and a rise of 24 on a neighbor outside
the strongest peak's 3×3 area. Different cells can meet these two
conditions. Leave ordinary reports alone.

### What does the second check buy us?

In the [offline comparison](docs/experiments/startup.md#127-compare-support-for-weaker-peaks),
we added one isolated spike at a time around the 32 recovered samples.
Checking each peak with the original rule still let three false
second fingers through. They borrowed enough support from the
stronger peak's neighbors. Separate rejected all three.

| Rule for recovered scans | False pairs in 4,191 spike trials | Pairs retained in 1,257 masked samples |
|---|---:|---:|
| All · current behavior | 4,113 | 1,217 |
| One · strongest only | 0 | 0 |
| Three · peak and three neighboring rises | 3 | 1,217 |
| Each · Three plus uncorrected support | 3 | 1,202 |
| Separate · Each plus outside support | 0 | 1,202 |
| Strict · same cell must satisfy both | 0 | 1,161 |

The masked samples reuse measured two-finger shapes with simulated
calibration errors. The current rule rejected 29 returns outright and
reported one point on 11. Separate lost 15 more pairs, all from the
[motion recording](examples/motion-touch.log.gz). Strict lost another
41. These are individual scans from repeated gestures. They cannot
estimate a device failure rate.

### What stayed intact?

The 3,470 original gesture scans kept every tracked position and ID,
including all 1,257 two-finger samples. Across the 34 complete startup
recordings, all six rules preserved 1,020 ordinary reports, 32 extra
reports and 70 releases. Separate kept the valid center in both
[experiment 126 failure cases](#126-can-a-recovered-tap-introduce-another-finger).
It kept both supported fingers through a strength swap and a Home
press, and still cancelled an ambiguous lift and three supported peaks.

An unsupported spike stronger than the real contact still blocks the
whole recovered report. All six variants retain that initial decision.
This comparison changes only the Python model. Controller timing and
live two-finger recovery remain open.

## 128. Can the controller reject unsupported second fingers?

**Yes, in simulation.** The [lab program](firmware/secondary.s) kept
the center tap when one or both corners spiked. When the second
strongest peak lacked support, a valid third peak still got a finger
ID. A spike that wins outright can still block the whole tap.

[QEMU replay](docs/experiments/startup.md#128-check-secondary-peaks-in-qemu)
matched experiment 127’s Separate rule on 48,805 scans. Each comparison
included the contact IDs and coordinates, Home, cancellation, recovery
state, interrupt decision and all 141 corrections.

| Input | Result |
|---|---|
| 34 complete startup recordings · 34,850 scans | Preserved 1,020 ordinary reports, 32 recovered reports and 70 releases. |
| Four gesture recordings · 3,470 scans | Kept all 1,257 two-finger samples with the original IDs. |
| 1,257 simulated starts using those pair shapes · 10,056 scans | Kept 1,202 pairs, 15 fewer than the previous rule. |
| 35 controls · 429 scans | Matched ties, shared neighbors, strength swaps, Home, ambiguous lifts, cancellation and release. |

The startup recordings contain no recovered pairs. The simulated
starts test a specific calibration error. Live two-finger recovery
still needs a reader.

### How much work does the check add?

The lab program grew from 3,508 to 3,836 bytes (28 to 30 pages).
Every peak uses the same scan and clear reference. If the median has
already passed a tighter limit or failed a looser one, the controller
can reuse that result. It discards both bounds on the next return.

| Recovered scan | Previous instructions | New instructions | New median passes |
|---|---:|---:|---:|
| Center only | 18,648 | 18,686 | 1 |
| Supported pair with separate witnesses | 18,928 | 19,415 | 1 |
| Unsupported second, supported third | 18,814 | 20,972 | 2 |
| Twelve supported peaks, same limit | 18,735 | 23,126 | 1 |
| Twelve supported peaks, decreasing limits | 18,771 | 42,797 | 12 |

These are emulated SPARC instruction counts. The last case forces a
fresh 140-cell comparison for each peak. Check scan continuity and
timing on fixed inputs before live gestures. The release program
is unchanged.

## 129. Can we measure the time left after checking secondary peaks?

The [fixed-input probe](firmware/secondary_replay.s) records how long
the controller waits for the next scan after processing each grid.
The 3,888-byte program fits in 31 pages below the input table. It
saves the positions for IDs 1 and 2, the published report header and
the decision to pulse GPIO9 in each scan’s verification slot.

[QEMU](docs/experiments/startup.md#129-time-secondary-peak-checks)
matched the model on all 112 scans across eight resets. The last
eight slots on each reset retained the six test decisions, one
release pulse and a quiet scan. An unsupported second peak left
the third eligible. Three supported peaks cancelled tracking. Both
twelve-peak cases released cleanly.

### How much time was left on the Lite?

**At least 67% of a scan interval by the poll estimate.** The
[Lite recording](examples/secondary-replay-a4lite.log.gz) matched all
112 reports and pulse decisions across eight controller resets. No
scan was missed. Even after cancellation, each trial ended with one
release pulse decision on scan 29 and silence on scan 30.

| Fixed input | Shortest wait on scans 23–28 (polls) | Estimated interval left |
|---|---:|---:|
| Center | 15,999 | 85.8% |
| Supported pair | 15,865 | 85.1% |
| Unsupported second peak, supported third | 15,640 | 83.9% |
| Strength swap with Home | 15,911 | 85.3% |
| Ambiguous lift | 15,871 | 85.1% |
| Three supported peaks | 15,873 | 85.1% |
| Twelve peaks, alternating one and twelve supported | 14,928 | 80.1% |
| Twelve supported peaks with decreasing limits | 12,534 | 67.2% |

The last case forces twelve median passes. Its shortest wait still
left about two thirds of the [empty wait](#42-do-the-two-contact-calculations-fit-in-one-scan)
of 18,644 polls. These results support trying live gestures without
changing the median calculation.

The scan engine ran on the Lite with fixed inputs. This measures
processing time on those grids. Real two-finger recovery and the
electrical delivery of GPIO9 pulses need separate checks.

## 130. Can the Lite keep both fingers after a held start?

**A bottom tap during startup can leave the reader switching between
one and two fingers during a steady pair.** In the [live recording](examples/secondary-pairs-a4lite.log.gz)
the controller dropped from two contacts to one 40 times while the
same samples still showed two peaks against the untouched reference.
This can look like repeated lifts during a pinch.

| Round | Held through startup | Bottom tap | Two reference peaks | Both reported | Both via guarded recovery | One raw peak, two corrected, one reported |
|---|---|---|---:|---:|---:|---:|
| 3 | Two | No | 394 | 394 | 0 | 0 |
| 4 | Two | Yes | 389 | 374 | 0 | 15 |
| 5 | Two | Yes | 374 | 136 | 136 | 237 |
| 6 | Two | Yes | 368 | 192 | 192 | 176 |

Counts are scans after the return cue. The reference uses a separate
untouched calibration for each round. It estimates contact from the
same sensor data and cannot establish exact finger placement.

### Why does a stronger signal hide a finger?

Without interruption, round 3 applied startup corrections to the whole
screen. After a bottom tap, [the controller](firmware/coordinates.inc)
uses raw positions whenever **any** screen cell reaches 180. It tries
guarded recovery only if the entire raw screen is clear. In round 5,
scans 665–757 reported both fingers through recovery. Scans 758–913
reported only ID 2 once its raw signal crossed threshold. Both peaks
were present in the corrected grid throughout.

This explains 428 of the 429 missing pairs. On the remaining scan
(round 5, scan 541), the raw grid was clear and guarded recovery
kept only one point. Corrected peaks are candidates. Counting them
alone would also admit the [unsupported spikes](#127-how-should-we-check-weaker-peaks-on-recovered-scans).
Next, test whether the controller can preserve the raw point and
independently validate a second corrected peak.

### What worked?

- In rounds 1 and 2 one finger produced no false pairs. It was
  reported on 228/228 and 233/234 single-peak reference scans.
- The left finger kept the same ID within each round whenever both
  fingers were reported. It retained that ID after the right lift.
  All six rounds ended with a release pulse decision and then silence.
- The [idle run](examples/secondary-idle-a4lite.log.gz) had no contacts
  or pulses. The shortest wait during the six held starts was 15,327
  polls. The [live probe](docs/experiments/startup.md#130-check-live-two-finger-recovery)
  and QEMU agreed with the model across 9,769 scans including placement
  and idle. The loss follows the recovery rule and occurred without a
  timing overrun.

## 131. Can we recover a second finger beside a visible one?

**Yes, in replay.** Keep the visible finger’s raw coordinates and ID.
Check the corrected grid for a second peak on every scan, including
the first scan of a gesture. Require a neighboring electrode to rise
by at least 64 outside both positions of the visible finger (raw and
corrected) and their immediate neighbors.

On the [six Lite rounds](#130-can-the-lite-keep-both-fingers-after-a-held-start),
this recovered all 428 missing pairs with one raw peak. The left finger
kept its ID through the right lift. Neither single-finger round nor any
lift tail gained a pair. Home, cancellation, shifts and release pulses
were unchanged.

| Rule | Both reported out of 1,525 reference pairs | Drops to one | Masked pairs recovered out of 2,514 | Spikes admitted with recorded history out of 49,502 | Spikes admitted on isolated shapes out of 97,200 |
|---|---:|---:|---:|---:|---:|
| Current controller | 1,096 | 40 | — | — | — |
| Continue an existing pair only | 1,518 | 0 | — | — | — |
| Separate support from experiment 127 | 1,524 | 0 | 2,459 | 5 | 21 |
| Independent strong neighbor | 1,524 | 0 | 2,459 | 0 | 3 |
| Disjoint neighborhoods | 1,524 | 0 | 2,083 | 0 | 3 |

Waiting for an existing pair delayed the second finger by six scans in
round 4. The one remaining miss for Independent was round 5, scan 541.
Neither finger was visible in the raw grid, so the existing recovery
check still decided that scan. A separate untouched calibration supplied
the reference counts. It cannot establish exact finger positions.

### How much evidence does the second finger need?

Independent rejected every injected spike on the recorded startup
histories. Requiring fully disjoint neighborhoods cost 376 recoveries
on the masked pairs without rejecting any more spikes. Neither rule
changed the 34 earlier startup recordings or four ordinary gesture logs.

All three remaining admissions for Independent came from injecting
different cells into **one** isolated sample (`local-touch`, zero-based
index 549). The next unmodified sample already has two peaks. These
are synthetic decisions and cannot establish a false-touch rate.

Keep [Independent](docs/experiments/startup.md#131-compare-mixed-raw-and-corrected-contacts)
as the candidate for more single-finger and staggered-lift checks.
This experiment changes only the offline model.

## 132. Which finger keeps its ID when the other lands?

**Track both points together when there is a previous contact.**
Reserving the raw point’s solo ID can move an existing finger across
the screen. In [one simulated join](examples/two-finger-touch.log.gz),
ID 1 was at (339, 106) near the top. The lower finger landed at
(271, 790) and took ID 1. The upper finger returned as ID 2 one sample
later. Comparing both points with the previous position let the upper
finger keep ID 1 and reported the lower finger immediately.

We [replayed seven recorded gestures](docs/experiments/startup.md#132-replay-fixed-calibration-errors-through-joins-and-lifts)
twice, masking one finger at a time. The error stayed fixed as the
fingers moved. These are synthetic startup errors. The same number of
pair samples in [experiment 131](#131-can-we-recover-a-second-finger-beside-a-visible-one)
came from masking each sample separately.

| Rule | Both reported out of 2,514 | ID switches | Immediate joins out of 14 |
|---|---:|---:|---:|
| Current lab controller | 1,432 | 4 | 3 |
| Independent with the solo ID reserved | 2,187 | 2 | 9 |
| Independent with joint tracking | 2,189 | 0 | 11 |

Joint tracking preserved all 428 recoveries on the six original Lite
rounds. On the fixed masks two joins still took eight and one extra
samples. One pair never appeared. All three rules made the same
interrupt and release decisions. There were 20 cancellations where
masking left three raw peaks.

### Why did a whole pair disappear?

In the [moving-finger recording](examples/motion-touch.log.gz), masking
the stationary finger hid its first 62 samples. The last of those
became the clear reference. When the moving finger joined, the
stationary finger showed too little change to pass the check on any
of the 280 pair samples. Substituting a known clear reference for the
support check alone would admit 176 of them. The other 104 still lack
support. Across all masks, 190 missed samples passed that diagnostic,
11 had only one corrected peak and the 20 cancellations remain separate.

### Can one finger look like two?

The new rule added no pairs during single touches or lift tails.
The flat mask itself split a single touch into **two raw peaks** on
169 samples in [experiment 96](#96-can-a-firmer-hold-or-small-slide-hide-the-next-tap),
168 during one firmer hold. Every rule reported both. Subtracting the
entire recorded finger shape instead produced one report on 2,297 of
2,299 single-finger samples and zero pairs. These are replay outcomes.

Each of the three injected spikes at `local-touch` sample 549 advanced
the join by one sample. From 550 through release the reports matched
the corresponding run without the spike.

Keep this offline. Next check when an undetected hold can replace the
clear reference and what retaining an earlier reference costs on lifts.

## 133. Can an earlier clear reading recover the stationary finger?

**It can recover the join, but the finger still disappears.** Keeping
an earlier reading while a group of corrected cells rose together
recovered all 190 candidate samples from [experiment 132](#132-which-finger-keeps-its-id-when-the-other-lands).
That group check (Cluster) also admitted six extra false pairs under
deliberate disturbances. Keep the controller unchanged.

| Reference for the second point | Both reported out of 2,514 | Immediate joins out of 14 | Drops to one | False pairs in 240 stress cases |
|---|---:|---:|---:|---:|
| Track · previous rule | 2,189 | 11 | 10 | 66 |
| Peak · retain from 180 | 2,365 | 12 | 19 | 80 |
| Margin · retain from 116 | 2,379 | 13 | 14 | 80 |
| Cluster · require neighboring rises too | 2,379 | 13 | 14 | 72 |
| Brief · limit Cluster to two missed samples | 2,203 | 12 | 5 | 68 |

### Why do more reported pairs come with more drops?

In the [close hold](examples/local-touch.log.gz), the first corrected
peak reached 151. Retaining the earlier reading from 116 kept both
fingers for all 161 pair samples, up from 147. Five drops disappeared.

In the [moving-finger trace](examples/motion-touch.log.gz), the masked
stationary finger went undetected for 62 samples before the other
finger joined. Track and Brief missed every pair, so neither could
drop from two to one here. Cluster recovered 176 of 280 pairs but
dropped the stationary finger nine times, including the final 96
samples. On all 104 misses, the corrected peak was still there.
On 28 it had no uncorrected neighbor. On the other 76 the largest
rise on such a neighbor was at most 23. The rule requires 24.

### What happens after lift or a disturbance?

- Across 40 unmodified starts (41,000 scans), the compared rules
  supplied identical readings at all 1,047 possible mixed decisions.
  All 428 earlier Lite recoveries survived.
- On the [fixed masks](docs/experiments/startup.md#133-compare-clear-readings-for-a-second-finger),
  single-finger reports, IDs of existing contacts, cancellation and
  release pulses stayed unchanged. The same 169 single-finger samples
  still split into two raw peaks under the artificial flat mask.
- No isolated spike earned a second point. In the six new Cluster
  failures, four corrected cells returned to zero together for two,
  three or five samples. An uncorrected neighbor then rose by 24 or
  64 as a corner touch arrived. Brief admitted only the two-sample
  cases. These artificial cases cannot predict frequency on a reader.

Next, test continuity after a confirmed join. Check whether a finger
can keep its ID through short losses of neighbor support and still
disappear promptly on real lifts.

## 134. Can a confirmed finger survive a loss of neighbor support?

**Yes, in the simulated hold.** Checking position, the breadth of the
signal and its change since the previous sample kept both fingers for
all 280 pair samples in the [moving-finger trace](examples/motion-touch.log.gz).
It filled eight single-sample gaps and the final 96-sample gap with
the same IDs. The 62 samples before the second finger joined were
still missed.

The [comparison](docs/experiments/startup.md#134-follow-a-confirmed-finger-through-weaker-support)
kept [Cluster](#133-can-an-earlier-clear-reading-recover-the-stationary-finger)
for the initial join. The new checks only apply if the previous
report already contained two fingers.

| Continuation rule | Pairs out of 2,514 | Drops to one | False holds in 128 simulated lifts | Extended false pairs out of 72 |
|---|---:|---:|---:|---:|
| Cluster · require unshifted support again | 2,379 | 14 | 0 | 0 |
| Near · match the previous position and ID | 2,483 | 5 | 22 | 72 |
| Broad · Near plus four strong neighbors | 2,483 | 5 | 7 | 0 |
| Stable · Near plus stable local readings | 2,483 | 5 | 1 | 72 |
| Both · Broad and Stable | 2,483 | 5 | 1 | 0 |

### When does the tracker hold on too long?

In the remaining false hold we simulated a lift by removing the left
finger's signal, then forced all six corrected cells back to raw zero
together. With offsets taken from the measured finger shape, the
corrected patch still looked like the previous finger. Both kept it
for three extra samples. The right ID stayed put and the final release
pulse was correct. No single-cell spike kept a lifted finger down.

All rules still admitted the same 72 false pairs in the 240
delayed-neighbor tests. When the extra neighbor settled but the
disturbance continued, requiring four strong neighbors stopped all
72 immediately. These are deliberate stress cases.

### What remains open?

The remaining 31 missed pairs comprise 20 cancellations and 11
samples with a single corrected peak. Across 40 original starts,
the fallback was eligible only once and changed no report. All 428
previous Lite recoveries survived. The improvement depends on a
simulated calibration error in one gesture. Check other finger
placements and measured calibration offsets before changing firmware.

## 135. Does continuity help with measured startup offsets?

**The combined rule changed no reports in this replay.** The
[previous gain of 104 samples](#134-can-a-confirmed-finger-survive-a-loss-of-neighbor-support)
came from a simulated flat error in one gesture. Here we reused the
[Lite’s measured offsets](examples/secondary-pairs-a4lite.log.gz) for
each sensor bank and transferred other gestures onto those starts.
These are offline combinations of existing recordings.

| Input | Pair samples reported with Cluster or Both | Immediate joins | Drops to one | Single samples reported |
|---|---:|---:|---:|---:|
| 20 full-rate returns on other starts | 4,968/4,969 | 12/13 | 0 | 2,996/3,001 |
| 32 replays of older sampled logs | 9,790/10,056 | 54/56 | 42 | 5,890/5,904 |

Every pair eventually joined. No IDs switched between adjacent
reports, no extra pairs appeared on single touches and no reports
outlasted the final lift. The four original starts reconstructed
exactly and are excluded from the table.

### Where did the drops occur?

All 42 came from the [close hold](examples/local-touch.log.gz).
Forty involved the center-finger startup from round 2. The other
two came at the final pair sample with the offsets from rounds 5
and 6. Of 266 missing pair samples, three preceded the first joint
report and 263 came afterward. On 141 the corrected grid itself had
only one peak, so continuation could not recover the other finger.

Stable, which omits the fourth strong neighbor required by Both,
recovered 50 more samples and reduced drops from 42 to 28. All 50
came from round 2. That relaxation also prolonged all 72 false pairs
in [the earlier disturbance test](#134-can-a-confirmed-finger-survive-a-loss-of-neighbor-support).
Keep the firmware unchanged.

### Did a finger linger after lift?

Forcing shifted cells near raw zero for three samples changed none
of 66 [lift challenges](docs/experiments/startup.md#135-transfer-measured-startup-offsets).
The surviving finger kept its ID. Two mirrored cases had already
lost the pair before lift and could not test continuation.

The older logs skip scans and lack the starting bank index. Both
possible alignments of the close hold showed losses. The next useful
measurement is a full-rate Lite recording with a center finger held
through calibration, then a close pair returning and lifting in both
orders. Check whether both corrected peaks survive before tuning
the continuation rule.

## 136. Do close fingers drop out at full scan rate?

**No drops in four Lite rounds.** After a center-held startup and a
bottom tap, the [live probe](examples/close-pairs-a4lite.log.gz)
reported both fingers on all 1,149 reference pair scans. All 651
single-finger scans after the return cue matched the reference count.
The remaining finger kept its ID in both lift orders and every final
lift produced one release pulse followed by silence.

| Round | Spacing | First lift | Pairs | Median gap | Weaker peak | Extra reported gap |
|---|---|---|---:|---:|---:|---:|
| 1 | Close | Right | 260/260 | 164 | 582 | +35.5 |
| 2 | Wide | Left | 296/296 | 364 | 447 | +3.0 |
| 3 | Wide | Right | 297/297 | 363 | 577 | +4.0 |
| 4 | Close | Left | 296/296 | 162 | 525 | +27.9 |

Gap is the distance between the two reference centroids in sensor
units (64 per electrode spacing). Extra gap is the median difference
between reported and reference separation on the same scan. Both
use the same samples, so this measures sensitivity to calibration.
There is no independent measurement of fingertip location.

### Why did the earlier replay lose a finger?

Both raw peaks cleared 180 throughout every pair. Cluster, Stable
and Both matched the live reports without needing to continue a
missing finger. The close holds were closer together than the older
[side-by-side hold](examples/local-touch.log.gz) (gap 192), but the
median weaker peak was much stronger than its 277. These rounds
do not establish how well the proposed continuation rule works.

In [cross-replay](docs/experiments/startup.md#136-record-close-and-wide-holds),
all new pairs survived the startup from experiment 130 round 2.
With the four new startups, the older hold kept 117–159 of its 161
pair samples, depending on startup and bank alignment. Spacing alone
does not explain the [previous losses](#135-does-continuity-help-with-measured-startup-offsets).

### What needs a fresh recording?

The older gentle center hold produced just **0–4 reports in 119
samples** with the new startup offsets. The corrected peak reached
180 on 116–118 samples. This came from combining recordings with
different timing. Check gentle single-finger returns on the reader
before changing the recovery checks.

Both [idle starts](examples/close-idle-a4lite.log.gz) stayed quiet.
The live probe, Python and QEMU agreed across 6,921 scans including
placement and idle. The shortest wait during the held starts was
16,212 polls. Only the complete restart is included.

## 137. Why does the gentle center hold disappear in replay?

**The first weak sample becomes the reference for the next one.**
In the [older Lite recording](examples/local-touch.log.gz), one
finger produces 119 consecutive samples above 180. Apply the four
[held startup offsets](examples/close-pairs-a4lite.log.gz) with both
possible bank alignments. The first peak of 212 now reaches only
91–173 after correction. The controller treats that sample as clear.

For example, on startup 3, phase 0, the next corrected peak is 236.
The peak and its three strongest neighbors rise by 93, 56, 29 and 21
against the new reference. That misses the required 64, 64, 64 and 32.
Keeping the previous clear sample gives 260, 166, 107 and 71. The
unshifted neighbor also passes. The same peak now reports a touch.

### What happens if we skip an update?

Each cell counts screen detections out of 119 for phase 0 / phase 1.
Only the replay knows where the hold starts. It skips zero, one or
two reference updates beginning at that sample.

| Startup | Original | Skip one | Skip two |
|---|---:|---:|---:|
| 1 | 0 / 0 | 2 / 77 | 2 / 77 |
| 2 | 4 / 3 | 4 / 3 | 117 / 91 |
| 3 | 0 / 0 | 118 / 118 | 118 / 118 |
| 4 | 0 / 0 | 118 / 118 | 118 / 118 |

The seven original detections all crossed the raw threshold. Every
rejected corrected peak above threshold failed the simultaneous rise
check. No second finger was present. All variants stayed clear for
the preceding 93 and following 24 samples.

Python and the compiled live probe in QEMU agreed on all 4,960
inputs with the original rule. The skipped updates are Python-only
diagnostics. The recording skips several scans between samples, so
these numbers cannot establish how long to retain a reference on
the reader. The [full-rate test](docs/experiments/startup.md#137-trace-gentle-center-returns)
is pending. Firmware is unchanged.

## 138. Can a gentle tap disappear at full scan rate?

**Yes. A tap can clear the threshold immediately and still disappear.**
In the [Lite recording](examples/grid-onsets-a4lite.log.gz), combine
startup 2 with tap 1 or 5. Their first corrected peaks reach 319 and
344, well above 180. Tap 1’s third neighbor rises by 27 where 32 is
required. Tap 5’s second neighbor rises by 63 where 64 is required.
Updating the reference then hides the rest of both taps. Keeping the old
reference through that first scan recovers four and five reports
respectively. Both are recombinations of recorded inputs.

### What changes with the startup?

We paired four interrupted startups per reader with six gentle taps
from that same reader. A detection means at least one report during
the reference tap. Each cell gives detected taps followed by active
scans in parentheses.

| Reader | Reference | Original rule | Skip one update | Skip two updates |
|---|---:|---:|---:|---:|
| [Marked A4](examples/grid-onsets-a4.log.gz) | 24 (92) | 4 (14) | 6 (20) | 9 (28) |
| [A4 Lite](examples/grid-onsets-a4lite.log.gz) | 24 (152) | 22 (94) | 24 (113) | 24 (121) |

Of the 20 missed A4 combinations, **14 never reach 180** after
correction. Changing the rise reference cannot recover those. The
other six fail the simultaneous rise check. With startup 6 and tap 4,
the corrected peaks are 147, 175, 205, 205 and 137. Skipping both
initial updates recovers the two 205s. This illustrates the slower
onset seen in [the sparse replay](#137-why-does-the-gentle-center-hold-disappear-in-replay).

### Which results came from the original sequences?

Keeping each tap with its own interrupted startup gives one detection
in three on the A4 and three in three on the Lite. Skipping one update
also recovers the [original marked A4 round 6](#116-does-the-older-reference-help-on-fresh-a4-retaps).
The other combinations reuse those measurements. The readers received
different tap strengths, so the table cannot rank the two panels.

All 16 lift-only combinations stayed quiet after the return cue.
No variant reported outside a reference tap after that cue. Python
and QEMU agreed on all 65,600 scans with the original rule. The
diagnostic variants use the known start of a tap to skip updates.
That information is unavailable to the running controller.

These taps lasted only one to seven scans. The [sustained Lite hold
test](docs/experiments/startup.md#full-rate-follow-up-on-the-lite)
remains open. No firmware change.

## 139. Can a sustained hold end early in replay?

**Yes. In two simulations the controller reported only a few scans
of a continuous hold, then signaled release.** A test that only
counts whether a touch appeared would pass both cases.

We replayed the two single-finger holds from [experiment 130](examples/secondary-pairs-a4lite.log.gz)
with the four interrupted startups from [experiment 136](examples/close-pairs-a4lite.log.gz).
At recorded strength the lab probe reported 1,799 of 1,800 reference
scans. One combination started a scan late. All eight released on time.

### What changed when the signal was weaker?

The table shows active scans during each reference hold. We reduced
positive deviations from the screen median in software. This also
scales positive noise. The percentages describe the simulation and
cannot be translated to finger pressure.

| Hold | Signal | Median peak | Reference scans | Startup 1 | 2 | 3 | 4 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | 100% | 588 | 223 | 223 | 223 | 222 | 223 |
| 1 | 75% | 442 | 223 | 4 | 2 | 222 | 222 |
| 1 | 50% | 296 | 222 | 0 | 0 | 0 | 0 |
| 2 | 100% | 728 | 227 | 227 | 227 | 227 | 227 |
| 2 | 75% | 549 | 227 | 227 | 227 | 227 | 227 |
| 2 | 50% | 370 | 227 | 227 | 227 | 227 | 227 |

### Why did the two short reports end?

In both cases hold 1 at 75% lasted from replay scan 532 through 754.

- Startup 1 reported scans 534–537. On 538 the corrected peak was
  still 294. The strongest uncorrected neighbor rose by 22, short
  of the required 24. The controller released 217 scans early and
  used 538 as its new reference. The next peak rose only 33 against
  that reference, below the required 64.
- Startup 2 reported scans 603–604, when the raw peak briefly reached
  184 and 180. On 605 it fell to 161. The corrected peak was 389 but
  had risen only 6 against the saved reference. The controller released
  150 scans early.

Neither case ever regained contact during the hold. Across the 24
[simulations](docs/experiments/startup.md#139-check-sustained-center-holds)
there were no second fingers, Home reports or contacts outside the
reference interval after the return cue. Python and QEMU matched
on all 20,136 scans.

This isolates two ways to lose a single finger in the lab probe.
The [live gentle hold comparison](docs/experiments/startup.md#full-rate-follow-up-on-the-lite)
is still needed to establish whether either occurs on the reader.
Release firmware is unchanged.

## 139. Live follow-up on the A4 Lite

**One gentle hold split into 39 contacts and two disappeared entirely.**
All four normal holds were continuous. The [lab probe](firmware/secondary_live.s)
ran in RAM on one USB-powered Lite. These results describe the experimental
program with short calibration. The installed reader was unchanged.

Each round began with a normal center hold through startup. In the
[first set](examples/gentle-center-a4lite.log.gz) a second finger tapped
near the bottom of the display. The [control](examples/gentle-control-a4lite.log.gz)
kept the first finger down alone for the same interval. After lifting,
the user returned to the center with one finger. The untouched calibration
showed one continuous return in each round.

| Set | Round | Cue | Median reference peak | Recovery paused | Reported / reference scans | Contacts |
|---|---:|---|---:|---|---:|---:|
| Bottom tap | 1 | Gentle | 292.5 | Yes | 127 / 412 | 39 |
| Bottom tap | 2 | Normal | 643 | Yes | 437 / 437 | 1 |
| Bottom tap | 3 | Normal | 712 | Yes | 433 / 433 | 1 |
| Bottom tap | 4 | Gentle | 559 | Yes | 0 / 406 | 0 |
| Control | 1 | Gentle | 550 | Yes | 0 / 408 | 0 |
| Control | 2 | Normal | 684 | No | 440 / 440 | 1 |
| Control | 3 | Normal | 726 | No | 425 / 425 | 1 |
| Control | 4 | Gentle | 532 | No | 405 / 405 | 1 |

### What interrupted the control?

In control 1 the controller reported center activity on 18 scans
between scans 20 and 62 while the first finger was still down.
The untouched reference showed only that finger. Recovery paused
before the later gentle hold. The other three controls stayed clear
until the return. A second finger is sufficient to interrupt recovery,
but the first finger alone can also trigger it.

### Where did the gentle holds go?

- Bottom tap 1 first crossed 180 on scan 571 against the untouched
  reference. The corrected peak crossed on 574. Against scan 573 the
  peak rose only 29 and its three strongest neighbors rose 29, 22 and
  17. Only the raw path reported, starting on 622. The hold lost 51
  scans at the start, 224 between reports and 10 at the end.
- Bottom tap 4 crossed on 603 and the corrected peak crossed on 607.
  It reached threshold on 402 of 406 scans. All 402 failed the rise
  check as the reference kept following the approaching finger.
- Control 1 crossed on 547 with a corrected peak of 260. The second
  neighbor rose 44 against a requirement of 64. All 408 corrected
  peaks reached threshold and none passed the rise check.

These failures precede any attempt to recover a second finger. Both
[idle starts](examples/gentle-idle-a4lite.log.gz) were quiet. The
probe, Python and QEMU agreed on all 12,021 scans including placement
and idle. The interrupted first recording was excluded. See the
[live procedure](docs/experiments/startup.md#139-live-hold-comparison).

## 140. Can a slow approach keep the last clear reading?

**All eight returns produced one continuous contact each in replay.**
The [experiment](docs/experiments/startup.md#140-replay-slow-approaches)
uses only information available at each scan. We chose the rules after
seeing these recordings, so they still need an independent test.

The Wait rule keeps an earlier clear reading for up to eight consecutive
updates while a corrected peak grows. Bridge also allows one supported
scan below 180 at the same peak after a guarded report. The threshold
for starting a touch remains 180.

| Return | Live scans (contacts) | Wait | Bridge | Reference scans |
|---|---:|---:|---:|---:|
| Bottom tap 1 | 127 (39) | 335 (9) | 409 (1) | 412 |
| Bottom tap 4 | 0 (0) | 398 (1) | 398 (1) | 406 |
| Control 1 | 0 (0) | 405 (1) | 405 (1) | 408 |

The other five returns were unchanged. Only scan 880 of bottom tap 1
needed Bridge. The corrected peak on electrode 77 dipped to 179.
Keeping that scan also preserved the reference for the rest of the
hold. The three returns started 3, 8 and 2 scans late, respectively.
Control 1 ended one scan early. Neither rule added activity outside
the reference returns or changed the startup reports.

### What changed on other inputs?

Across 46 other full-grid runs, both rules added only scans 606–608
of the [marked A4 tap](#116-does-the-older-reference-help-on-fresh-a4-retaps).
In 90 [paired disturbance simulations](#114-which-recovery-rules-work-together),
an earlier version that retained every qualifying corrected peak gave
59 early and 65 late reports. Requiring support for an abrupt crossing
brought those counts back to 38 and 47, the same as the current rule.
Both revised rules added 34 in-tap scans and left every outside
decision unchanged. The existing false reports remain.

On the [24 simulated holds](#139-can-a-sustained-hold-end-early-in-replay),
both rules recovered 222 of 223 scans in each 75% case that ended
early. At 50% they recovered 216 and 215 of 222 scans on startups 2
and 4 of hold 1. Startups 1 and 3 still missed that entire hold.

Bridge can extend a real lift by one scan if the residual still meets
its checks. This comparison measures screen presence and Home only.
It does not verify coordinates, IDs, interrupt timing or execution on
the controller. No release firmware changed.

## 141. Does Bridge delay release?

**Once in 80 simulated fades.** Bridge never fired on the six new
Lite trials. Wait recovered one missed gentle return in replay, but
both rules missed a center hold that began well before a second
finger joined. Keep the rules experimental.

The [procedure](docs/experiments/startup.md#141-check-slow-lifts-on-the-lite)
used the same probe and the unchanged rules from 140. Counts below
are center reports against the same scans with untouched calibration.
The final column compares the last Wait report with the last reference
crossing. It cannot tell when the fingertip physically left the panel.

| Return | Probe | Wait and Bridge | Last center report |
|---|---:|---:|---|
| Gentle | 385/419 | 385/419 | 37 scans early |
| Normal | 461/472 | 461/472 | 10 early |
| Hands off | 0/0 | 0/0 | Quiet |
| Lift bottom first | 456/458 | 456/458 | Matched |
| Lift center first | 0/340 | 0/340 | Missed |
| Gentle repeat | 0/342 | 325/342 | 14 early |

The [first gentle lift](examples/slow-singles-a4lite.log.gz) had one
isolated reference crossing after three clear scans. On the repeat,
the corrected peak reached 123 on scan 589. Wait kept scan 588 as
its reference and reported ID 1 continuously from 592 through 916.
The first clear scan pulsed once, then stayed quiet.

### Why did one pair disappear?

In the [second recording](examples/slow-pairs-a4lite.log.gz), lifting
bottom first gave 169/169 pairs. Center kept ID 1 and bottom had ID 2.
There was a four-scan center gap before bottom joined, including two
scans below threshold even under untouched calibration.

In the other trial, the center finger was missing for **150 scans
before** bottom arrived. The corrected peak jumped from 65 to 204
on scan 600, skipping the 116–179 range. The strongest unshifted
neighbor rose by 9 against a requirement of 24. All 150 center-only
scans failed the cluster check. The bottom touch then took ID 1 for
all 282 scans. There were zero pairs out of 190, even though 189
scans had two corrected peaks. Reversing the lift order alone
cannot explain the difference.

Both [idle starts](examples/slow-idle-a4lite.log.gz) stayed quiet.
There were no extra contacts, ID jumps between regions, Home reports
or cancellations during the returns. The recorder fell eight scans
behind during placement for trial 4. We retained the first three
complete trials, discarded the partial placement and restarted the
last three. Python and QEMU matched the probe on all 9,685 retained
scans, including placement, idle and release pulses.

### How late can the last report be?

Current missed 12 of the 80 constructed returns entirely. Wait and
Bridge each missed four. Only Bridge went past the last reference
crossing, on control 3 from experiment 139 with startup 1 from 136
and an eight-scan fade. On scan 953, electrode 62 still qualified at
123 while the reference peak had fallen to 174. Release pulsed on
954. In fixed pairs, dropping either finger to 179 while the other
stayed at 180 preserved the survivor’s ID. When both fell below
threshold at once, the previous leader could persist for one scan.
The constructed cases cannot estimate how often late releases occur
in use. No release firmware changed.

## 142. Can an older reading recover the missed pair?

**Yes, in replay.** The [missed Lite trial](#141-does-bridge-delay-release)
needed two changes. An older reading let the center finger register.
Checking for a second peak beside a raw contact then kept the two
fingers separate. With both changes, the center finger kept ID 1 and
the bottom finger kept ID 2 through the lift.

| Rule | Center alone / 150 | Both / 190 | Bottom alone / 92 | Bottom ID |
|---|---:|---:|---:|---:|
| Wait, Back2 or Wait + pair | 0 | 0 | 92 | 1 |
| Back4 or Back8 | 150 | 0 | 92 | 1 |
| Grow4 or Grow8 | 149 | 0 | 92 | 1 |
| Grow4 + pair | 149 | 189 | 92 | 2 |

The corrected peak jumped from 65 to 204 on scan 600. Back4 could
use scan 596 as its reference. Grow4 waited for the same electrode
to rise another 64 counts. It reached 306 on scan 601. When bottom
arrived on 750, Grow4 alone reassigned ID 1 to it. Adding the
[Independent check](#131-can-we-recover-a-second-finger-beside-a-visible-one)
kept both points through 938. Only one corrected peak remained on
939, a scan before the reference lost center. Bottom continued alone
through 1,031. Release pulsed on 1,032 and the remaining scans were
quiet. The other lift order still reported all 169 pairs.

### Why wait a scan?

An immediate retry against scan history was unreliable. On
[control 1 from experiment 139](examples/gentle-control-a4lite.log.gz),
Back4 started earlier but then lost the rest of the hold, giving
1/408 scans. Grow4 preserved Wait’s 405/408. Grow8 gave 407/408.

| Rule | Early scans | Late scans | Clean taps out of 90 |
|---|---:|---:|---:|
| Wait | 38 | 47 | 14 |
| Back2 | 42 | 51 | 10 |
| Back4 or Back8 | 45 | 51 | 8 |
| Grow4, Grow8 or Grow4 + pair | 38 | 47 | 14 |

The [paired disturbances](#114-which-recovery-rules-work-together)
still caused false reports. Confirmation preserved every outside
report from Wait and added none. Across 62 recorded starts, Grow4
alone changed only the missed center return. Adding the pair check
also recovered 428 previously observed pair scans in three earlier
Lite trials. Home and cancellation stayed unchanged.

All 24 attenuated holds scored the same as Wait. In 80 simulated
fades, Grow4 + pair reduced complete misses from four to two.
Twelve holds still split, and no reports lasted past the reference
lift. These [offline comparisons](docs/experiments/startup.md#142-replay-abrupt-returns-after-a-held-start)
reuse the recordings that motivated the rules.

**Next check.** Try to trigger a false second finger beside a real
single touch, including during lift. The earlier Independent check
[admitted false pairs under deliberate disturbances](#132-which-finger-keeps-its-id-when-the-other-lands).
The 90 cases above test false screen activity around taps and do
not cover that risk. Controller memory and timing remain untested.
No firmware changed.

## 143. When does one finger look like two?

**An earlier contact is useful only if we check where it was.**
Requiring any previous touch blocked all 66 false pairs from the
original corner test. With a bottom finger already down for one
scan, all 66 came back. The existing rule from [142](#142-can-an-older-reading-recover-the-missed-pair)
is Open in this comparison.

| Rule | Corner | Bottom already down | Two disturbed neighbors | Earlier pairs recovered / 428 |
|---|---:|---:|---:|---:|
| Open | 66 | 66 | 66 | 428 |
| Prior | 0 | 66 | 66 | 427 |
| Nearby | 0 | 0 | 0 | 414 |
| Spread | 0 | 0 | 33 | 428 |

The first three columns count false pairs in 240 constructed cases
each. The bottom tests combine a measured single touch with artificial
changes at center. Every false pair there lasted three scans and
ended when the neighbor support disappeared. The bottom ID and final
release pulse stayed intact. These counts cannot predict how often
a reader would see a false touch.

### What did the stricter rules lose?

Nearby requires a prior position within half a sensor pitch. It lost
14 scans at the beginning of [Lite round 4](examples/secondary-pairs-a4lite.log.gz)
when both fingers appeared together. Spread allows a new point when
two unshifted neighbors also support it. That recovered all 14 but
let through the 33 cases with two artificial 64-count rises.

All four rules kept 149/150 center-only, 189/190 paired and 92/92
bottom-only scans on the [interrupted return](examples/slow-pairs-a4lite.log.gz).
The bottom finger kept ID 2. The opposite lift order still gave
169/169 pairs. The only additions to Grow4 across 62 recorded starts
were on those 189 scans and the earlier Lite pairs in the table.

The [flat masks from 132](#132-which-finger-keeps-its-id-when-the-other-lands)
exposed a larger cost across 14 two-finger gestures.

| Rule | Paired samples / 2,514 | Immediate joins | Missed joins | ID switches |
|---|---:|---:|---:|---:|
| Open | 2,203 | 12 | 1 | 0 |
| Prior | 2,198 | 10 | 1 | 0 |
| Nearby | 1,678 | 6 | 3 | 2 |
| Spread | 2,050 | 10 | 2 | 0 |

No rule added pairs on the single-finger controls. All retained
the same 169 raw splits under flat masks. With the full measured
finger profile, all reported one finger on 2,297/2,299 samples.

### Did the lifted finger linger?

No. All rules passed 128 subset lifts with an initial visible pair.
On measured startups, Open, Prior and Spread had a pair before 22/24
lifts and passed all 66 disturbances across both lift orders. Nearby
had a pair before only 17/24 and passed those 51 disturbances.
No surviving ID was lost or release pulse changed.

Keep these [rules](docs/experiments/startup.md#143-stress-second-contacts-beside-one-finger)
offline. Next, test whether a new second point can wait for one more
scan of evidence without delaying an already tracked finger.
No controller firmware changed.

## 144. What does one scan of confirmation cost?

**One scan on the recorded Lite join, sometimes a whole hold in
simulation.** Requiring growth kept 427 of the 428 earlier recoveries
and rejected every original disturbance. The [new challenges](docs/experiments/startup.md#144-confirm-new-second-contacts)
showed why this is still experimental.

In [Lite round 4](examples/secondary-pairs-a4lite.log.gz), both fingers
appeared on scan 528. The second peak rose from 189 to 571 and earned
ID 2 on 529. When the raw readings briefly showed two points on 534
and 537, the left position moved about 48 units. A 32-unit limit
(Tight) made that finger start over. Allowing 64 units only after
both IDs were down (Grow) restored eight scans.

Both lift orders from [141](#141-does-bridge-delay-release) kept
169/169 and 189/190 pairs. The recovered center finger was already
tracked when bottom arrived, so the join needed no extra scan.
The bottom finger retained ID 2 for all 92 remaining scans.

### Can noise pass confirmation?

Each entry counts constructed cases with a false second contact.
The first column combines the three tests from 143. Each new test
uses the same bottom hold with a different center disturbance.

| Rule | Original / 720 | Move / 240 | Ramp / 240 | Together / 240 |
|---|---:|---:|---:|---:|
| Open | 198 | 80 | 66 | 132 |
| Repeat | 132 | 66 | 66 | 132 |
| Close | 132 | 0 | 66 | 132 |
| Tight or Grow | 0 | 0 | 52 | 52 |
| Expand | 0 | 0 | 0 | 52 |

Position rejected the moving disturbance. Peak growth rejected the
stationary one. Requiring an unshifted neighbor to grow too worked
until the disturbance also drove that neighbor. Each of Expand’s
52 false pairs lasted two scans. None outlasted the neighbor signal.
The cases cannot estimate how often this happens in use.

### What happens to genuine gestures under simulated offsets?

The last four columns below use the 14 flat-mask gestures from
[132](#132-which-finger-keeps-its-id-when-the-other-lands). A missed
join means the two fingers never appeared together.

| Rule | Earlier Lite recoveries / 428 | Paired samples / 2,514 | Immediate joins | Missed joins | ID switches |
|---|---:|---:|---:|---:|---:|
| Open | 428 | 2,203 | 12 | 1 | 0 |
| Repeat or Close | 427 | 2,144 | 6 | 1 | 0 |
| Tight | 419 | 1,749 | 6 | 2 | 1 |
| Grow | 427 | 1,767 | 6 | 2 | 1 |
| Expand | 427 | 1,696 | 6 | 3 | 2 |

Masking channels 63, 67, 73 and 77 in [local-touch](examples/local-touch.log.gz)
gave corrected peaks of 229, 223 and 203 on samples 551–553. The
finger was already present and weakening. Open reported 150 paired
samples and Close reported 145. Grow never joined.

All rules passed the 128 seeded lifts. Grow and Expand had both
fingers before 20 of 24 simulated lifts on measured startups.
All 60 challenges on those confirmed pairs preserved the survivor’s
ID and release timing. No rule added a pair on the single-finger
controls. Keep the firmware unchanged. Next test whether a steady
second peak can qualify from its surrounding signal without requiring
a rise after the peak has already arrived.

## 145. Can spatial support recover a weakening second finger?

**Yes, even when the peak is already fading.** In the masked
[local-touch hold](examples/local-touch.log.gz), the peak fell from
229 to 223 on sample 552. All three [shape rules](docs/experiments/startup.md#145-compare-spatial-support-for-a-second-finger)
confirmed the finger there and recovered 137 paired samples. Grow
missed the whole hold.

Across the 14 gestures with simulated flat offsets from
[132](#132-which-finger-keeps-its-id-when-the-other-lands), all five
rules joined immediately six times. Delay sums count only joins
that happened.

| Rule | Paired samples / 2,514 | Delayed joins | Total delay in scans | Missed joins | ID switches |
|---|---:|---:|---:|---:|---:|
| Close | 2,144 | 7 | 8 | 1 | 0 |
| Grow | 1,767 | 6 | 22 | 2 | 1 |
| Three or Wide | 2,136 | 7 | 8 | 1 | 0 |
| Falloff | 2,021 | 7 | 26 | 1 | 0 |

Falloff checks one electrode farther out than Wide. On all 115
samples it lost relative to Wide in [two-finger-touch](examples/two-finger-touch.log.gz),
the panel ended before two sufficiently separated directions could
be checked.

### Can a disturbance look like a finger?

Each entry counts synthetic cases that produced a false pair.
None persisted beyond the disturbance or switched IDs.

| Rule | Earlier / 1,440 | Row / 240 | Band / 240 | Local / 240 |
|---|---:|---:|---:|---:|
| Close | 330 | 180 | 196 | 196 |
| Grow | 104 | 44 | 60 | 60 |
| Three | 0 | 180 | 196 | 196 |
| Wide | 0 | 0 | 196 | 196 |
| Falloff | 0 | 0 | 0 | 196 |

Checking the angle between neighbors rejected a single row of
disturbed cells. Checking the drop farther out also rejected a
broad band. A compact disturbance passed both checks. These
constructed cases give no estimate of how often that happens in use.

### What stayed intact?

All five rules kept 427 of 428 earlier Lite recoveries. Both
[141 lift orders](#141-does-bridge-delay-release) joined immediately
and retained 169/169 and 189/190 pairs. The bottom finger kept ID 2
for the remaining 92 scans. No rule added a pair on the single-finger
controls. All passed the 128 seeded lifts.

Wide and Falloff had both fingers down before 21 of 24 simulated
lifts on measured startups. All 63 disturbances on those pairs
preserved the surviving ID and release timing.

Keep the firmware unchanged. Next, compare Wide and Falloff on
recorded idle, single-finger and post-lift signals to see whether
either rule admits an extra finger under realistic conditions.

## 146. Does recorded noise pass the second-finger check?

**No extra contacts in these replays.** Wide and Falloff saw the
same 17 below-threshold samples with a touch-like shape. Seven
immediately preceded a reference touch and ten immediately followed
one. None repeated on the next quiet sample. The absolute threshold
of 180 kept all of them out.

We [replayed](docs/experiments/startup.md#146-replay-recorded-noise-beside-a-bottom-hold)
each reader’s recordings against four interrupted startups from
that reader, alone and with a simulated bottom hold. A reference
touch means the untouched calibration found a screen peak. These
counts reuse recordings and offsets. They cannot establish a failure
rate or distinguish residual signal from a finger still lifting.

### When could a quiet sample look like a finger?

The table covers the 37,358 samples with a bottom hold, no reference
touch above it and at least one shifted electrode. The peak column
is the highest corrected level on **any** shifted electrode in that
group. Shape counts require both the rise and the spatial test at
the same electrode, ignoring the absolute threshold.

| Reader | Source | Samples | Highest peak | Wide | Falloff |
|---|---|---:|---:|---:|---:|
| A4 | Idle recording | 980 | −46 | 0 | 0 |
| A4 | First eight samples after lift | 224 | 106 | 4 | 4 |
| A4 | Other quiet samples | 10,906 | 17 | 0 | 0 |
| Lite | Idle recordings | 2,888 | −46 | 0 | 0 |
| Lite | First eight samples after lift | 320 | 30 | 6 | 6 |
| Lite | Other quiet samples | 22,040 | 61 | 7 | 7 |

### What did the rules miss?

In all 208 replays, neither rule added an extra finger, changed
the bottom ID or delayed release. The final release pulse and
silence matched the reported contacts. Both rules gave these totals.

| Reader | Simulated bottom hold | Upper gestures seen | Upper samples reported |
|---|---|---:|---:|
| A4 | No | 40/56 | 900/972 |
| A4 | Yes | 42/56 | 905/972 |
| Lite | No | 40/40 | 1,757/1,944 |
| Lite | Yes | 40/40 | 1,891/1,944 |

With the bottom hold, all 14 missed A4 gestures were transfers of
gentle retaps from [116](examples/grid-onsets-a4.log.gz). Ten used
starts that learned no shifts. The strongest corrected reading
across the misses was 148. Neither shape rule gets a chance to
confirm a peak that weak.

Keep Wide for the next comparison. Falloff cost 115 edge samples
in [145](#145-can-spatial-support-recover-a-weakening-second-finger)
and provided no additional rejection here. The synthetic broad
band and compact disturbances remain open risks for Wide. Check
the A4 correction shortfall before changing the controller.

## 147. Can better lift correction recover the missed A4 retaps?

**Eight of the 14 missed transfers recovered at the same 180-count
touch threshold.** All 14 reached threshold with both changes.
Six still failed the second-finger check. These are replays of
six gentle retaps under several measured startup offsets.

### Where did the signal go?

In [A4 starts 2 and 3](examples/grid-onsets-a4.log.gz), only electrode
67 qualified for correction. The controller model needs two, so it
applied nothing. These starts accounted for ten misses. Allowing a
smaller but stable drop on neighboring 62 recovered six.

Starts 6 and 7 already corrected both electrodes. Leaving 64 counts
of margin still put four transfers below threshold. Removing that
margin recovered two of them.

| [Replay rule](docs/experiments/startup.md#147-separate-lift-correction-from-retap-confirmation) | A4 gestures alone / 56 | A4 gestures beside bottom / 56 | Paired samples / 972 |
|---|---:|---:|---:|
| Current | 40 | 42 | 905 |
| Neighbor | 45 | 48 | 923 |
| Full | 44 | 44 | 914 |
| Both | 51 | 50 | 935 |

### Why did six still miss?

- Four copies of round 1 lasted one reference scan each. Their
  corrected peaks reached 182–219. A new second finger needs two
  consecutive eligible readings.
- Round 3 under starts 2 and 3 reached 201 and 223 respectively.
  All three samples in each transfer qualified as candidates. Only
  the first had neighbors more than 90 degrees apart. On the two
  samples where Close could confirm the position, Wide rejected it.

### Did the original gestures improve?

With the [original A4 rounds](#116-does-the-older-reference-help-on-fresh-a4-retaps)
and no simulated bottom hold, Both recovered all three samples of
round 3. The first clear scan was 359. Starting on scan 384, the
model added 123 on electrode 62 and 304 on 67. The tap went from
zero reports to three. Round 1 had no startup interruption and
still missed. Overall detection went from four to five of six taps
and from 13 to 16 of 23 samples.

The [Lite](examples/grid-onsets-a4lite.log.gz) kept all six original
retaps and all 40 gestures in each transfer condition. All four idle
starts stayed quiet, as did the four lift-only controls after the
initial lift. Across the transfers no rule added extra contacts,
changed the bottom ID or delayed release.

No A4 sample previously reported was lost. On the Lite, Both gained
seven paired samples and lost one (1,891 to 1,897). In the transfer
of round 5 onto start 3, the last upper sample moved from (352, 480)
to (289, 492), just over the 64-unit continuation limit. Current
placed it at (291, 487), within the limit. The bottom ID stayed put.

Keep this offline. The margin originally prevented an early report
in [lift recovery](REVERSE_ENGINEERING.md#one-correction-after-lift).
Check smaller margins against partial lifts and negative disturbances
before using a stronger correction on the controller.

## 148. How much lift margin can interrupted starts retain?

**18 counts kept all eight recovered A4 retaps, but made a false
contact easier to trigger.** Keep the controller unchanged.
The [sweep](docs/experiments/startup.md#148-sweep-the-lift-correction-margin)
varied the amount withheld from the lift correction after an
interruption. The touch threshold stayed at 180.

### Where did the limit come from?

With [A4 retap 3](examples/grid-onsets-a4.log.gz) on startup 7
beside a simulated bottom hold, only the final sample could join
the pair. It registered at margins 0–18 and disappeared at 19–64.
On its original startup without the bottom hold, all three samples
registered through 36, one through 43 and none above 43. The
[Lite sample lost in 147](#147-can-better-lift-correction-recover-the-missed-a4-retaps)
returned at every margin from 1 through 64.

Current uses the original two-electrode qualification and keeps 64
counts. Both reduced-margin columns allow the weaker stable neighbor
from 147. The 208 transfers reuse the same gestures across startups.

| Replay | Current | 18 counts | Zero margin |
|---|---:|---:|---:|
| Original A4 retaps / 6 | 4 | 5 | 5 |
| A4 alone, gestures / 56 | 40 | 51 | 51 |
| A4 beside bottom, gestures / 56 | 42 | 50 | 50 |
| A4 paired samples / 972 | 905 | 932 | 935 |
| Lite paired samples / 1,944 | 1,891 | 1,895 | 1,897 |
| Previously detected samples lost | 0 | 0 | 1 |
| Split holds / 80 simulated fades | 12 | 6 | 2 |
| Late releases / 80 simulated fades | 0 | 0 | 3 |

All rules retained the six original Lite retaps and all 40 Lite
gestures in each transfer condition. No transfer added an extra
finger, switched the bottom ID or released late. All 128 partial
lifts preserved the surviving ID and release. Each rule had both
fingers down for 21 of 24 measured lift setups. All 63 disturbances
on those pairs passed. The separate 90 disturbed retaps still
produced 38 early and 47 late screen samples under each rule, with
no added pairs.

### Can a false correction persist?

Yes. After a simulated Home press, four neighboring electrodes
dropped for five scans and returned to zero. The model treated the
drop as a lift. The correction then pushed a zero reading up to
threshold and the returning neighbors supplied the required rise.
Every failing case reported a finger throughout the following 12
clear scans. We stopped measuring there.

| Smallest drop on 62 producing a false contact | 67 drops 116 | 67 drops 180 |
|---|---:|---:|
| Current | None through 244 | 244 |
| Neighbor, 64 counts | 244 | 244 |
| Neighbor, 18 counts | 198 | 198 |
| Neighbor, zero margin | 180 | 180 |

Four scans were too short to learn the drop. Keeping electrodes
72 and 77 quiet also prevented every false report. These are
constructed signals. Their frequency on a reader is unknown.

The [old two-row recording](examples/held-touch.log.gz) also
shows why a global reduction would be risky. In trial 2 the
eight-scan model needed at least 53 counts of margin to stay below
180 on scan 314, just before the tap. With 18 it reached 214, and
the post-tap peak reached 197. The new comparison leaves uninterrupted
starts at 64.

Next test whether waiting for more clear readings before applying
the stronger correction can reject short disturbances without
missing quick retaps. Include longer drops to expose the limit of
a timing check.

## 149. Does waiting prevent a persistent false touch?

**Only for drops that end before the stronger correction takes
effect.** Waiting three extra scans retained more quick retaps than
waiting eleven. Both admitted the same false contact once the drop
lasted through their respective waits. Keep the firmware unchanged.

The [offline comparison](docs/experiments/startup.md#149-delay-the-stronger-lift-correction)
kept Current active while checking the 18-count correction from
[148](#148-how-much-lift-margin-can-interrupted-starts-retain).
Wait8 and Wait16 require eight and sixteen scans in total.

### How long did the disturbance have to last?

Each entry counts drop depths that produced a finger on **all 12
clear scans** after the disturbance. We tried 65 depths on electrode
62 with a weaker 116-count drop on 67 and two supporting neighbors.

| Drop length in scans | Current | Immediate 18 | Wait8 | Wait16 |
|---|---:|---:|---:|---:|
| 4 | 0 | 0 | 0 | 0 |
| 5, 7 | 0 | 47 | 0 | 0 |
| 8, 9, 15 | 0 | 47 | 47 | 0 |
| 16, 17, 32 | 0 | 47 | 47 | 47 |

The 47 failures cover depths 198–244. When 67 also dropped by 180,
Current already failed at depth 244 after five scans. Both delays
inherited that failure during the wait. These are constructed
disturbances, and the recordings do not establish their frequency.

### Did waiting lose taps?

We shortened the gap before each of 16 recorded retaps eight ways.
These totals count replays of the same gestures. The fade controls
use a separate set of 80 simulated releases.

| Rule | Shortened retaps seen / 128 | Active tap samples | Split holds / 80 | Late lifts / 80 |
|---|---:|---:|---:|---:|
| Current | 120 | 640 | 12 | 0 |
| Immediate 18 | 128 | 664 | 6 | 0 |
| Wait8 | 127 | 661 | 8 | 0 |
| Wait16 | 123 | 649 | 8 | 0 |

The difference came from [marked A4 round 3](examples/grid-onsets-a4.log.gz).
Wait8 missed its shortest gap. Wait16 missed the five shortest.
No quick replay split a tap or reported early or late. All four
rules missed two holds in the separate fade test.

At the recorded timing both delays kept five of six original A4
retaps and all six Lite retaps. In the 208 transfers they retained
all eight A4 joins recovered in 147 and the final Lite sample
recovered in 148. Wait8 kept 1,895 paired Lite samples and Wait16
kept 1,894. Neither lost a sample relative to Current, added a false
finger, changed the bottom ID or delayed release.

All 128 partial lifts and 63 challenges on confirmed pairs retained
the surviving ID and release timing. The 90 disturbed retaps still
gave 38 early and 47 late screen samples under each rule, with no
extra pairs.

The returning neighbors can rise together simply by returning to
zero. Next check the readings on unshifted neighbors against the
original startup baseline. Measure how often this distinguishes
a real retap from a return to zero before adding another delay.

## 150. Can a rising neighbor distinguish a retap from a return to zero?

**A neighbor can still carry the imprint of the startup finger even
when it received no lift correction.** Subtracting the screen median
blocked every simulated return over measured idle noise, but it also
lost real touch samples and most of the pairs in one lift test.
Keep these checks in replay only.

The [experiment](docs/experiments/startup.md#150-check-a-rising-neighbor-against-startup)
adds a second test to immediate margin 18 from
[148](#148-how-much-lift-margin-can-interrupted-starts-retain).
The same uncorrected neighbor that rose by 24 counts from quiet
must now read above startup by at least 1 (Positive), 24 (Raw24)
or 24 after removing the current screen median (Median24).

### What happened when the drop ended?

All three checks rejected all 260 exact returns to zero. Immediate
18 reported a finger throughout 188 of them. Current did so twice.

We also added two artificial drops to each of 192 idle windows
recorded on the A4 and Lite. Each entry counts windows with **any
false report / reports on all 12 scans** after the drop ended.
The same windows without a drop gave zero reports for every rule.

| Rule | Weaker neighbor (144) | Stronger neighbor (220) |
|---|---:|---:|
| Current | 0 / 0 | 192 / 190 |
| Immediate 18 | 190 / 190 | 192 / 192 |
| Positive | 190 / 40 | 192 / 40 |
| Raw24 | 167 / 0 | 169 / 0 |
| Median24 | 0 / 0 | 0 / 0 |

A uniform 24-count rise after a constructed drop fooled Raw24 for
all 12 scans. Median24 rejected that change. Raising just electrodes
72 and 77 by 24 instead fooled both rules for all 12 scans. These
tests measure susceptibility. They cannot tell us how often such
drops occur on a reader.

### Which touches did the checks lose?

On [Lite round 2](examples/grid-onsets-a4lite.log.gz), electrode
72 read 5 counts above startup at scan 610 but 129 above the
untouched reference. Even after removing panel drift it read only
10. Median24 accepted scan 611, rejected 612 and never regained the
tap. Immediate 18 kept all six scans. All three checks still saw
five of six original A4 retaps and all six Lite retaps at least once.

The 208 transfers replayed recorded signals alone and beside a
simulated bottom hold. The last two columns count separate tests.

| Rule | A4 alone / 56 | A4 joins / 56 | Lite alone / 40 | Lite joins / 40 | Shortened taps / 128 | Pairs present before lift / 24 |
|---|---:|---:|---:|---:|---:|---:|
| Current | 40 | 42 | 40 | 40 | 120 | 21 |
| Immediate 18 | 51 | 50 | 40 | 40 | 128 | 21 |
| Positive | 51 | 50 | 40 | 40 | 128 | 16 |
| Raw24 | 51 | 50 | 39 | 37 | 128 | 13 |
| Median24 | 48 | 46 | 37 | 37 | 120 | 9 |

Median24 gained seven of the 14 A4 joins Current missed and lost
three previously seen joins. Both 24-count checks delayed the
Lite join by one scan, as verified in [151](#151-can-we-check-the-startup-baseline-only-on-the-first-report).
No transfer added a false point, switched the
bottom ID or delayed lift. All 128 partial lifts passed. Where a
pair was present, all three disturbances per lift preserved the
survivor and release timing.

Across 80 fades the new checks split six holds each with no late
lifts. Positive and Raw24 missed four holds and Median24 missed
six, up from two with immediate 18. On the 90 disturbed retaps,
early and late samples fell from 38 and 47 to 30 and 45 for all
three checks. Median24 also missed two more retaps.

Next measure how much evidence a neighbor provides at first
contact versus continuation. Test whether checking only the first
contact can preserve weak holds without admitting a persistent
false touch after a brief local change.

## 151. Can we check the startup baseline only on the first report?

**That restores weak holds, but a single false report can keep
itself alive.** Allowing just one weak scan restored the same
pre-lift pairs and bounded the extension in the burst test. Neither
change recovered the missed joins. Keep the controller unchanged.

The [replay](docs/experiments/startup.md#151-check-the-baseline-when-a-finger-appears)
uses the same median check as [150](#150-can-a-rising-neighbor-distinguish-a-retap-from-a-return-to-zero)
for new recovered fingers. **Onset** waives the absolute level test
near a point reported on the previous scan. **Grace** permits one
such scan before requiring fresh evidence. Both still require the
neighbor to have risen relative to the quiet reference.

### What happened after a brief disturbance?

After a simulated drop, a one-scan rise of 24 counts on two nearby
sensors triggered a false finger. The quiet reference stayed at
the lower level during contact. Simply returning to zero still
satisfied the rise check, so Onset reported the finger for **all
1,024 subsequent flat scans**. Beside a simulated bottom finger
it took a two-scan rise to confirm a false pair. That pair lasted
just as long. Grace added one scan in each case.

We also repeated each case at two drop depths over 192 recorded
idle windows. The values below count trials with a false finger
**after** the rise ended, out of 384 per row.

| Bottom hold | Rise length | Median24 | Onset | Grace |
|---|---:|---:|---:|---:|
| No | 1 scan | 0 | 298 | 298 |
| No | 2 scans | 0 | 374 | 324 |
| Yes | 1 scan | 0 | 0 | 0 |
| Yes | 2 scans | 0 | 248 | 248 |

Every Onset extension lasted the entire remaining 10 or 11 scans.
Every Grace extension lasted one. All three checks stayed quiet
at the center without the added rise. The drops and rises were
injected. These counts do not estimate false touches in use.

### Did more real fingers survive?

| Rule | Lite round 2 samples / 6 | Pairs before lift / 24 | A4 joins / 56 | Lite joins / 40 | Shortened taps / 128 (samples) |
|---|---:|---:|---:|---:|---:|
| Current | 6 | 21 | 42 | 40 | 120 (640) |
| Immediate 18 | 6 | 21 | 50 | 40 | 128 (664) |
| Median24 | 1 | 9 | 46 | 37 | 120 (576) |
| Onset | 5 | 21 | 46 | 37 | 120 (608) |
| Grace | 5 | 21 | 46 | 37 | 120 (608) |

On the 208 transfers neither new rule added a false point, switched
the bottom ID or delayed release. Both passed the 128 partial lifts
and 63 challenges to a surviving finger. Both missed six holds,
split six and released none late in 80 fades. Onset missed 3,779
reference samples in those fades and Grace missed 6,595. In the
90 disturbed retaps both produced 30 early and 47 late samples,
two more late samples than Median24.

### Where did the Lite sample go?

For Lite retap 5 on startup 3, immediate 18 reported the upper
finger on samples 2–6. Both 24-count checks from 150 rejected the
first candidate, leaving sample 2 without confirmation. They
reported samples 3–6, including the final sample restored in 148.

Across both models Grace missed the first pair report from
immediate 18 on 16 transfers. Nine joined later. All seven complete
misses lacked a candidate on **both** scans at that first join.
Letting a weak first candidate through would only address part
of the delay.

Before tightening admission again, compare the constructed drops
with the depth, duration and spatial extent of negative signals
in recorded idle and held starts.

## 152. Do the constructed drops resemble idle noise?

**No idle start came close to qualifying for lift correction.**
The deepest five-scan drop was 4 counts on the A4 and 12 on the
Lite. Even the more permissive rule requires one sensor to drop
by 180. The deep drops appeared when a finger was present during
calibration and then lifted.

The [offline comparison](docs/experiments/startup.md#152-compare-negative-drops-with-recorded-starts)
uses positive numbers for drop magnitudes. Each range spans the
individual starts. Duration counts consecutive clear scans at a
depth of at least 180 on one sensor. Width counts the center and
neighbors sustaining drops of at least 180 and 64 respectively.

| Input | Starts | Deepest sample | Five-scan depth | Duration | Width |
|---|---:|---:|---:|---:|---:|
| [A4 idle](examples/grid-onsets-idle-a4.log.gz) | 2 | 8–10 | 3–4 | 0 | 0 |
| Lite idle | 18 | 13–23 | 3–12 | 0 | 0 |
| [A4 held](examples/grid-onsets-a4.log.gz), clear intervals | 8 | 260–372 | 254–354 | 408–680 | 3–6 |
| Lite held, clear intervals | 50 | 501–856 | 488–846 | 155–679 | 4–9 |
| [Constructed drops](#151-can-we-check-the-startup-baseline-only-on-the-first-report) | 2 | 280 | 280 | 8 | 4 |

### Did the correction create a touch?

Current and immediate margin 18 applied zero corrections across
20 idle starts and 78 separate 32-scan reference checks. Repeating
each with a simulated Home press on the first scan also gave zero
corrections and no subsequent reports.

During held starts, 4 of 8 A4 trials and 39 of 50 Lite trials
interrupted recovery. Current corrected 6 A4 and all 50 Lite
starts. Margin 18 corrected all 58. Across 5,340 A4 and 23,615
Lite clear scans with that correction active, shifted sensors
peaked at 140 and 139 respectively. No clear scan produced a
report. Both constructed drops reached 262 after correction
and produced false touches on all 12 return scans.

Replaying the same gestures against the separate untouched
calibration reduced the largest five-scan drop to 31 on the A4
and 103 on the [Lite](examples/secondary-pairs-a4lite.log.gz)
(round 3, electrode 61, scans 1,031–1,035). None of the 58
replays applied a correction.
That separates the effect of calibrating under a finger from
the signal left behind after it lifts.

### How much idle time did we check?

Each complete idle start covered 1,024 scans within the
recovery window. That gives 2,048 A4 scans and 18,432 Lite scans,
roughly 38 seconds and 5 minutes 41 seconds at the
[periods measured in experiment 50](#50-does-the-combined-touch-program-fit-in-one-scan).
The short checks add 320 and 2,176 scans respectively. Replays
reuse the same observations. The overnight recorder retained
maxima and reports, so it cannot establish five consecutive
negative readings on an individual sensor.

Keep the constructed drops as stress tests. These short captures
cannot rule out a rare disturbance, particularly on the marked A4.
Before adding another filter, check immediate margin 18 against
Current during active touches across all 58 starts. A quiet screen
alone cannot reveal an extra finger beside a real one.

## 153. Does the smaller lift margin preserve active contacts?

**Yes in these recordings. Proceed to a controller prototype.**
Immediate margin 18 recovered one missed A4 tap and kept a gentle
Lite hold continuous. It retained every contact sample from Current.
The [comparison](docs/experiments/startup.md#153-audit-active-contacts-after-lift)
uses two offline models on the same eight A4 and 50 Lite starts
as [152](#152-do-the-constructed-drops-resemble-idle-noise).
The released firmware is unchanged.

### What improved after the startup finger lifted?

| Measure | Current | Immediate 18 |
|---|---:|---:|
| A4 contact samples / 23 | 13 | 16 |
| Lite contact samples / 12,845 | 12,682 | 12,758 |
| Continuous reference intervals seen / 51 | 48 | 49 |
| Intervals split into multiple contacts | 1 | 0 |
| Releases while the reference was still active | 20 | 11 |
| Reports after the last reference finger lifted | 0 | 0 |

All 79 added samples came from two gestures.

* [A4 round 3](examples/grid-onsets-a4.log.gz) went from a missed
  tap to a point on scans 602–604 and a release pulse on 605.
* [Lite gentle hold 1](examples/gentle-center-a4lite.log.gz) went
  from nine separate contacts covering 335 of 412 scans to one
  contact covering 411. It began one scan after the reference,
  continued through scan 982 and released on 983.

Two one-scan reference intervals still had no report. One was
[A4 round 1](examples/grid-onsets-a4.log.gz). The other came
after a three-scan gap at the end of a
[slow Lite lift](examples/slow-singles-a4lite.log.gz). A reference
threshold crossing alone cannot establish a deliberate tap.

### What happened to the second finger?

Both models reported both fingers on **3,030 of 3,033** paired
scans across ten Lite pair intervals. Both missed the first paired
scan twice and the last paired scan once. Neither dropped a finger
inside a pair, added a second point to a single reference contact,
switched a continuing finger’s ID or cancelled tracking. All report
and release pulses followed the contact state. The marked A4 had
no two-finger returns after lift in this set.

### How far did positions move?

On the 12,695 contact samples shared by both models, the largest
change was 11.31 sensor units, under a fifth of the 64-unit electrode
spacing. Mean distance from the untouched reference went from 11.89
to 11.69 units. Some gestures moved farther from the reference.
The largest distance among the 79 added samples was 14.56 units.
The reference measures agreement with a different calibration of
the same readings. Physical finger positions were not measured.

These recordings helped select the rule. Next check the paused
correction in simulation against fixed inputs and the Python model.
Keep the [constructed returns to zero](#151-can-we-check-the-startup-baseline-only-on-the-first-report)
as explicit failure cases. Fresh device checks are still needed.

## 154. Does the controller reproduce the smaller lift margin?

Yes. The [lab program](firmware/margin.s) matched the
[Python model](lab/margin_probe.py) on **63,951 scans** in QEMU.
That includes 4,501 scans across 196 fixed cases and 59,450 scans
from 58 recorded A4 and Lite held starts. Every report, recovery
state, peak, interrupt decision and all 141 shifts agreed on each
scan. This isolates the lift correction with the existing secondary
peak checks. The later approach and mixed-pair rules from
[153](#153-does-the-smaller-lift-margin-preserve-active-contacts)
remain offline.

After a pause, a single 180-count drop and a neighboring 116-count
drop produced shifts of 162 and 98. The sweep admitted only the
physical neighbors of each of the 140 possible leaders. Home still
counted toward overflow before exclusion. Ordinary recovery kept
its 64-count margin. Both [constructed false holds](#151-can-we-check-the-startup-baseline-only-on-the-first-report)
also appeared on the controller for **12 of 12 scans** each.

The program grew from 3,836 to 4,040 bytes (30 to 32 pages).
Adding the existing fixed inputs and timing stores in a trial
assembly took 4,092 bytes, leaving four bytes before the input
table. Check timing on the controller before trying live gestures.
The release program is unchanged.

See the [simulation procedure](docs/experiments/startup.md#154-check-the-paused-lift-correction-in-sparc).

## 155. Does the paused lift search fit in one scan?

**Yes on the Lite’s eight fixed inputs.** [QEMU and the Lite](docs/experiments/startup.md#155-time-the-paused-lift-search)
each matched Python on all 112 scans. The 4,092-byte
[program](firmware/margin_replay.s) ends four bytes before the table
at `0x1000`. Every input grid read back from the Lite’s verification
slots matched the selected bank. No missing or stale scans appeared.

The [recording](examples/margin-replay-a4lite.log.gz) gives the
following shortest waits from the first eligible correction on scan
22 through scan 30. A longer wait means more time left before the
next scan. The percentages use the earlier
[empty wait](#42-do-the-two-contact-calculations-fit-in-one-scan) of
18,644 polls.

| Input | Shortest wait (polls) | Estimated interval left |
|---|---:|---:|
| Retry with an isolated leader | 17,269 | 92.6% |
| Three dense rows | 17,119 | 91.8% |
| Corner surrounded by weak drops | 17,313 | 92.9% |
| Add a strong drop on the next scan | 17,603 | 94.4% |
| Reject additions on overflow | 17,503 | 93.9% |
| Recovered contact at threshold | 16,000 | 85.8% |
| Two supported peaks | 15,867 | 85.1% |
| Twelve peaks with decreasing limits | 12,535 | 67.2% |

The isolated drop stayed uncorrected through nine attempts. The dense
case corrected the leader and all eight neighbors. The corner accepted
only three neighbors. A later strong drop joined once, while overflow
or a corrected peak of 180 preserved just the original pair.

The slowest case again came from [checking twelve peaks](#129-can-we-measure-the-time-left-after-checking-secondary-peaks).
The single return, pair and cancellation each produced one release
pulse decision on scan 29 and silence on scan 30. These results
support trying live gestures. Fixed inputs cannot establish touch
accuracy or verify the electrical pulse on GPIO9.

## 156. Can the marked A4 recover a gentle return after an interruption?

**It missed the entire gentle hold.** In the [marked A4 run](examples/margin-lifts-a4.log.gz)
a finger held at startup was joined by a bottom tap. After both fingers
lifted, the controller applied the new correction. The untouched
calibration showed a center contact on 320 scans after the gentle
return cue. The corrected peak also reached 180 on all 320, yet none
became a report.

The rise check explains the miss. It compares the peak and its
neighbors with a recent clear reading, subtracting the median change
across the screen. With a slow approach, that reading can already
contain part of the touch. Even the largest measured rises across
those 320 scans fell short of the requirements.

| Rise in counts | Required | Live rule | Wait in replay |
|---|---:|---:|---:|
| Peak | 64 | 31 | 46 |
| Second strongest neighbor | 64 | 17 | 25 |
| Third strongest neighbor | 32 | 12 | 16 |

Each maximum is independent. [Wait](#140-can-a-slow-approach-keep-the-last-clear-reading)
retains the clear reading for up to eight scans. Neither Wait nor
the additional Grow4 check recovered this hold. Lowering the
correction margin alone cannot rescue a peak that already clears
the level check.

### What did the smaller margin change?

For the normal return the live program produced **349 of 386**
reference samples in one contact. It started on time and released
37 scans early. Of the misses, 24 fell below 180 after correction
and 13 crossed 180 but failed the rise check. Replaying the same
readings with the previous lab rule gave 344 samples. Admitting
weaker neighbors while keeping 64 counts gave 334. Only the
18-count version ran on the A4.

On the [earlier Lite hold](examples/gentle-center-a4lite.log.gz)
from round 1, the new correction alone still gave 127 of 412 scans
in 39 runs. With Wait the 64-count rule gave 335 in nine runs and
the 18-count rule gave 411 in one. This explains why the
[full offline result](#153-does-the-smaller-lift-margin-preserve-active-contacts)
does not transfer directly to the current controller.

### Did the recorder lose any scans?

All 5,716 scans from the [idle](examples/margin-idle-a4.log.gz)
and gesture recordings matched Python and QEMU. Both untouched
starts stayed quiet through expiry. The hands-off return had zero
reports and pulse decisions after the cue. The normal contact had
one release pulse followed by silence. No unexpected Home, extra
finger or cancellation appeared. The pulse decisions describe
controller output. Electrical delivery was not measured.

The [procedure](docs/experiments/startup.md#156-check-live-returns-on-the-marked-a4)
uses an untouched calibration as a comparison on the same readings.
One trial per cue cannot estimate a miss rate. Next compare longer
clear references with the recorded slow approach and the constructed
false holds before changing the rise thresholds.

## 157. How long must the clear reference survive?

**At least 18 scan intervals for a quiet reading to
support a detection in this recording.** On the [marked A4 gentle return](examples/margin-lifts-a4.log.gz)
the live rule and Wait both missed all 320 reference-active samples.
A reading from scan 558 let scan 576 pass without relaxing any
rise threshold. This was enough to start a report. It lasted only
three scans.

| Reference | Test scan | Peak rise | Second neighbor | Third neighbor | Strongest unshifted neighbor |
|---:|---:|---:|---:|---:|---:|
| Required | | 64 | 64 | 32 | 24 |
| 558 | 576 | 201 | 73 | 33 | 73 |
| 558 | 579 | 232 | 93 | **30** | 93 |
| 551 | 574 | 190 | 72 | 32 | 72 |

On scan 579 the peak rose even farther. The third neighbor fell
two counts short. The controller needs support on every recovered
scan, so finding the start alone cannot keep the hold continuous.

### Can the detector select a useful reading in time?

The [offline test](docs/experiments/startup.md#157-vary-the-age-of-the-clear-reference)
kept one earlier reading when the corrected signal entered the
approach range on scan 561. Each row below uses the same rule and
a different position in the preceding quiet run.

| Reading kept | Age at acceptance | Reported scans | Hits out of 320 | Outside reference |
|---:|---:|---:|---:|---:|
| 560 | 25 | 585–587 | 3 | 0 |
| 558 | 18 | 576–578 | 3 | 0 |
| 552 | 23 | 575–628 | 54 | 0 |
| 551 | 23 | 574–910 | 320 | 17 |
| 550 | 21 | 571 only | 0 | 1 |

Keeping scan 551 yielded one continuous contact. It included one
sample before the first reference point, 14 below-threshold samples
inside the hold and two after the last point. These are differences
from the untouched calibration. Physical contact times are unknown.
Moving the saved reading by one scan in either direction lost most
or all of the hold. This single trial gives us little reason
to expect depth ten to work reliably on another hold.

### Did other starts change?

Compared with Wait, depths 3, 10 and 11 changed outputs on only
three of 61 held starts. Besides the marked A4 gentle hold, these
were Lite gentle-center round 4 and slow-pairs round 3. The marked
A4 normal return and hands-off control stayed unchanged. All 22
idle starts were silent. Each recording ended quietly and pulse
decisions agreed with contact and release.

Both [constructed false holds](#151-can-we-check-the-startup-baseline-only-on-the-first-report)
still lasted 12 of 12 scans. Keep the firmware unchanged. Next test
whether using several quiet samples makes the result less sensitive
to any one reading while preserving clean releases.

## 158. Does combining quiet readings make recovery less sensitive to timing?

A ten-scan median recovered all 320 reference-active samples of
the [marked A4 gentle hold](examples/margin-lifts-a4.log.gz) at
three consecutive placements. A single quiet reading worked at
only one. The median still lost the hold when the window moved
one scan past that range.

### Where did the window work?

The approach began on scan 561. Skipping four readings means
taking the median of scans 547–556 at each electrode and leaving
out 557–560. The [offline sweep](docs/experiments/startup.md#158-combine-quiet-readings-before-a-return)
kept the same 18-count correction and all four rise thresholds.

| Newest quiet readings skipped | Single reading | Mean of ten | Median of ten | Reported scans with median |
|---:|---:|---:|---:|---|
| 2 | 3 | 54 | 309 | 575–890 |
| 3 | 53 | 54 | 320 | 575–910 |
| 4 | 54 | 309 | 320 | 575–910 |
| 5 | 4 | 309 | 320 | 575–910 |
| 6 | 49 | 0 | 0 | 571 only |

Counts are hits out of 320. The single reading worked best at
skip 9, reporting 574–910. No mean covered the whole hold at
more than one placement. Of the widths tested, only the ten-scan
median covered it at three adjacent placements.

The continuous report from 575 through 910 included 14 internal
dips below the untouched calibration threshold and two scans
after its last point. Physical lift time is unknown.

### Why did the adjacent placements fail?

* Skipping two readings let the A4 acquire on 575. On 891 the
  corrected peak was still 214, above the required 180. The
  third neighbor rose by 31 counts, one short of 32.
* Skipping six gave an early point on 571. The corrected peak
  fell to 178 on 572. The first point had already consumed the
  saved reference, leaving no retry for the main hold.
* On [Lite gentle-center round 4](examples/gentle-center-a4lite.log.gz),
  skipping two gave just **1 of 406** samples. The third neighbor
  fell from 34 to 30 on the second scan even as the corrected
  peak climbed from 210 to 220. Skipping three through six gave
  404 of 406. Wait alone gave 398.

### What else changed?

Across seven settings, outputs differed from Wait on only three
of 61 held starts. The third was Lite slow-pairs round 3, where
all seven covered 341 of 342 samples, up from 325. The normal
A4 hold still ended 37 scans early (349 of 386). The hands-off
return and all 22 idle starts stayed quiet. All recordings passed
the pulse, Home, cancellation and final release checks.

All 144 settings still reported both
[constructed false holds](#151-can-we-check-the-startup-baseline-only-on-the-first-report)
for 12 of 12 scans. The window was selected on one A4 hold.
Keep the firmware unchanged. Next test whether retaining a
reference briefly after a one-scan contact permits a retry
without introducing duplicate taps or delaying release.

## 159. Can we retry a brief contact without reporting two presses?

Yes, if we wait one scan before publishing a recovered point.
In the [offline replay](docs/experiments/startup.md#159-retry-a-quiet-reference-after-a-brief-contact),
both readers recovered a continuous hold after an isolated first
point. Publishing that point immediately split each gesture into
two presses. Confirmation lost a constructed one-scan tap that
needed recovery.

### What changed on the two difficult holds?

Both examples use a ten-scan median from
[158](#158-does-combining-quiet-readings-make-recovery-less-sensitive-to-timing).
The marked A4 skips six recent quiet readings and the Lite skips
two. These placements each produced a single point before retry.

| Reader and policy | Reported scans | Reference samples covered | Presses |
|---|---|---:|---:|
| A4 once | 571 | 0/320 | 1 |
| A4 immediate retry | 571, 575–910 | 320/320 | 2 |
| A4 confirmed retry | 576–910 | 319/320 | 1 |
| Lite once | 605 | 1/406 | 1 |
| Lite immediate retry | 605, 607–1008 | 403/406 | 2 |
| Lite confirmed retry | 608–1008 | 401/406 | 1 |

The A4 retry used the same window at ages 26 and 30 scans.
The Lite used its window at ages 13 and 15. Continuing contact
kept one ID under confirmation. The final release pulse was on
911 for the A4 and 1009 for the Lite with either retry policy.
The A4 report included the same 14 internal dips and two samples
past the last reference point as in 158. The reference comes from
an untouched calibration of the same readings. Physical contact
times are unknown.

### What does confirmation cost?

For constructed taps needing the saved reference, confirmation
reported zero, one and two points for taps lasting one, two and
three scans respectively. The suppressed tap produced no pulse.
Every reported tap released on the first clear scan. Ordinary
raw taps of all three lengths passed immediately.

Across the three placements, only three of 61 held starts changed
from the corresponding single-use rule. In the other placements
on those two holds and on Lite slow-pairs round 3, confirmation
removed only the first point. The A4 normal return still ended
37 scans early. The hands-off return and all 22 idle starts stayed
quiet. Both constructed false holds still lasted 12 of 12 scans.
The existing path already admits them without the saved median.

Keep the firmware unchanged. Next measure how often brief taps
in recorded gestures actually depend on one recovered scan before
deciding whether to accept the cost of confirmation.

## 160. Does confirmation lose recorded short taps?

**No additional cued taps were lost.** Immediate and confirmed
retry each detected 25 of 26 center retaps. At all three median
placements, the two rules produced identical points, IDs and
pulses throughout each tap window. Every detected tap had at
least two reported scans. These recordings cannot tell us how
often a real tap needs just one scan from the saved median.

| Reader | Taps detected | Reference scans covered | Late starts | Early releases |
|---|---:|---:|---:|---:|
| A4 | 5/6 | 16/23 | 4 | 1 |
| Lite | 20/20 | 113/120 | 2 | 5 |

Relative to the untouched calibration, the late starts lagged
by one or two scans. Early releases led by one. Neither rule
split a tap or released late. The [audit](docs/experiments/startup.md#160-audit-short-taps-under-confirmation)
scored the same gestures at each placement.

### Which short signals reached the detector?

* On [A4 grid-onsets](examples/grid-onsets-a4.log.gz) round 1,
  only scan 632 crossed 180 under the untouched calibration.
  Its peak was 198 there, 97 under held-start calibration and
  122 after correction. Recovery had never paused. Neither rule
  had a point to confirm.
* On A4 round 3 the corrected peaks were 205, 198 and 203. Both
  rules preserved all three points on scans 602–604 and the
  release pulse on 605, matching [153](#153-does-the-smaller-lift-margin-preserve-active-contacts).
* On [Lite slow-singles](examples/slow-singles-a4lite.log.gz)
  round 1, scan 976 followed a hold and three clear scans.
  Its reference peak was 194 and its corrected peak was 101.
  No tap was cued there. Counting it as a missed tap would
  confuse a lift with a separate gesture.

Across all 61 held starts, confirmation preserved some coverage
of every reference interval that immediate retry detected.
Separate threshold crossings during a long hold can belong to
the same gesture.

### What can the recordings miss?

Moving a constructed return relative to the 32-scan expiry
exposed the cost of waiting. Of 30 timings per length, 21 let
the saved reference admit the burst. The other nine expired
before arrival under both policies.

| Burst length | Immediate detections | Confirmed detections | Immediate splits | Confirmed splits |
|---:|---:|---:|---:|---:|
| 1 scan | 21/30 | 0/30 | 5 | 0 |
| 2 scans | 21/30 | 21/30 | 5 | 0 |
| 3 scans | 21/30 | 21/30 | 5 | 0 |

For each length, immediate retry also produced five early
presses with no overlap after expiry. Confirmation removed
them. Confirmed detections began one scan later and released
on the first clear scan. These are variations on one recorded
approach. They cannot establish a real-world miss rate.

Carry confirmation forward for the saved reference only. Keep
ordinary taps immediate. Before implementing a ten-scan median
on the controller, check whether a cheaper reference with the
same retry rule preserves these gains. Firmware is unchanged.

## 161. Can two quiet readings replace the median?

**Prototype two snapshots, updated every third quiet scan.**
Copy the reading from six scans ago and keep the older of the
last two copies for a gradual approach. At every tested sampling
offset this matched the tap and release behavior of a fixed
ten-scan delay. The [offline comparison](docs/experiments/startup.md#161-compare-the-cost-of-saved-references)
kept confirmation, one retry and the original 32-scan expiry.

### Why these ages?

On the marked A4, a single reading 10–19 scans old at the start
of the approach covered all 320 reference samples in one press.
At age 9 it covered only 53. At age 20 the backup expired before
the second crossing. The mean of two first reached 320 at age
12, the median of three at 11 and the median of ten at 17.
Age always counts from the oldest input.

The [existing ring](firmware/coordinates.inc) holds the current
grid and seven previous ones. By copying from six scans back
every third quiet scan, the older snapshot is 10–12 scans old
when the approach begins. Copying the current grid every ninth
scan instead gives ages 10–18, leaving less time for a retry.

| Reference | Extra grid bytes | Copies per nine quiet scans | Values to combine at approach |
|---|---:|---:|---:|
| Median of ten, skip four | 1,960 | 9 | 1,400 |
| Single reading, age ten | 840 | 9 | 0 |
| Two snapshots, every ninth scan | 560 | 1 | 0 |
| Two snapshots, every third scan | 560 | 3 | 0 |

These are steady-state estimates for packed grids. A copy moves
70 words, following the [existing reference copy](firmware/rise.inc).
The median and fixed delay need seven and three older grids beyond
the ring respectively. The estimate excludes counters, the existing
active reference and the work to install it. Timing, code size and
available RAM still need controller checks.

### Did any recorded gestures change?

Across 61 held starts the only change from the skip-four median
was one earlier point on the A4 gentle return, scan 575. Both
snapshot schedules reported 575–910 (320/320) on the A4 and
606–1008 (403/406) on the Lite. The normal A4 return still ended
37 scans early. All 26 cued tap windows matched the median,
including the [missed A4 tap](#160-does-confirmation-lose-recorded-short-taps).
The hands-off return and all 22 idle starts stayed quiet.

### Does the extra time matter?

Each entry counts detections across ten arrival times. Ranges
cover all starting offsets for that schedule.

| Reference | One scan | Two scans | Three scans |
|---|---:|---:|---:|
| Median of ten, skip four | 0 | 7 | 7 |
| Single reading, age ten | 8 | 10 | 10 |
| Every ninth scan | 2–8 | 4–10 | 4–10 |
| Every third scan | 8 | 10 | 10 |

The one-scan detections still needed two consecutive signals.
When the sample just before the burst qualified, the burst itself
confirmed it. Removing that preceding sample in the two earliest
timings lost the one-scan burst. Removing the burst entirely gave
no reports or pulses. No detected burst split or released late.

Both constructed false holds still produced 12 of 12 reports.
The timing sweep reuses one A4 approach. These results justify
a prototype on the controller. The release firmware is unchanged.

## 162. Can the controller save the right quiet grids?

**Yes in QEMU.** The [SPARC probe](firmware/snapshot_probe.s)
matched the [Python schedule](lab/snapshot_probe.py) on 86,235
scans. That includes 856 scans in 26 synthetic cases, 304 across
eight fixed input banks and 85,075 in 83 recorded A4 and Lite
starts. Both 140-cell snapshots, their selector, the collection
phase or frozen age and the shift count agreed on every scan.

This probe observes the [three-scan schedule](#161-can-two-quiet-readings-replace-the-median)
alongside the existing lift correction. It leaves admission,
tracking and release to the margin program. All reports, recovery
status and interrupt decisions still matched that program's model.
The saved grids have no effect on touch reports yet.

### Which readings did the probe keep?

| Recording | Approach scan | Selected source | Age at approach | Age at first confirmed point in Python |
|---|---:|---:|---:|---:|
| [A4 gentle return](examples/margin-lifts-a4.log.gz) | 561 | 550 | 11 | 25 at 575 |
| [Lite gentle return 4](examples/gentle-center-a4lite.log.gz) | 604 | 593 | 11 | 13 at 606 |

On the marked A4 the probe kept scan 550 through scan 582
and expired it on 583. Only Python uses the saved reading to
admit and confirm a touch. The fixed checks covered all three
possible starting ages,
raw screen and Home contacts, a return below 116, a change in
corrections and an overflow that leaves the original shifts intact.

### Where does it fit?

The probe adds 308 bytes to the 4,040-byte margin program.
The fixed-input version is 4,404 bytes, past the previous table
at `0x1000`. Only the new [fixed probe](firmware/snapshot_replay.s)
moves its fourteen input grids to `0x3600`. The table survived
each simulation unchanged.

| Controller addresses, inclusive | Use |
|---|---|
| `0x0000–0x117f` | Largest new program, padded to 35 pages |
| `0x2000–0x22ff`, `0x2400–0x262f` | Peak grid and queue |
| `0x2800–0x280f` | Three state words and one reserved word |
| `0x2810–0x2927`, `0x2928–0x2a3f` | Two 280-byte snapshots |
| `0x2c00–0x2d17` | Existing active reference |
| `0x3000–0x3283`, `0x3400–0x3437` | Shifts, tracking state and correction groups |
| `0x3600–0x45ff` | Fixed table with page padding, below calibration data at `0x4680` |
| `0x5400–0x5dff` | Eight existing 320-byte verification slots |

The [simulation](docs/experiments/startup.md#162-check-quiet-snapshots-in-sparc)
checks the address layout and contents. Physical scan timing and
RAM behavior still need a reader test. The release is unchanged.

## 163. Do quiet snapshots fit between scans on the Lite?

**Yes for these fixed inputs.** The [Lite replay](examples/snapshot-replay-a4lite.log.gz)
matched Python on 320 consecutive post-calibration slots across nine
resets. Every input table survived readback. All phases, final state
words and both saved grids matched, including an untouched pair of
slots and a pair with different values in every cell.

| Scan type | Scans | Shortest wait (polls) | Median wait (polls) |
|---|---:|---:|---:|
| Copy one grid | 59 | 17,808 | 17,824 |
| No copy, including active contacts | 261 | 12,529 | 17,857 |

Longer waits mean more time left. For 56 copies the next scan
used the same input and stayed quiet. The copy left **34.5 fewer
polls** at the median (range 23–43), about 0.19% of the
[empty interval](#42-do-the-two-contact-calculations-fit-in-one-scan)
of 18,644 polls. This paired estimate excludes two copies at the
end of a run and one followed by a different grid.

The shortest wait came from the twelve-peak case on scan 28,
leaving about 67% of the interval. The [margin control](examples/snapshot-control-a4lite.log.gz)
on the same bridge left 12,534 polls there. The two programs agreed
on corrections, tracked reports and pulse decisions for all 112
shared scans. This measures the cost of saving grids. Using them
to decide which touches to report still needs a separate test.

The first ESP32-S3 bridge build loaded but never answered the
initial USB query. Sharing 16-byte pieces of the fixed inputs
reduced their storage from 39,296 to 19,072 bytes. The smaller
bridge completed both runs. The [procedure](docs/experiments/startup.md#163-time-quiet-snapshots-on-the-lite)
uses RAM only. The released touch program is unchanged.

## 164. When does an older grid support a missed touch?

**Four recorded returns qualified.** The [controller probe](firmware/snapshot_support.s)
found 73 scans where the usual margin check rejected the corrected peak
and the older grid supported it. It recorded each decision without
consuming the grid or publishing a point. None came from the 22 idle
starts or the 26 cued tap windows.

| Recording | Saved scan | Older grid alone passed | Untouched calibration | Wait | Wait with confirmed retry |
|---|---:|---|---:|---:|---:|
| [A4 gentle return](examples/margin-lifts-a4.log.gz) | 550 | 571, 574–582 | 575 | Missed | 575 |
| [Lite gentle 1](examples/gentle-center-a4lite.log.gz) | 559 | 572–591 | 571 | 572 | 572 |
| [Lite gentle 4](examples/gentle-center-a4lite.log.gz) | 593 | 605–625 | 603 | 611 | 606 |
| [Lite slow pair 3](examples/slow-pairs-a4lite.log.gz) | 579 | 590–611 | 589 | 592 | 591 |

The last three columns give the first threshold crossing or report
after the return cue. The untouched calibration is a comparison point.
We do not know the physical instant of contact. [Wait](#140-can-a-slow-approach-keep-the-last-clear-reading)
and [confirmed retry](#161-can-two-quiet-readings-replace-the-median)
are Python replays. The SPARC probe still reports the margin result.

The A4 signal qualified once on 571 and then fell below threshold.
Requiring another qualifying scan and allowing a retry lets the
Python model ignore that brief signal and report on 575. Wait alone
already starts Lite gentle 1 at 572. Adding the fallback brings the
other two Lite starts forward by five scans and one scan respectively.

[QEMU](docs/experiments/startup.md#164-check-support-from-the-older-grid)
matched Python on 86,260 scans across 41 controls and 83 recordings.
The active reference, pending or active flag, shifts, positions, IDs,
Home and pulse decisions stayed consistent with the margin program.
Both constructed false holds still lasted 12 scans through that path.

The 4,476-byte probe fits in 35 pages. The [previous timing test](#163-do-quiet-snapshots-fit-between-scans-on-the-lite)
covered copying. The additional neighborhood and median checks still
need timing on a reader. The release is unchanged.

## 165. Does waiting preserve a slow touch on the controller?

**Yes in replay.** On one [Lite hold](examples/gentle-center-a4lite.log.gz)
the previous margin probe reported 39 separate contacts. The
[Wait probe](firmware/approach_wait.s) reported one, covering 411
of 412 scans above threshold under the untouched calibration.
It also recovered three missed Lite holds and a marked A4 tap.

These are the five starts where reports or pulse decisions changed.
Counts refer to scans in the return gesture that also crossed the
untouched threshold. Physical contact times are unknown.

| Recording | Margin | Wait | First and last Wait reports |
|---|---:|---:|---:|
| [A4 onset 6](examples/grid-onsets-a4.log.gz) | 0 | 3 | 606–608 |
| [Lite gentle 1](examples/gentle-center-a4lite.log.gz) | 127 | 411 | 572–982 |
| [Lite gentle 4](examples/gentle-center-a4lite.log.gz) | 0 | 398 | 611–1008 |
| [Lite gentle control 1](examples/gentle-control-a4lite.log.gz) | 0 | 405 | 549–953 |
| [Lite slow pair 3](examples/slow-pairs-a4lite.log.gz) | 0 | 325 | 592–916 |

Each changed return produced one continuous contact. The A4 tap
kept the clear grid on scan 605, reported on 606–608 and pulsed
once on release at 609. Across the 26 cued tap windows, detection
rose from 24 to 25. Neither probe split a tap or released one late.
The [remaining A4 miss](#160-does-confirmation-lose-recorded-short-taps)
never reached the corrected threshold. All 22 idle starts stayed quiet.

### What still needs the saved grid?

Of the [73 previously observed candidates](#164-when-does-an-older-grid-support-a-missed-touch),
Wait handled 55. The older grid alone still qualified on 18 scans.
On the [marked A4](examples/margin-lifts-a4.log.gz) these were 571
and 574–582. Wait missed the entire gentle return. On the Lite they
were 605–610 in gentle 4 and 590–591 in slow pair 3, immediately
before Wait reported each touch. The probe records those decisions
without using them. Both constructed false holds still occur.

[QEMU](docs/experiments/startup.md#165-check-the-eight-scan-wait-rule)
matched the Python Wait model on 86,626 scans across 59 controls
and 83 recordings. The probe is 4,632 bytes in 37 pages. It adds
one state word at `0x3288`. Timing on a reader remains unmeasured.
The release is unchanged.

## 166. Can a retry recover a gentle hold without an extra press?

**Yes on the [marked A4 recording](examples/margin-lifts-a4.log.gz).**
The [probe](firmware/confirmed_retry.s) kept scan 571 private.
Support disappeared, then returned on 574. The controller published
one press on 575, kept it through 910 and pulsed on release at 911.
Neither provisional scan assigned a finger ID or pulsed the interrupt.

When [Wait](#165-does-waiting-preserve-a-slow-touch-on-the-controller)
misses a rise supported by the older quiet grid, the probe installs
that grid as the active reference. The next scan must pass the
normal check to report a point. One more attempt is available if
the first rise disappears. The retry keeps the original age limit
of 32 scans. A passing current reference retires the fallback.

### Which reports changed?

Only three of 61 held starts changed. Each new interval was continuous.
The table counts scans with at least one screen point, including
scans below the threshold under the untouched calibration.

| Recording | Wait | Confirmed retry | Scans above the reference threshold covered |
|---|---:|---:|---:|
| Marked A4 gentle hold | None | 575–910 | 320 |
| [Lite gentle 4](examples/gentle-center-a4lite.log.gz) | 611–1008 | 606–1008 | 403 |
| [Lite slow pair 3](examples/slow-pairs-a4lite.log.gz) | 592–916 | 591–930 | 340 |

The A4 press spanned 14 below-threshold scans within the hold and
two after the last reference crossing. The recording cannot tell
us the physical lift time. Both probes detected 25 of 26 cued taps
with no splits or late tap releases. The [remaining miss](#160-does-confirmation-lose-recorded-short-taps)
was unchanged. All 22 idle starts stayed quiet. Both
[constructed false holds](#151-can-we-check-the-startup-baseline-only-on-the-first-report)
still lasted 12 of 12 scans on the ordinary recovery path.

### How much time remained?

The [Lite run](examples/retry-replay-a4lite.log.gz) used seven fixed
inputs in RAM. All 252 scans matched Python. The nine provisional
decisions left at least 17,023 wait polls (median 17,025). The
smallest wait was 12,510 polls when confirming twelve peaks with
distinct limits. More polls mean more time left before the next
scan. These inputs test controller timing. Live gestures with the
new probe remain untested.

[QEMU](docs/experiments/startup.md#166-check-confirmed-retry-and-time-it-on-the-lite)
matched Python on 69 controls, 83 recordings and the seven fixed
inputs, 87,274 scans in total. The probe uses 4,732 bytes in 37
pages and one additional state word at `0x328c`. The fixed version
uses 4,824 bytes in 38 pages. The release is unchanged.

## 167. Does confirmed retry match live input on the Lite?

**The controller matched Python, but recovery still lost real
touches after interrupted startup.** In the [four live rounds](examples/retry-lifts-a4lite.log.gz)
a finger stayed on the center through calibration. A second finger
tapped near the bottom before both lifted. This tests a difficult
startup sequence. It does not estimate failure rates during reading.

### Which touches reached the reader?

Each ratio counts reported scans against the same samples under
untouched calibration, starting at the return cue. Runs count
separate appearances of the center point.

| Return gesture | Center | Center runs | Bottom | Both together |
|---|---:|---:|---:|---:|
| Gentle hold | 377/398 | 6 | — | — |
| Quick tap | 0/7 | 0 | — | — |
| Lift bottom first | 81/444 | 42 | 181/182 | 42/182 |
| Lift center first | 9/348 | 1 | 269/269 | 0/180 |

The [Wait comparison](lab/retry_live.py) gave identical reports
and pulses in the first three rounds. In the fourth, Wait missed
the center entirely. The [live probe](firmware/retry_live.s)
recorded a rejection on scan 563, a provisional pass against the
older grid on 564 and a confirmed point on 565. Scan 564 stayed
silent. The point lasted through 573 and released on 574, well
before the bottom finger joined on 731. No other scan used the
older grid. No return produced a Home event, cancellation, ID
switch between regions or extra point relative to the reference.
All four ended quiet.

### Why did the tap disappear?

The corrected peak reached 185–386 on scans 552–558, above the
180 threshold throughout. The strongest rise at a neighboring cell
without a startup correction reached only 20. The [rise check](firmware/rise.inc)
requires 24. The abrupt tap skipped the gradual approach that
would have armed the older grid.

That check also cut short the fourth return. On 574 the corrected
peak was 445 and the unshifted neighbor rose by 19. The detector
then replaced the clear grid with a reading taken during contact.
In the first round, nine of the 21 missed scans fell below 180.
The other twelve crossed 180 but failed the rise checks. A lower
peak threshold alone cannot account for these gaps.

### What did the recorder verify?

Both [idle trials](examples/retry-idle-a4lite.log.gz) stayed clear.
Across 6,983 scans including reference startups, Python and QEMU
matched the decisions, reports and pulses. The four held starts
left at least 15,767 polls before the next scan. The 69 simulated
controls also matched, including the two [known false holds](#151-can-we-check-the-startup-baseline-only-on-the-first-report).

The first idle attempt stopped on scan 17. A halfword store
duplicated the diagnostic value into the Home sample over I2C.
The 4,788-byte [probe](docs/experiments/startup.md#167-check-confirmed-retry-on-live-input)
writes both halves together. Only the corrected captures are included.
Both runs used RAM and rebooted the Lite. The release is unchanged.

## 168. Should the neighbor test change after first contact?

**Keep 24 counts for both stages.** Requiring only 20 to start
a contact recovered the [missed Lite tap](#167-does-confirmed-retry-match-live-input-on-the-lite)
but admitted more false presses in the disturbance test. Requiring
16 to continue a contact prolonged some of those false presses.
Neither change fixed the interrupted holds.

### How much did the real gestures improve?

The [offline replay](lab/neighbor_gates.py) varied only the rise
required on a neighbor without a startup correction. A continuation
requires a visible corrected point on the preceding scan, with the
strongest cell in the same spot or one cell away. A provisional
decision alone cannot qualify the next scan for the lower limit.

| Start / continue | Cued taps detected | Lite tap reports (552–558) | Center reports before the second finger (563–730) |
|---|---:|---|---|
| 24 / 24 | 25/27 | None | 565–573 |
| 20 / 24 | 26/27 | 553 | 564–573 |
| 24 / 16 | 25/27 | None | 565–575 |
| 20 / 16 | 26/27 | 553–555 | 564–575 |

Across 65 held starts and 24 idle starts, the combined change
added nine active scans and changed ten interrupt decisions in
four Lite starts. No rule produced an idle contact, split a cued
tap, released a tap late or left an interrupt active at the end.
The [marked A4 hold](#166-can-a-retry-recover-a-gentle-hold-without-an-extra-press)
still extended two scans past its last reference crossing.

The gentle Lite hold still split into six contacts. In the two
lift orders the controller still reported both fingers on 42/182
and 0/180 reference scans. On 139 and 180 missed pair scans
respectively, the raw grid had one peak and the corrected grid
had two. The raw point takes precedence before this neighbor
test runs. No rule changed either pair count or switched IDs
between regions in these rounds.

### What happened with simulated disturbances?

We [added drops and brief rises](docs/experiments/startup.md#168-separate-the-neighbor-tests-for-new-and-continuing-touches)
to the same 192 idle windows for each rule. These counts measure
sensitivity to constructed signals. They cannot estimate how
often those signals occur on a reader.

| Rise at one uncorrected neighbor | 24 / 24 | 20 / 24 | 24 / 16 | 20 / 16 |
|---|---:|---:|---:|---:|
| None, windows with a press | 0 | 0 | 0 | 0 |
| 20 for one scan, windows with a press | 45 | 97 | 45 | 97 |
| 24 then 20, windows with a press | 105 | 169 | 105 | 169 |
| 24 then 20, existing presses extended vs 24 / 24 | — | 0 | 70 | 70 |

With all four drops corrected, no press outlasted the injected
rise. The lower continuation limit kept a false point through
the second, weaker scan in 70 windows. Both original
[false holds](#151-can-we-check-the-startup-baseline-only-on-the-first-report)
still lasted 12 of 12 scans under every rule. The firmware and
release are unchanged.

## 169. Can a single scan distinguish a tap from a rebound?

**A partial rebound can look like the missed Lite tap.** Both
[original false holds](#151-can-we-check-the-startup-baseline-only-on-the-first-report)
ended with the peak and its three neighbors back at their startup readings.
That suggested rejecting signals near zero. But when we simulated a
half return, 210 of 576 trials produced a false press with all four
readings still below −64. A check for zero would let those through.

### Which misses could the neighbor test recover?

In the [recorded Lite run](#167-does-confirmed-retry-match-live-input-on-the-lite),
nine of the gentle hold's 21 missing scans fell below the corrected
threshold. The other twelve failed the joint rise test. During the
seven-scan tap, scan 552 fell six counts short on the second neighbor.
Only 553 and 554 passed both tests. Once the reference changed, the
peak still measured 386 at 555 but its rise was just one count.

The table pairs each peak with its three neighbors ranked by rise.
Raw values are relative to startup. Rises are relative to the current
reference, after removing the panel-wide median change. The last
column includes **all** neighbors without a correction, even when
they rank outside the first three.

| Scan | Corrected peak | Raw readings | Rises | Best uncorrected rise |
|---|---:|---|---|---:|
| Tap 553 | 369 | −140, −137, −63, −82 | 183, 97, 66, 48 | 20 |
| Tap 554 | 381 | −128, −133, −64, −80 | 198, 104, 68, 53 | 20 |
| Early release 574 | 445 | −360, −77, −87, −221 | 426, 164, 67, 41 | 19 |
| Simulated return, Lite window 10, scan 27 | 369 | −108, −119, −97, −92 | 182, 97, 89, 74 | 20 |

### How close did the constructed signals come?

We [replayed 5,376 trials](docs/experiments/startup.md#169-compare-missed-touches-with-partial-rebounds)
over the same 192 idle windows. For each missed scan we counted
synthetic scans with the same preceding contact state and all ten
values within 64 counts. The comparison uses the existing noise
scale to describe similarity. It does not establish a safe cutoff.

| Scan | Already reported | Rejected in the relaxed range | Other rejected |
|---|---:|---:|---:|
| 553 | 54 | 24 | 139 |
| 554 | 57 | 24 | 143 |
| 574 | 0 | 0 | 0 |

The [20 / 16 rule](#168-should-the-neighbor-test-change-after-first-contact)
reported all 24 borderline matches for each tap scan when we replayed
their complete histories. A scan can match both rows. These are
constructed examples, so the counts say nothing about how often
a reader would produce them.

For the early release the closest return differed by 78 counts.
One false continuation matched all four rises within 15 but missed
a raw reading by 83. A single recorded release is too little evidence
to choose a limit. Keep the existing checks and compare consecutive
scans next. This experiment excludes mixed raw and corrected pairs
and changes no firmware.

## 170. Can two weak scans confirm a tap?

**Keep the 24-count requirement.** Accepting two weak readings on
the same electrodes recovered the missed Lite tap. It also created
489 new false presses across 7,680 constructed trials. A single
partial return can satisfy the test twice because both scans use
the same reference.

### What happened on the Lite?

In the [recorded tap](#169-can-a-single-scan-distinguish-a-tap-from-a-rebound),
cell 72 led throughout. Its uncorrected neighbor 82 rose by 20 on
both 553 and 554. The experimental rule (Repeat) accepted 554,
kept the point on 555 and sent a release pulse on 556. That put the
first report two scans after the reference crossing and ended the
contact three scans early.

| Scan | Corrected peak | Neighbor rise with confirmed retry | Neighbor rise with Repeat | Repeat output |
|---|---:|---:|---:|---|
| 552 | 185 | 17 | 17 | None |
| 553 | 369 | 20 | 20 | None |
| 554 | 381 | 20 | 20 | ID 1 |
| 555 | 386 | 7 | 27 | ID 1 |

Confirmed retry replaced the reference after rejecting 554.
Repeat retained it, so the same input at 555 cleared the ordinary
24-count test. That suggests a separate experiment. Keep the
reference for one extra scan without publishing a weak point,
then require full support.

Across 65 held starts and 24 idle starts, the only differences in
reports or interrupts were those three scans, 554–556. Tap coverage
went from 25/27 to 26/27. All idle starts remained quiet. No other
tap, existing ID or pair changed. The early release at 574 in the
other round and the two late scans on the marked A4 remain.

### Why did false presses get through?

On a flat background the simulated peak stayed at 372 on scans
27 and 28. Its neighbor on cell 52 stayed at 20. Both scans passed
against the same retained grid even though **none of the cells
moved between them**. Repeat reported a false press on 28.

The [offline sweep](docs/experiments/startup.md#170-repeat-the-weak-neighbor-check)
reused 192 recorded idle windows. The last four rows vary how long
the uncorrected neighbor rises by 20 during a two-step return.

| Constructed signal | Trials | Press with confirmed retry | Press with Repeat | New presses | Added active scans |
|---|---:|---:|---:|---:|---:|
| Experiment 169 controls | 5,376 | 1,879 | 2,202 | 323 | 323 |
| One scan | 576 | 131 | 131 | 0 | 0 |
| Two scans | 576 | 176 | 259 | 83 | 83 |
| Six scans | 576 | 176 | 259 | 83 | 98 |
| Two scans starting one scan later | 576 | 67 | 67 | 0 | 0 |

A new press means a trial where the control reported no contact
during the return. The two original false holds still lasted all
12 scans. These injections test failure cases and cannot estimate
a reader's false touch rate. No controller or release change.

## 171. Does waiting for a full rise recover the tap safely?

**Keep confirmed retry.** An extra scan recovered a single point
from the missed Lite tap. It also produced 15 new false presses
on the [same 7,680 trials](#170-can-two-weak-scans-confirm-a-tap)
where accepting two weak rises had added 489. A delayed rise on
the uncorrected neighbor exposed more false presses.

### What changed on the readers' recordings?

We kept the earlier reference for one more scan when the same
peak and uncorrected neighbor qualified twice at 20. Neither
weak scan produced a report. The next scan still needed full
spatial support and a rise of at least 24 on that same neighbor.

| Lite scan | Corrected peak | Rise on cell 82 against the retained reference | Result |
|---|---:|---:|---|
| 553 | 369 | 20 | Wait |
| 554 | 381 | 20 | Save the reference once |
| 555 | 386 | 27 | Report ID 1 at (298, 433) |
| 556 | 367 | 15 | Release pulse |

The untouched reference showed contact on 552–558. The new
report began three scans late and ended three scans early.
Across 65 held and 24 idle starts, only the point on 555 and
interrupts on 555–556 changed. Tap coverage rose from 25/27
to 26/27. Idle stayed quiet. Existing IDs, pairs, the other
round's early release at 574 and the two late scans on the
marked A4 were unchanged.

### What can still trigger a false press?

The [simulated returns](docs/experiments/startup.md#171-wait-one-scan-for-full-neighbor-support)
use 192 recorded idle windows. The last three rows each add a
different pulse on cell 52 after two weak rises.

| Input | Trials | New false presses | Added active scans | Changed interrupt decisions |
|---|---:|---:|---:|---:|
| Experiment 170 controls | 7,680 | 15 | 15 | 30 |
| 24 for the extra scan | 576 | 64 | 64 | 128 |
| 24 for three scans | 576 | 64 | 157 | 221 |
| 20 for the extra scan, then 24 | 576 | 15 | 28 | 43 |

The last row looks like the deadline slipped. In all 15 cases
the recorded background brought the measured rise to 24 on scan
29, while the injected rise was still 20. The later pulse on 30
could keep a contact alive. On a flat background the same late
pulse produced no point.

All 9,408 trials ended quiet. No existing point was lost or
changed. Both separate flat false holds still lasted all 12 scans.
These artificial returns test failure cases. They do not measure
the frequency of accidental touches during reading. No firmware
or release change.

## 172. What does confirmed retry improve after a held start?

**Confirmed retry recovered six missed taps and seven missed
holds.** All gains came after a touch interrupted the
initial lift correction. Keep confirmed retry as the starting
point for the next two-finger test. One gentle hold still broke
into six contacts.

The [offline comparison](docs/experiments/startup.md#172-compare-recovery-on-identical-recordings)
gave both models the same 16-scan calibration per start and 91,225 total
scans. Five uses the five-scan recovery in [combined](firmware/combined.s).
Retry uses the full [confirmed retry path](#166-can-a-retry-recover-a-gentle-hold-without-an-extra-press),
including its changes to lift correction and rise checks. This
isolates the recovery algorithms. The released v0.2.1 program uses
64 calibration scans and averages 32 readings per bank. The
recordings here use the second-lowest of eight per bank.

| Reader and held start | Starts | Cued taps | Five detected | Retry detected |
|---|---:|---:|---:|---:|
| A4 interrupted | 7 | 3 | 1 | 3 |
| A4 uninterrupted | 4 | 3 | 2 | 2 |
| Lite interrupted | 43 | 15 | 10 | 14 |
| Lite uninterrupted | 11 | 6 | 6 | 6 |
| Total | 65 | 27 | 19 | 25 |

Neither model split a cued tap or reported one past its reference
window. Both missed the one-scan A4 tap and the [seven-scan Lite
tap](#171-does-waiting-for-a-full-rise-recover-the-tap-safely).
All 15 uninterrupted starts had identical reports and interrupts.
Four A4 and 20 Lite idle starts stayed silent.

### Did holds stay continuous?

| Single-finger return | Five | Retry |
|---|---:|---:|
| A4 reference scans reported | 4/706 | 669/706 |
| Lite reference scans reported | 2,638/5,447 | 5,372/5,447 |
| Holds missed completely | 7/16 | 0/16 |
| Holds split into multiple contacts | 3/16 | 1/16 |
| Missing reference scans between first and last hits | 234 | 18 |

One [gentle Lite hold](examples/gentle-center-a4lite.log.gz)
went from 39 contacts to one. But the first [retry hold](examples/retry-lifts-a4lite.log.gz)
improved from 356 to 377 of 398 scans while splitting from four
contacts to six. A reader could interpret those extra releases as
separate actions. On the [marked A4](examples/margin-lifts-a4.log.gz)
Retry kept the gentle hold active during 14 below-threshold scans
and two further scans after the final crossing.

Across complete recordings the A4 sent 13 release pulses in the
Five replay and 15 in Retry. The Lite went from 206 to 141.
Both models sent a release after every contact and ended quiet.

### Where did the other finger go?

All 12 paired returns were on the Lite. Both models reported two
points on 1,734 scans with two raw peaks and on 394 more after
uninterrupted correction. Retry added 328 paired scans, all in
[rounds 5 and 6](examples/secondary-pairs-a4lite.log.gz), taking
coverage from 2,128 to 2,456 of 3,395 reference pair scans.
No previously reported pair was lost.

On **936 of the 939 remaining misses**, one raw peak took priority
even though applying the available corrections produced two peaks.
The second peak is a candidate. It still needs a check that a
single finger cannot create an extra point.

Across the two replays, 281 points at identical coordinates carried
different IDs in those two rounds. Within each replay, no ID moved to another
reference finger and no continuously matched finger changed ID
on adjacent return scans. The release firmware is unchanged.

## 173. Can Wide recover the missing second finger?

**Wide recovered 427 of the 936 mixed misses.** It also reported
a second finger in 392 constructed trials with just one intended
touch. Keep it in replay. The [comparison](docs/experiments/startup.md#173-check-a-corrected-point-beside-a-raw-point)
adds the [Wide check](#145-can-spatial-support-recover-a-weakening-second-finger)
to confirmed retry when there is one raw point and a possible
second peak after correction.

### What improved on the Lite?

All 427 gains came from [rounds 4–6](examples/secondary-pairs-a4lite.log.gz).
Wide filled 421 missing scans between paired reports. Five more scans came from an earlier join and
one from a later lift. Neither rule kept a second point past its
reference lift.

| Across 12 Lite paired returns | Confirmed retry | With Wide |
|---|---:|---:|
| Both points reported out of 3,395 scans | 2,456 | 2,883 |
| Joins missed completely | 2 | 2 |
| Scans in those missed joins | 370 | 370 |
| Delayed joins | 3 | 3 |
| Total delay on detected joins, in scans | 13 | 8 |
| Missing scans between paired reports | 554 | 133 |
| Scans lost to early lifts | 2 | 1 |

Across [89 recorded starts](#172-what-does-confirmed-retry-improve-after-a-held-start),
Wide preserved every existing coordinate, ID and interrupt. It added
no pair outside a reference pair. Tap coverage stayed at 25/27 and
the 24 idle starts stayed quiet. The gentle Lite hold still split
into six contacts. The marked A4 hold still ran two scans late.

### Why did 509 mixed misses remain?

On 508 scans the controller's reference grid already contained
a touch. We matched each grid to a unique scan and checked it
against the separate untouched calibration. Measuring the rise
against the clear grid just before the cue instead made the second
peak eligible for confirmation on all 508 scans.

| Lite return | Misses with a touch in the reference |
|---|---:|
| [Slow pairs, round 2](examples/slow-pairs-a4lite.log.gz) | 189 |
| [Retry lifts, bottom lifts first](examples/retry-lifts-a4lite.log.gz) | 139 |
| [Retry lifts, center lifts first](examples/retry-lifts-a4lite.log.gz) | 180 |

The controller cannot use the cue. This check only identifies
candidates and does not test whether they would survive confirmation
and tracking. One other mixed miss already had an eligible candidate.
Three further missed pair scans fell outside the mixed case.

### Can one finger produce a false pair?

The [recorded noise controls](#146-does-recorded-noise-pass-the-second-finger-check)
produced no extra points or late lifts across 208 replays. With a
simulated bottom hold, Wide raised upper-finger coverage from
890 to 932 of 972 scans on the A4 and from 1,581 to 1,895 of 1,944
on the Lite. The bottom finger kept its ID.

The [constructed disturbances](#145-can-spatial-support-recover-a-weakening-second-finger)
gave a different result. Wide reported a false pair in 196/240 Band
and 196/240 Local trials. Neither pattern left a second point after
the disturbance. The other 1,680 trials produced none. Confirmed
retry alone produced none across all 2,160 trials. These counts do
not estimate how often the patterns occur during reading. The
release firmware is unchanged.

## 174. Can a separate reference recover both missed joins?

**Yes, but one join took 55 scans and kept dropping out.**
The [offline replay](docs/experiments/startup.md#174-hold-a-separate-reference-for-the-second-point)
recovered 248 of the [508 misses](#173-can-wide-recover-the-missing-second-finger)
where the reference already contained a touch. False pairs also
increased under deliberate disturbances. Keep this out of firmware.

### When should the reference change?

We kept Wide's checks for a second finger and varied which reading
they used to measure a rise. Margin kept an earlier grid while a
corrected peak reached at least 116. Cluster also required nearby
electrodes to rise. Both reset on a reported lift. Quiet used
Margin's threshold even on that first blank report. This mattered
when the center finger was still down despite a gap in reports.

| Rule | Targets with a touch in the reference / 508 | Recovered / 508 | Both reported / 3,395 | Joins detected / 12 |
|---|---:|---:|---:|---:|
| Wide | 508 | 0 | 2,883 | 10 |
| Margin | 319 | 157 | 3,040 | 11 |
| Cluster | 508 | 0 | 2,883 | 10 |
| Quiet | 0 | 248 | 3,131 | 12 |

### What did Quiet still miss?

The earlier grid was below the touch threshold on every target.
Of the 260 targets Quiet still missed, 135 lacked an independently
supported peak and 125 had one but never reached the report on
that scan. A reading below threshold can still include part of
a finger's approach.

| Lite return | Recovered | Insufficient support | Eligible but unreported |
|---|---:|---:|---:|
| [Slow pairs, round 2](examples/slow-pairs-a4lite.log.gz) | 157 | 25 | 7 |
| [Retry lifts, bottom lifts first](examples/retry-lifts-a4lite.log.gz) | 28 | 90 | 21 |
| [Retry lifts, center lifts first](examples/retry-lifts-a4lite.log.gz) | 63 | 20 | 97 |

The slow pair appeared one scan late and ended 32 scans early.
With the bottom finger lifted first, Quiet filled 28 gaps. With
the center lifted first, it took 55 scans to join, missed 48 scans
between paired reports and ended 14 scans early. That left just
63 of 180 scans with both fingers visible.

Across all 89 starts the only report changes were added second
points within reference pairs on the Lite. Existing positions,
IDs, Home, cancellation and interrupts stayed intact. None of
the rules kept a pair past its lift. Tap detection stayed at
25/27 and all 24 idle starts stayed quiet.

### How often did a single touch look like two?

The [208 recorded controls](#146-does-recorded-noise-pass-the-second-finger-check)
showed no false points, late lifts or bottom ID switches. With
a simulated bottom finger, all four rules detected the upper
finger on 932/972 A4 and 1,895/1,944 Lite scans.

In the [constructed trials](#145-can-spatial-support-recover-a-weakening-second-finger)
each separate reference raised false pairs from 196 to 208 of
240 Band trials and from 196 to 208 of 240 Local trials. The
other 1,680 trials stayed clean. The earlier grid can make a
disturbance look like a fresh rise, too. These trials measure
susceptibility to those patterns. Their frequency during reading
remains unknown.

## 175. Does earlier neighbor support distinguish a hidden finger from noise?

**Only with the original timing.** Checking the same neighboring
electrode before and during the visible touch rejected all 416
false pairs from [Experiment 174](#174-can-a-separate-reference-recover-both-missed-joins).
Moving a small rise one scan ahead of the visible touch produced
384 false pairs in 480 trials. Keep both new rules in replay.

### Which finger arrived first?

In three Lite recordings the center finger was already down when
a bottom finger landed. Quiet recovered 248 of the 508 target scans.
Only six of those reports needed a new admission. The other 242
continued an existing position.

| Quiet outcome | Scans | Neighbor up before | Neighbor up during | Same neighbor both times |
|---|---:|---:|---:|---:|
| New admission | 6 | 6 | 6 | 6 |
| Continuing point | 242 | 242 | 242 | 240 |
| Eligible but unreported | 125 | 125 | 125 | 125 |
| Insufficient support | 135 | 135 | 103 | 103 |

[Before](docs/experiments/startup.md#175-compare-neighbor-support-before-and-during-a-join)
required that overlap for new admissions. Either also allowed
three consecutive scans with wide support at the same peak.
Both kept all 248 recovered scans. Across 89 starts, the only
changes came in [Lite round 4](examples/secondary-pairs-a4lite.log.gz)
when both reference peaks first appeared on scan 528. Quiet took
one scan to join, Before took six and Either took three. All
12 joins survived. The visible positions, IDs, lifts, interrupts
and 25/27 taps stayed unchanged.

Reversing the order exposed a larger cost. We added an already
visible bottom finger to the [recorded controls](#146-does-recorded-noise-pass-the-second-finger-check)
and counted upper contacts detected at least once.

| Rule | Lite paired scans / 3,395 in live recordings | A4 upper holds / 56 with simulated bottom | Lite upper holds / 40 with simulated bottom |
|---|---:|---:|---:|
| Quiet | 3,131 | 50 | 40 |
| Before | 3,126 | 36 | 28 |
| Either | 3,129 | 46 | 40 |

Across 208 control replays there were no extra points, late
lifts or bottom ID changes. Single-finger coverage stayed the same.

### What happened when the noise moved?

Each row combines 240 Band and 240 Local trials. Counts are
trials with a false pair. The other 1,680 original trials stayed
clean. No false pair persisted after neighbor support ended.

| Neighbor signal one scan before the bottom touch | Duration | Quiet | Before | Either |
|---|---|---:|---:|---:|
| Original | Original | 416 | 0 | 72 |
| 23 counts | Original | 412 | 0 | 72 |
| 24 counts | Original | 412 | 384 | 384 |
| Original | Four scans longer | 416 | 0 | 416 |
| 24 counts | Four scans longer | 412 | 384 | 412 |

At 24 counts, 48 of the 480 trials also reported a single point
one scan early, even with confirmed retry alone. At 23 counts
there were none. Six distinct inputs up to that point each
occurred eight times. All 48 went on to produce a false pair
with Before, leaving 336 false pairs without a premature report.
Confirmed retry alone produced no pairs. These constructed cases
cannot tell us how often either error occurs while reading.

## 176. Can a flat peak identify a false first touch?

**It identifies the six early inputs, but uneven disturbances
still pass.** The [offline test](docs/experiments/startup.md#176-check-the-shape-of-a-first-touch)
required the corrected peak to stand at least 64 counts above its
third-highest neighbor before publishing a recovered contact.
We call this difference the spread. Keep the firmware unchanged.

### How different were the first readings?

In [Experiment 175](#175-does-earlier-neighbor-support-distinguish-a-hidden-finger-from-noise)
the 48 early contacts came from six distinct inputs. In every
one, the four highest local readings were equal. All six had a
24-count rise on a neighbor without a correction.

| Input | Corrected peak and three strongest neighbors | Spread | Largest uncorrected neighbor rise |
|---|---|---:|---:|
| Early inputs, two of each height | All 197, all 226 or all 366 | 0 | 24 |
| [Gentle Lite touch, scan 572](examples/gentle-center-a4lite.log.gz) | 183, 173, 162, 94 | 89 | 77 |
| [Earlier false hold](#151-can-we-check-the-startup-baseline-only-on-the-first-report), depth 144 | 262, 126, 24, 24 | 238 | 120 |
| Earlier false hold, depth 220 | 262, 202, 24, 24 | 238 | 120 |

The gentle touch had the smallest spread among 27 recovered
onsets in 89 recorded starts. Four were on the A4 and 23 on the
Lite. The untouched calibration showed contact on all 27 scans.
These include restarts within a fragmented hold.

No point, ID, release or interrupt changed in those starts or
the 208 recorded controls. The detector still saw 25/27 taps,
split one gentle Lite hold into six contacts and released two
scans late on the marked A4.

### Where does the distinction fail?

- Across the 4,080 timing trials from 175, Spread blocked all
  48 premature reports in each of the two 24-count sets. The
  two sets reuse the same early inputs. This tests confirmed
  retry alone, with second-finger recovery disabled.
- Across 432 variations of the six inputs, confirmed retry
  reported 288 false touches and Spread reported 108. A rise
  of 23 never passed. At 24 or 25 every spread from 64 upward
  passed, including with a panel-wide shift of ±16.
- In the [9,408 rebound trials](#171-does-waiting-for-a-full-rise-recover-the-tap-safely),
  trials with a false press fell from 2,957 to 2,859. Spread
  eliminated 85 on three-quarter returns and 13 when the peak
  returned last. Both separate false holds on a flat background
  still lasted all 12 scans.

As a counterexample, the [test](tests/test_plateau.py) sets
four synthetic cells and one neighbor to reproduce the gentle
touch's five measurements. That input also passes. Those five
numbers alone cannot separate the two cases. The example was
constructed to match them and gives no estimate of how often
this happens on a reader.

## 177. Does the panel report a new touch after a lift?

**No new touch began while the reference was clear.** Across
89 recorded starts, the only 16 reports below the reference
threshold all continued one gentle hold on the marked A4.
[Confirmed retry](#166-can-a-retry-recover-a-gentle-hold-without-an-extra-press)
also stayed quiet when we replayed idle readings against each of
the 65 held starts' corrections. Keep the thresholds and repeat
the fragmented Lite hold on hardware.

### How close did quiet readings come?

We counted a scan as settled when no screen or Home contact
appeared within 32 scans on either side under the untouched
calibration. The [replay](docs/experiments/startup.md#177-measure-quiet-readings-after-a-lift)
separates uninterrupted calibration from starts interrupted
by a raw touch. Only interrupted starts need the independent
neighbor check. The peak threshold is 180.

| Settled scans after correction | Scans | Highest corrected peak | Largest independent rise | Smallest gap to a report |
|---|---:|---:|---:|---:|
| A4 uninterrupted | 2,377 | 30 | — | 150 |
| A4 interrupted | 3,473 | 37 | 24 | 143 |
| Lite uninterrupted | 4,405 | 46 | — | 134 |
| Lite interrupted | 16,315 | 56 | 25 | 124 |

An independent neighbor could reach the required 24 counts
without a high enough peak. Each column gives a separate extreme.
None of the 24 idle starts applied a correction.

### Why did some readings cross 180?

In [A4 round 1](examples/margin-lifts-a4.log.gz), 14 reports
coincided with brief dips below 180 during the hold. The last
reference crossing was scan 908. Reports continued on 909 and
910, then stopped. On 917–919 the corrected peak reached 203,
188 and 190. The strongest uncorrected neighbor rose by only
7, 3 and 4 counts. No new point appeared. A cutoff of eight
scans would have included those three readings in the settled
sample. The threshold crossing cannot establish the instant
the finger physically lifted.

The [Lite gentle hold](#167-does-confirmed-retry-match-live-input-on-the-lite)
had the opposite problem. Of 398 reference contact scans, 377
reached the reader in six separate runs. On nine misses the peak
was too low. The other 12 reached 180 but lacked sufficient
support. The closest miss fell two counts short.

### How representative were the constructed failures?

We replayed 256 consecutive idle readings from each same-device
recording after each real lift correction. The 44 A4 and 1,080
Lite combinations produced no reports or provisional touches.
The highest corrected peaks were 59 and 91 respectively, even
including the transition between recordings.

By comparison, [2,957 of 9,408 deliberately constructed rebounds](#176-can-a-flat-peak-identify-a-false-first-touch)
produced a false press. The synthetic inputs force a return after
a large drop. The recordings reuse short stretches of measured
noise and cannot establish a long-term failure rate. A fresh
Lite test should check whether an uninterrupted gentle hold
repeatedly breaks into several contacts and whether a new point
appears after lift.

## 178. Does a gentle hold split again on the Lite?

**Yes. One hold barely registered.** In the first of the
[four new rounds](examples/retry-holds-a4lite.log.gz), the
untouched calibration saw continuous contact for 358 scans.
The controller reported six of them in five separate runs.
A reader could miss the hold or interpret it as several taps.

| Center return | Reference scans | Five hits (runs) | Retry hits (runs) | Internal misses with Retry | Last report offset |
|---|---:|---:|---:|---:|---:|
| [167 gentle](examples/retry-lifts-a4lite.log.gz) | 398 | 356 (4) | 377 (6) | 18 | −2 |
| 1 gentle | 358 | 6 (5) | 6 (5) | 24 | −207 |
| 2 normal | 394 | 357 (7) | 394 (1) | 0 | 0 |
| 3 normal | 395 | 390 (2) | 390 (2) | 4 | −1 |
| 4 gentle | 349 | 328 (4) | 333 (3) | 4 | −17 |

The offset counts scans from the final reference crossing.
A negative value means reporting stopped early. The crossing
does not establish when the finger left the glass. As in
[Experiment 172](#172-what-does-confirmed-retry-improve-after-a-held-start),
Five uses the same 16-scan calibration as Retry.

### Where did the first hold go?

The corrected peak jumped from 48 to 318 on scan 559, skipping
the 116–179 range that arms a retry with an older reference.
The surrounding electrodes did not rise enough to confirm
the touch against the current reference. All 352 missed scans
had a corrected peak of at least 289. Reducing the 180-count
peak threshold would not address that failed support check.

Only the uncorrected signal got through, just reaching 180–182
on scans 680–681, 684, 690, 704 and 709. That leaves 121 missed
scans at the start, 24 between reports and 207 at the end.
The median position moved from (323, 499) at startup to (280, 482)
on return in sensor units, with 64 units per electrode pitch.
The pressure cues were subjective and placement varied, so this
comparison cannot isolate pressure as the cause.

### Did the other holds break up?

Round 2 stayed continuous. In round 3 the corrected signal
dipped below threshold for four scans during the slow lift,
then returned for one scan. In round 4 the older reference
qualified scan 565 and confirmation followed on 566. The main
run lasted through 895. Gaps of two scans each separated it
from short reports on 898 and 901–902. The reference itself
went quiet on 910–915 and crossed again on 916–919.

Neither [idle trial](examples/retry-holds-idle-a4lite.log.gz)
reported a touch. No round produced a point after the last
reference crossing. All 7,104 recorded scans, including the
reference starts, matched replay for reports, IDs, retry
decisions and interrupts. The [test procedure](docs/experiments/startup.md#178-repeat-gentle-and-normal-holds-on-the-lite)
uses the unchanged Experiment 167 probe.

## 179. Can the saved quiet grid recover an abrupt hold?

**Yes, but it also admits new false presses.** Letting the
[confirmed retry](#166-can-a-retry-recover-a-gentle-hold-without-an-extra-press)
use its existing snapshot after a sudden rise recovered the
[missed Lite hold](examples/retry-holds-a4lite.log.gz) as one
continuous contact. Keep this change in replay.

### When could the hold first register?

At scan 559 the corrected peak jumped from 48 to 318, skipping
the 116–179 range that normally arms the retry. The controller
had a quiet grid from scan 549. Against that grid the second
strongest neighboring rise was only 49 counts, short of the
required 64. It first passed all checks on 571, aged 22 scans.
Scan 572 confirmed the touch and sent the first report.

Eleven quiet grids within the 32-scan age limit would have
supported both 559 and 560. The newest was from 541. The
controller had already overwritten all eleven. The replay
below uses only the grid the controller retained.

| Lite recording | Current reports | With abrupt retry |
|---|---:|---:|
| [First gentle hold](examples/retry-holds-a4lite.log.gz) | 6/358 in five runs | 344/358 in one run, 572–915 |
| [Missed tap](examples/retry-lifts-a4lite.log.gz) | 0/7 | 6/7, 553–558 |
| [Center before bottom arrives](examples/slow-pairs-a4lite.log.gz) | 0/150 | 149/150, 601–749 |
| [Gentle control](examples/gentle-control-a4lite.log.gz) | 405/408 | 407/408 |

When the bottom finger arrived, the candidate still reported
only one point. ID 1 jumped from (336, 474) on scan 749 to
(246, 792) on 750 without a release. A reader could interpret
that as a swipe. The current rule missed center and began ID 1
at the bottom instead.

The other three holds from Experiment 178 and the original
split hold from Experiment 167 were unchanged. Across 95 starts
and 97,375 scans, only these four Lite recordings changed. All
495 added point reports fell within reference contact. Neither
reader gained a report on idle input or lost a reported scan.

### Why did the shorter rebound test miss the problem?

The [eight-scan drop](#177-does-the-panel-report-a-new-touch-after-a-lift)
ended before the controller could save two quiet grids after
correction. Both rules reported a false press in the same 2,957
of 9,408 constructed trials. Extending the drop to 20 scans
gave the retry a usable grid.

| Twenty-scan drop | Trials with a false press |
|---|---:|
| Current rule | 3,007/9,212 |
| Abrupt retry | 3,465/9,212 |
| Only with abrupt retry | 462 |
| Only with the current rule | 4 |

For example, on an injected rebound over marked A4 idle data,
scan 41 passed against the saved grid and 42 confirmed. The
reader would see a press and a release on 43 with no actual
finger. These [constructed trials](docs/experiments/startup.md#179-test-abrupt-returns-against-the-saved-grid)
show how a false press can occur. They cannot estimate its
frequency during reading. No firmware changed.

## 180. Which recovery rule should the reader try?

**Take confirmed retry into a reader trial.** It caught six more
taps than Five and delivered ten more holds as a single press
and lift. Allowing [abrupt retry](#179-can-the-saved-quiet-grid-recover-an-abrupt-hold)
gained one more of each, but also let one finger take over
another's gesture and admitted more false presses.

These are [offline replays](docs/experiments/startup.md#180-compare-reader-gestures-after-held-starts)
of 95 starts on the A4 and Lite. All three rules use the same
16-scan calibration. Five models the recovery in v0.2.1, which
ships with a different 64-scan calibration.

| Single-finger return | Five | Confirmed | Abrupt |
|---|---:|---:|---:|
| Taps with one press and lift, out of 27 | 19 | 25 | 26 |
| Holds with one press and lift, out of 20 | 6 | 16 | 17 |
| Holds missed completely | 7 | 0 | 0 |
| Holds split into several presses | 7 | 4 | 3 |
| Extra presses during those holds | 56 | 12 | 8 |
| Reference hold scans reported, out of 7,649 | 3,723 | 7,164 | 7,504 |

No tap split. Confirmed missed a one-scan A4 tap and the
[seven-scan Lite tap](examples/retry-lifts-a4lite.log.gz).
All four split holds were on the Lite. The worst loss was the
[first gentle return](examples/retry-holds-a4lite.log.gz),
with just six scans in five runs. On one [A4 hold](examples/margin-lifts-a4.log.gz)
both retry rules continued for two scans past the last reference
crossing. No rule started a new press after the final crossing.
All 26 idle starts and all 12 windows cued to stay clear were quiet.

### What happens when the other finger lands?

The reader cancels an active gesture on a reported pair or ID
change and ignores surviving fingers until clear. A lift ends a
gesture normally. Counting lifts separately from cancellations
matters because the reader could act on a lift.

| Two-finger returns on the Lite | Five | Confirmed | Abrupt |
|---|---:|---:|---:|
| Side by side, eight trials, lifts / cancellations | 40 / 4 | 0 / 5 | 0 / 5 |
| Center and bottom, four trials, lifts / cancellations | 22 / 2 | 21 / 2 | 21 / 2 |
| Same ID moving between center and bottom | 0 | 0 | 1 |

Confirmed saw a pair in all eight side-by-side trials. Three
started with both fingers visible, so there was no press to
cancel. In the center and bottom trials, only two of four ever
reported a pair. One [bottom-first lift](examples/retry-lifts-a4lite.log.gz)
accounted for 17 of the 21 normal lifts. In the [other recording](examples/slow-pairs-a4lite.log.gz),
Abrupt moved ID 1 from center to bottom on scan 750. The reader
kept tracking the same gesture.

### What still needs a device test?

In [9,212 constructed rebounds](#179-can-the-saved-quiet-grid-recover-an-abrupt-hold)
Five produced no presses. The initial Home pulse closed recovery
before any correction. Confirmed produced 3,007 false presses and
Abrupt produced 3,465. Each ended with a lift. These inputs
deliberately force a drop and return. Their frequency during
reading is unknown.

Check startup, interrupted holds and actual page turns on both
readers before release. This comparison assumes every report
arrives. A busy reader can miss intermediate scans, and the UI
can discard a gesture. The counts do not predict page turns.
The release program is unchanged.

## 181. Does the packed reader candidate match replay?

**Yes.** The existing [confirmed retry entry point](firmware/confirmed_retry.s)
already reads live input and publishes the reader's 24-byte report.
It needs neither a fixed input table nor the recorder's extra
stores. The [isolated build](tools/reader_candidate.py) reproduced
the same instructions from 22 source files.

| Program | Code bytes | Pages | Packed bytes | B0 signature |
|---|---:|---:|---:|---|
| v0.2.1 combined | 2,712 | 22 | 2,838 | `47534c47` |
| Confirmed retry candidate | 4,732 | 37 | 4,773 | `47534c60` |
| [Fixed timing probe](firmware/retry_replay.s) | 4,824 | 38 | 4,902 | `47534c61` |
| [Live recorder](firmware/retry_live.s) | 4,788 | 38 | 4,902 | `47534c62` |

The candidate's packed SHA-256 is
`d31ca8dff0c7886786df56df9c8ba045b9dc3e58abc03de8359f4329f2b3628a`.
An offline check with Biblionaut's packer gave identical bytes
with the page count set to 37 in memory. A reader trial also needs
the candidate's entry point, checksum, signature and 16-scan
calibration limit. The published target remains unchanged.

### What did the exact image do?

[QEMU](docs/experiments/startup.md#181-run-the-packed-reader-candidate-in-qemu)
ran the unpacked instructions without source substitutions.
All 165 starts selected window zero from window three. Both
banks stored the second-lowest of eight samples per electrode.
The first report arrived on scan 17.

| Inputs | Starts | Post-calibration scans matched |
|---|---:|---:|
| Report and interrupt sequence | 1 | 16 |
| Fixed recovery controls | 69 | 1,947 |
| A4 and Lite recordings | 95 | 97,375 |
| Total | 165 | 99,338 |

The protocol sequence checked Home alone and with both points,
ID 2 surviving a lift, ambiguous assignments with and without
Home, and a single interrupt on release. Signature, heartbeat,
reports and interrupt decisions matched throughout.

This establishes agreement with the [selected model](#180-which-recovery-rule-should-the-reader-try),
including its missed and split contacts. QEMU supplies scan
changes on demand. The next check is to load these same pages
in RAM on both readers and measure startup, scan timing and
interrupt delivery on real hardware.

## 182. Does the reader candidate work on the A4 Lite?

Yes, on two clear starts. The [RAM bridge](docs/experiments/startup.md#182-run-the-reader-candidate-on-the-lite)
contained the exact 37 pages from [Experiment 181](#181-does-the-packed-reader-candidate-match-replay).
Both runs first returned `47534c60` at scan 17, as expected after
16 calibration scans. All reports from 17 through 1,528 matched
the controller slots. The final heartbeat was 1,529 both times.

| Lite run | Upload | Reset to first confirmed heartbeat | Median report interval | GPIO9 pulses |
|---|---:|---:|---:|---:|
| Untouched | 458.08 ms | 1,111.73 ms | 18.53 ms | 0 |
| Gestures | 458.08 ms | 1,111.75 ms | 18.57 ms | 832 |

The 100 kHz lab bridge spent about 315 ms preparing the controller
and 339 ms from the end of upload to the first confirmed heartbeat.
These timings include host waits and reads. They do not measure a
reader app boot or isolate calibration time.

The center finger kept ID 1 through 205 two-finger reports, including
58 changes in which finger had the stronger signal. Home registered
alone for 221 scans. GPIO9 pulsed on all 830 active scans and on the
first clear scans (944 and 1,416), then went quiet. Pulses measured
1,021–1,031 µs. Neither run had a cancellation or a baseline correction.

This checks normal starts and live delivery on one Lite. It leaves
held starts, the marked A4 and reading in the app untested in this run.

## 183. Does the marked A4 match the Lite?

Yes. The [marked A4](docs/experiments/startup.md#183-repeat-the-reader-check-on-the-marked-a4)
ran the same RAM bridge and 37-page candidate as the
[Lite](#182-does-the-reader-candidate-work-on-the-a4-lite).
On both clear starts B0 was `47534c60` and B4 first read 17.
Each run delivered all 1,512 reports through scan 1,528 in order,
with matching slots and a final confirmed heartbeat of 1,529.

| Marked A4 run | Upload | Reset to first confirmed heartbeat | Median report interval | GPIO9 pulses |
|---|---:|---:|---:|---:|
| Untouched | 458.08 ms | 1,107.78 ms | 18.53 ms | 0 |
| Gestures | 458.08 ms | 1,108.17 ms | 18.55 ms | 785 |

The center finger kept ID 1 while ID 2 joined for 200 reports and
lifted. Home appeared by itself for 197 reports. GPIO9 pulsed on
783 active scans and exactly twice more, on the first clear scans
after the screen and Home releases (938 and 1,414). Pulse widths
ranged from 1,006 to 1,019 µs. There were no cancellations or
baseline corrections.

The first confirmed heartbeat arrived about 4 ms earlier than on
the Lite. Median report intervals differed by at most 0.02 ms.
These four short runs establish normal startup and delivery on
both readers. They leave everyday reading, sleep and resume with
this candidate for an app trial.

## 184. Do swipes split on the A4 Lite?

Each of the [24 strokes](docs/experiments/tracking.md#184-measure-swipe-continuity-on-the-lite)
on the 37-page reader candidate kept ID 1 continuously until lift.
The 12 full swipes lasted 12–52 scans each (332 total). The 12 short
flicks lasted 6–17 scans each (113 total). GPIO9 pulsed on those
445 scans and the first clear scan after each stroke. There were
no second fingers, cancellations or baseline corrections. All
1,512 untouched scans were quiet.

The last point of the light downward swipe, scan 347 at (289, 864),
also reported Home. That single overlapping report at the bottom
edge did not start a new contact.

In a separate desktop replay through Biblionaut's input path, a
single-page menu acted on finger down. With the test menu layout,
six leftward strokes selected a row and five downward strokes hit
Back. Waiting for lift and cancelling drags prevented all 11 actions
and preserved the six deliberate rightward Back gestures. This
explains how swipes can activate an already visible menu. The Lite
recordings do not establish why a swipe on the marked A4 sometimes
opened the menu and selected a row in one motion.

## 185. Why do downward swipes split on the marked A4?

**The strongest electrode fell below 180 even as the finger signal
continued across neighboring cells.** With the display still,
[12 downward strokes](docs/experiments/tracking.md#185-record-downward-swipes-across-the-full-grid)
produced 163 screen reports. Five strokes split into multiple contacts
(three of six center, two of three right, none of three left).
All ten gaps, spanning 23 scans, were already present at detection.
The tracked positions and pulse decisions matched replay on every
scan. There were no corrections, cancellations, second IDs or Home
reports. The probe records the grid on the controller, so a missed
host read cannot explain these gaps.

Peaks inside gaps ranged from 104 to 176, with an adjacent electrode
at 87–174. On stroke 1, scan 321, two neighbors reached 176 and 174.
Neither passed the single-electrode threshold. Gap peaks spanned
eight rows (2–9, counting from zero). The two idle windows peaked
at 32 over 2,050 scans. These results show that a panel refresh is
unnecessary for a split. They do not measure its effect on the signal.

The [original 180](REVERSE_ENGINEERING.md#estimating-one-contact)
came from the replay viewer. We compared fixed cutoffs with a lower
cutoff only while the previous scan was active. These are offline
projections of screen presence on the same strokes.

| Start / continue | Split strokes | Gaps | Clear scans inside strokes | Later final reports | Max extra scans | Restarts after original end |
|---|---:|---:|---:|---:|---:|---:|
| 180 / 180 | 5 | 10 | 23 | 0 | 0 | 0 |
| 160 / 160 | 8 | 10 | 20 | 6 | 6 | 3 |
| 180 / 160 | 5 | 7 | 17 | 4 | 2 | 0 |
| 140 / 140 | 4 | 8 | 8 | 7 | 8 | 5 |
| 180 / 140 | 1 | 1 | 7 | 6 | 3 | 0 |
| 180 / 120 | 1 | 1 | 7 | 7 | 9 | 0 |
| 180 / 100 | 0 | 0 | 0 | 8 | 11 | 0 |
| 100 / 100 | 0 | 0 | 0 | 8 | 11 | 0 |

At 180 / 100, eight strokes lasted longer in replay. On stroke 5
the peak kept moving down the panel beyond the last original point.
Without independent lift timing, extra reports may capture real motion
or delay release. Test stationary lifts and quick retaps before
changing the firmware. A lower continuation cutoff alone also cannot
recover a missed initial landing.

## 186. Can motion keep swipes continuous without joining taps?

[Replay](docs/experiments/tracking.md#186-replay-swipe-continuation-against-lifts-and-retaps)
kept the start threshold at 180. All three ways of continuing a
contact down to 100 filled all 23 missing scans in the 12 downward
swipes from Experiment 185. The difference showed up at release.

| Rule | Strokes ending later | Max extra scans | Held starts changed / 69 | Added scans on held starts | Same starts changed with untouched calibration / 69 |
|---|---:|---:|---:|---:|---:|
| Peak | 8 | 11 | 29 | 602 | 22 |
| Near | 7 | 11 | 23 | 119 | 21 |
| Motion | 4 | 6 | 0 | 0 | 0 |

Peak accepted a weak signal anywhere. In Lite `grid-onsets` trial 2
it carried ID 1 from (326, 818) at scan 189 to (352, 487) at 190
instead of releasing. Near required a neighboring signal and a short
step. It removed that jump but still changed 23 held starts.
Motion also required travel from the landing, recent movement and
an ordinary contact. It preserved every report and interrupt in
the 69 held starts and their recalibrated replays. All three rules
left the 26 idle starts unchanged.

In a separate center strip, a cutoff of 100 left at least five
clear scans in all 20 retaps. Four of 12 quick retaps and one of
eight delayed retaps lost one clear scan each. The strip cannot
rule out a signal elsewhere on the panel.

Motion extended swipes 5, 7, 8 and 11 by 6, 1, 6 and 5 scans.
On swipe 8 the endpoint moved from (329, 336) to (341, 544).
We lack independent lift times, so those 18 extra scans could
include real movement or delayed releases. We chose the rule on
these same downward strokes. Check fresh swipes in all directions
and taps immediately after a swipe before changing the controller.

## 187. Can a swipe swallow the next tap?

The four immediate taps on the Lite all stayed separate in
[replay](docs/experiments/tracking.md#187-test-continuation-on-new-swipes-and-immediate-taps).
Constructed taps exposed a limit of Experiment 186's Motion rule.
A strong new touch can take over a swipe while weak samples are
keeping it active, even if the new touch is across the screen.

### Lite recordings

Two idle starts produced no interrupts in 2,050 scans. The highest
screen reading was 41. We kept a pilot recording separate because
gestures crossed cue boundaries. It contained four swipes, four
flicks and three swipe-and-tap pairs. The fourth pair was missing.
With longer pauses we captured all 12 gestures and then repeated
the rightward flick four times. Motion ran offline only.

| Paced cues | Original reports | With Motion |
|---|---|---|
| Four swipes to center | All continuous | Unchanged |
| Four short flicks | One possible bounce | Same split, one fewer clear scan. Upward flick ended one scan later |
| Four swipes followed by taps | 10, 7, 7, 7 clear scans | All gaps unchanged |
| Four rightward repeats | All continuous | Third ended one scan later |

The operator felt a possible bounce during the first paced rightward
flick. In block 3, scans 709 and 710 peaked at 116 and 94, with
neighbors at 101 and 78. Motion accepted the first scan. The second
fell below 100. The signal continued moving right and never fell as
low as during the deliberate lifts, whose minima were 15, 29, 10 and
17. The grid cannot distinguish a brief physical lift from a weak
contact here. Keep this case ambiguous when choosing a threshold.

### Controlled tap timing

We inserted a synthetic tap after each marked A4 stroke from
Experiment 185 at seven delays and two locations. Motion joined
36 of 168 cases. For strokes 5, 7, 8 and 11 it hid up to 6, 1, 6
and 5 clear scans respectively. All seven-scan gaps survived.
The 18 merged corner taps jumped more than one electrode pitch.
The 18 nearby merges had no such jump. These counts describe the
constructed cases only.

Motion checks distance when adding a weak point. The next ordinary
strong report bypasses that check. A distance check on return could
catch the corner jumps but would still miss the nearby merges.
Test release timing and the transition back to strong reports before
putting continuation in the controller.

## 188. Can a strong return distinguish a tap from a swipe?

Distance caught every distant handoff in the
[controlled replay](docs/experiments/tracking.md#188-check-the-return-from-weak-to-strong-contact).
Nearby taps were harder. A limit on the signal rise worked for
the original fixed tap strength but missed weaker returns. All
results are offline. The controller still uses its original onset
and release behavior.

### How long to continue

Experiment 186 filled 23 clear scans in ten gaps across five marked
A4 swipes. The longest gap lasted eight scans. A cap counts consecutive
weak reports. Expiry releases the finger until a strong signal returns.

| Cap in scans | Split swipes / 12 | Clear scans left / 23 | Extra scans at stroke ends | Merged near / 84 | Merged corner / 84 |
|---:|---:|---:|---:|---:|---:|
| 1 | 3 | 13 | 4 | 4 | 4 |
| 2 | 2 | 9 | 7 | 7 | 7 |
| 4 | 2 | 5 | 13 | 13 | 13 |
| 6 | 1 | 2 | 18 | 18 | 18 |
| 8 or uncapped | 0 | 0 | 18 | 18 | 18 |

### When strong contact returns

Buffer one report. If the next ordinary point moves more than
one electrode pitch, publish a lift in the pending weak slot.
Also try rejecting a rise above the stated limit, measured from
the last weak peak. Every rule below separated all 84 corner
taps. Each delays **all reports by one scan**, including first
touch and release. Counts below align reports to their input scans.

| Return check | Split swipes / 12 | Clear scans left / 23 | Merged near at 300 / 84 | Would merge at 238 / 18 |
|---|---:|---:|---:|---:|
| Distance only | 0 | 0 | 18 | 18 |
| Also limit rise to 64 | 3 | 4 | 0 | 2 |
| 90 | 0 | 0 | 0 | 12 |
| 128 | 0 | 0 | 2 | 17 |
| 180 | 0 | 0 | 16 | 18 |

The last column varies only the first peak in the return check
for the 18 nearby taps that Motion joined. The four paced Lite
taps began at 510, 677, 708 and 238. At 90, the three higher values
would all separate. The weakest would often look like continued
motion. These are constructed timings. **All four actual Lite taps
remained separate** under every rule. After alignment, all Lite
reports and pulses matched Motion, including the unresolved
[possible bounce](#187-can-a-swipe-swallow-the-next-tap).

No single maximum rise can satisfy both examples below with the
one-pitch distance check.

- On marked A4 stroke 10, scans 507–508 rose from 166 to 252.
  Preserving that stroke requires accepting an increase of 86.
- On stroke 11, the first extra point at scan 764 peaked at 179.
  A nearby tap starting at 238 would rise by just 59. Rejecting it
  requires a limit below 59. Both steps fit within one pitch.

A rejected return provides one clear report. If the reader misses
that report, it can follow the same ID into the new tap. Test
missed releases and weaker nearby contacts before choosing a
controller rule.

## 189. Can a release get lost between a swipe and a tap?

**All four recorded retaps stayed separate.** The
[Lite run](examples/swipe-delivery-a4lite.log.gz) gave the reader
9, 13, 14 and 12 clear scans. The first tap peaks were 490, 221,
491 and 459. All four glides stayed continuous. Their last active
peaks varied from 181 to 574. The first cue was unclear and the
finish was hard to repeat, so these are stroke samples without
pressure labels. Both continuation rules extended only glide 5,
by one scan. The [idle repeat](examples/swipe-delivery-idle-a4lite.log.gz)
had no pulses in 2,050 scans and peaked at 43.

**Losing the only clear report joined the contacts.** We moved the
four Lite taps earlier in [offline replay](docs/experiments/tracking.md#189-test-release-delivery-between-a-swipe-and-a-tap)
and repeated the marked A4 test with synthetic taps. The table counts
joined pairs. The first column of results assumes the reader sees
the first clear after each contact. The second hides that scan.

| Inputs | Rule | First clear read | First clear lost |
|---|---|---:|---:|
| Lite, 112 pairs | Motion | 4 | 20 |
| Lite, 112 pairs | Buffered rise limit 90 | 0 | 20 |
| A4, 168 pairs | Motion | 36 | 60 |
| A4, 168 pairs | Buffered rise limit 90 | 0 | 60 |

On glide 5 the extra point peaked at 110. Even the weakest new tap
rose by 111, enough to trigger a release. With a one-scan gap the
buffer used the last weak slot for that release. With two scans it
kept the weak point, again leaving just one clear. The
[earlier ambiguity](#188-can-a-strong-return-distinguish-a-tap-from-a-swipe)
still applies to stronger tails. Alternating IDs after a published
lift converted all 80 buffered joins into cancellations. The reader
still lost the tap.

A missed interrupt can leave time to read the release. In the
[earlier A4 and Lite checks](#52-can-interrupts-deliver-multi-touch-reports)
and [A4 tap run](examples/delivery-taps-missing-a4.log.gz), the bridge
read the first clear on all 384 suppressed interrupts. Those tests
allowed two clear scans. The constructed counts above cannot estimate
how often the reader falls behind. Measure delivery with a single
clear between contacts before changing firmware.

## 190. Can a timeout catch a single clear scan?

**Yes, on the Lite running the RAM probe.** Both runs delivered
all 64 same-position pairs separately. Suppressing every release
interrupt left as little as **2.081 ms** between completing the
intervening clear read and the next tap interrupt.

| Lite recording | IRQ reads | Timeout reads | Separate pairs | Clear read end to tap IRQ, min / median / max (ms) |
|---|---:|---:|---:|---:|
| [Normal](examples/delivery-single-clear-a4lite.log.gz) | 384 | 0 | 64/64 | 16.501 / 16.511 / 16.519 |
| [Release IRQ suppressed](examples/delivery-single-clear-missing-a4lite.log.gz) | 256 | 128 | 64/64 | 2.081 / 2.560 / 3.029 |

Every three-scan press and one-scan tap had its own lift. All
128 timeouts read the first clear, 31.618–32.579 ms after the
previous active read finished. Neither run needed a second I²C
burst. The controller publishes before raising the interrupt,
so the interval to the edge slightly overstates the time available.

The [fixed inputs](docs/experiments/multi-touch.md#190-measure-delivery-across-one-clear-scan)
isolate delivery after the controller has decided to report a lift.
The bridge had no page rendering, menu activity or sleep transitions.
Measure how much delay causes a join before relying on a single
clear in a busy reader. The [weak-return ambiguity](#188-can-a-strong-return-distinguish-a-tap-from-a-swipe)
remains a separate question.

## 191. How much delay hides a one-scan release?

**On the Lite, adding 2.5 ms to the timeout path sometimes joined
the two presses. At 3.5 ms they always joined in this sample.**
The [delay sweep](docs/experiments/multi-touch.md#191-delay-the-release-read)
used the same fixed contacts as [Experiment 190](#190-can-a-timeout-catch-a-single-clear-scan)
with all release interrupts suppressed.

| Added delay (ms) | Joined [ascending](examples/delivery-delay-up-a4lite.log.gz) / 8 | Joined [descending](examples/delivery-delay-down-a4lite.log.gz) / 8 | Joined after retry / 16 |
|---|---:|---:|---:|
| 0 | 0 | 0 | 0 |
| 1 | 0 | 0 | 0 |
| 2 | 0 | 0 | 0 |
| 2.5 | 0 | 2 | 2 |
| 3 | 8 | 6 | 14 |
| 3.5 | 8 | 8 | 16 |
| 4 | 8 | 8 | 16 |
| 5 | 8 | 8 | 2 |

In 50 joins the first burst crossed a report update. The header
and trailer disagreed. Retrying returned a valid tap, but by then
the clear was gone. In 14 joins the first burst already read the
tap. In all 64 joins the queued tap interrupt read that same scan
again. With the same ID and no intervening lift, the reader sees
one continuous press. No pair cancelled or stayed down. In all
64 joins the final lift was read one scan late.

The shortest lead from read start to tap interrupt that preserved
the clear was 2.394 ms. The longest that lost it was 2.260 ms.
These bound the observations on this unit at 100 kHz. The controller
publishes before the interrupt. The bridge imposed delays and ran
without the reader UI, so these counts cannot predict a failure rate
while reading. Try an earlier timeout and check for stale reads on
both readers before changing the application.

## 192. Does a 24 ms timeout preserve the release?

**Yes on this Lite.** Shortening the bridge's wait by 6 ms kept
all 128 delayed pairs separate. The same two [30 ms sweeps](#191-how-much-delay-hides-a-one-scan-release)
joined 64 pairs. With normal interrupts, the shorter timeout
never fired.

| Lite run | Separate at 30 ms | Separate at 24 ms | Minimum time from clear read completion to tap IRQ at 24 ms |
|---|---:|---:|---:|
| [Normal interrupts](examples/delivery-single-clear-24-a4lite.log.gz) | 64/64 | 64/64 | 16.480 ms |
| [Ascending delay](examples/delivery-delay-up-24-a4lite.log.gz) | 32/64 | 64/64 | 3.250 ms |
| [Descending delay](examples/delivery-delay-down-24-a4lite.log.gz) | 32/64 | 64/64 | 3.027 ms |

With release interrupts suppressed, both sweeps read all 256
lifts on the first clear scan, even with 5 ms added before the
intervening read. Each of the three runs matched all 384 reports
in the [normal control](#190-can-a-timeout-catch-a-single-clear-scan)
without stale scans or I²C retries.

The [test](docs/experiments/multi-touch.md#192-compare-a-24-ms-release-timeout)
used fixed inputs and an otherwise idle bridge. It only covers
delivery once the controller publishes a clear. Repeat on the
marked A4 and check reader workloads before changing the application.

## 193. Does the shorter wait also work on the marked A4?

**Yes. With release interrupts suppressed, the 24 ms wait kept
128 of 128 pairs separate on the marked A4. The 30 ms wait kept
48 separate.** Both waits preserved all 64 pairs with normal
interrupts, without any timeout or I²C retry.

| Marked A4 run | Separate at 30 ms | Separate at 24 ms | Shortest time from clear read completion to tap IRQ at 24 ms |
|---|---:|---:|---:|
| Normal interrupts | [64/64](examples/delivery-single-clear-a4.log.gz) | [64/64](examples/delivery-single-clear-24-a4.log.gz) | 16.236 ms |
| Ascending delay | [25/64](examples/delivery-delay-up-a4.log.gz) | [64/64](examples/delivery-delay-up-24-a4.log.gz) | 2.669 ms |
| Descending delay | [23/64](examples/delivery-delay-down-a4.log.gz) | [64/64](examples/delivery-delay-down-24-a4.log.gz) | 2.648 ms |

At 30 ms, an extra 2 ms joined 5 of 16 pairs on the marked A4
and none on the [Lite](#191-how-much-delay-hides-a-one-scan-release).
At 2.5 ms the counts were 11 and 2. All 80 marked A4 joins read
the tap twice and caught the final lift one scan late.

At 24 ms, all 256 timeout reads on each device caught the first
clear scan. Neither had stale reports or retries. The smallest
interval before the tap interrupt was 2.648 ms here and 3.027 ms
on the [Lite](#192-does-a-24-ms-timeout-preserve-the-release).
The [bridge tests](docs/experiments/multi-touch.md#193-compare-both-release-timeouts-on-the-marked-a4)
used fixed contacts and imposed delays. Check 24 ms during real
page turns, menu transitions and wake before adopting it. The
timeout can only recover a release the controller publishes.

## 194. Can the Lite still read both releases during page turns?

**Yes, with a 24 ms one-shot timer.** The [Lite recording](examples/reader-load-24-a4lite.log.gz)
kept all 276 complete pairs separate. The touch task caught all
552 lifts on the first clear scan despite both release interrupts
being suppressed. It saw every expected active scan, including three
more at the end of the capture. All 1,659 reads succeeded in one burst.

The lab bridge runs at 1,000 ticks per second. The A4 reader build
runs at 100. Changing `pdMS_TO_TICKS(30)` to `pdMS_TO_TICKS(24)`
would give two ticks, a nominal wait of 10–20 ms depending on tick
phase. That can expire before the next scan. The diagnostic used
`esp_timer_start_once` while a contact was active and retained the
interrupt path. The measured gap from the previous read's completion
to the timeout read was 24.049–24.202 ms. The shortest interval from
finishing the intervening clear to the tap interrupt was 7.171 ms.

| Viewer action, three repetitions each | Reads wholly inside the transition | Of those, first-clear lifts |
|---|---:|---:|
| Next page | 223 | 74 |
| Previous page | 206 | 70 |
| Open menu | 85 | 27 |
| Close menu | 145 | 48 |

The [reader diagnostic](docs/experiments/multi-touch.md#194-check-release-timing-in-the-reader)
ran on USB power. Button events drove the viewer while fixed contacts
exercised the touch driver separately. No extra read delay was imposed.
These results cover real display and book work with a known scan sequence.
They leave battery wake, the marked A4 under load and actual finger
gestures to check. A timer cannot recover a clear the controller never
published. Neither the reader default nor the release image changed.

## 195. Does the marked A4 catch both releases under reader load?

**Yes. The same 24 ms one-shot timer kept all 277 complete pairs
separate on the [marked A4](examples/reader-load-24-a4.log.gz).**
The reader saw all 554 lifts on the first clear scan, including 127
during page turns or menu transitions. All 1,665 reads succeeded in
one burst. The last three reads started another press before recording
ended. The measured wait was 24.049–24.139 ms.

| Time from finishing the intervening clear to the next tap interrupt | Marked A4 minimum | [Lite minimum](#194-can-the-lite-still-read-both-releases-during-page-turns) |
|---|---:|---:|
| Entire recording | 7.182 ms (277 intervals) | 7.171 ms (276) |
| Turning a page in either direction | 7.291 ms (31) | 7.415 ms (71) |
| Opening or closing the menu | 7.261 ms (32) | 7.411 ms (37) |

The [comparison](docs/experiments/multi-touch.md#195-repeat-the-reader-test-on-the-marked-a4)
counts a transition only when the intervening read starts and the
following tap interrupt arrives within the same action. The lift
total also includes final lifts. Both readers completed the same 12
actions. Their pages and transition durations differed, so the counts
measure coverage and cannot establish which device is faster.

Both tests used USB power, fixed contacts and suppressed release
interrupts. The next check is whether normal touch interrupts and
wake from light sleep work with the timer on battery power.

## 196. Does touch wake the marked A4 on battery?

**All eight cue groups began with a GPIO wake and a rising edge.**
In the [complete recording](examples/reader-wake-a4.log.gz) the marked
A4 spent 40.792 of 45.030 seconds in 1,363 light sleeps. Six center
taps each produced one down and one lift. The second hold stayed
continuous for 1.303 seconds. The first hold cue contained six
separate contacts. The operator was unsure whether the finger stayed
down. The trace lacks raw electrode data, so that cue cannot establish
why the contacts split.

The [reader diagnostic](docs/experiments/interrupts.md#196-check-reader-wake-on-battery)
used the live 37-page candidate and normal release interrupts. It
kept touches out of the book UI. All 168 reads took one burst, with
no gaps in active scans. The touch task stopped the 24 ms timer 152
times and it never expired. All 13 lifts came from rising edges.
Eleven downs carried a GPIO wake indication. The wake callback preceded
their read starts by 153–170 µs. This interval excludes time before
the callback and does not measure total touch latency. Both signals
were present at each group's first down, so this run cannot show that
the reader handles a wake without an edge.

**Three reads repeated release scans.** The fallback wake path
read scan 5282 once more and scan 5782 twice more. These reads
produced no input events. The extra contacts in the first hold
used new scan numbers. Biblionaut's
[driver](https://github.com/chromanaut/biblionaut/blob/ffd752faca84c08f430a1d916eb97b449539298d/hw/eegoreada4/gslx680.cpp#L176-L197)
counts a duplicate scan as a miss and stops after three consecutive
misses. The longest streak here was two. Check duplicate wake
notifications separately from a stalled controller before changing
the reader.

The [first run](examples/reader-wake-partial-a4.log.gz) filled the
200-record buffer during the last hold and lost 22 readings. Its
retained prefix contains five repeated scans. The repeat used 512
slots in ordinary RAM and lost none. The original reader app and
reading position were verified after both runs.

## 197. Can neighboring electrodes distinguish a weak tap?

**All eight [marked A4 swipes and taps](examples/swipe-weak-a4.log.gz)
were separate.** The controller reported 7–11 clear scans before
each tap. None returned during a weak tail. The
[idle check](examples/swipe-weak-idle-a4.log.gz) had no pulses
in 2,050 scans and a maximum screen peak of 33. A stale scan
ended the first gesture recording before its first cue. Only the
complete repeat is scored.

In [offline replay](docs/experiments/tracking.md#197-replay-weak-taps-after-downward-swipes),
the weakest tap began with a peak of 230. Its neighbors helped
bring its local weight to 516. Even the heaviest of the 18 old
swipe tails weighed only 287. A limit of 128 on the increase
in weight (twice the centroid noise floor) left room for the
largest increase of 94 across the ten gaps inside earlier swipes.

| Constructed return after a weak scan | Within one pitch | Joined with peak rule | Joined with added weight check |
|---|---:|---:|---:|
| Tap at recorded position | 35/144 | 0/144 | 0/144 |
| Tap shifted to endpoint | 144/144 | 12/144 | 0/144 |
| Single swipe landing scan shifted to endpoint | 144/144 | 70/144 | 29/144 |

All 12 aligned failures used **the same tap** after different
weak scans. The last row deliberately cuts off a swipe after
its first scan. It shows that a small, localized signal can
still look like continued movement. These counts measure reuse
of eight inputs across 18 endings, not error rates in use.

Both buffered rules matched Motion after time alignment on
12 earlier A4 strokes and 27 Lite windows. They preserved the
23 filled scans and the 18 extra tail scans. The
[possible Lite bounce](#187-can-a-swipe-swallow-the-next-tap)
remains ambiguous. The new physical gestures kept their original
reports and pulses. Test more low-weight taps and verify the
cost of buffering before changing controller firmware.

## 198. Can tighter limits preserve both taps and swipes?

**No combination of upper limits on movement, peak rise and local
weight rise separates all these taps while keeping the ten swipe
continuations.** The clearest example uses a normal tap at its
recorded position. In [replay](docs/experiments/tracking.md#198-compare-tap-onsets-with-swipe-returns),
place it after the first extra weak scan of marked A4 stroke 8.

| Return | Movement | Peak rise | Local weight rise |
|---|---:|---:|---:|
| Fifth normal tap after stroke 8 | 7 | 72 | 94 |
| Actual swipe 10 at scan 508 | 18 | 86 | 94 |

Any of those limits that admits the swipe also admits the tap.
The timing of the tap is constructed. The two contacts were
recorded separately.

### What the marked A4 reported

The [idle recording](examples/tap-idle-a4.log.gz) had no pulses
in 2,050 scans and a maximum screen peak of 31. The
[center taps](examples/tap-onsets-a4.log.gz) produced 12 normal
and nine gentle contacts. Three more center signals lasted two,
four and five scans and peaked at 117, 150 and 165 respectively.
All stayed below 180. The tester recalled one unusually light
touch. We cannot identify which one or classify all three as
missed taps. These signals never entered the swipe comparison.

### Earlier timing in replay

Each cell counts constructed joins, first with the peak rule and
then with the extra weight check. Both read the first clear.
Each tap appears after 18 different weak scans in each column.

| Source | Cases per position | Recorded position | Shifted to endpoint |
|---|---:|---:|---:|
| A4 normal | 216 | 24 → 4 | 67 → 10 |
| A4 gentle | 162 | 34 → 27 | 97 → 64 |
| Lite after swipes | 144 | 13 → 4 | 26 → 5 |
| A4 held-start reference | 108 | 39 → 23 | 76 → 35 |
| Lite held-start reference | 108 | 8 → 8 | 17 → 14 |

The eight actual Lite retaps stayed separate. The last two rows
use untouched reference grids from held-start trials. They describe
signal shapes independently of what the controller reported during
recovery. The repeated combinations do not estimate a failure rate.

### Would waiting one more scan help?

Among the 74 fresh aligned joins left by the weight check, the
next ordinary point exceeded the same 128 rise limit in nine of
ten normal and 26 of 64 gentle cases. That leaves **39 joins**
even with the extra information. Eight of the ten swipe returns
had an immediate second ordinary point. Their largest rise from
the last weak scan was 85. The other two lacked a second ordinary
point, as did the one-scan tap in the A4 held-start recording.

Keep the firmware unchanged. Before adding another scan of delay,
check whether the path into the weak point helps distinguish
continued motion from a new touch.

## 199. Can direction separate a tap from a continuing swipe?

**Direction helped when a tap landed behind the moving finger.**
It still joined taps that landed along the path of the swipe.
All three [direction checks](docs/experiments/tracking.md#199-test-movement-direction-on-weak-returns)
kept the ten actual marked A4 returns and matched Motion on all
39 control windows. The possible Lite bounce remains ambiguous.
The ten returns all came from downward strokes on one reader.

### Constructed joins

Each entry gives joins at the recorded position / joins after
shifting the tap to the endpoint. Each position uses all 18
swipe endings per tap. The same tap appears in many cases.

| Source | Cases per position | Weight | Forward | Cone | Guarded |
|---|---:|---:|---:|---:|---:|
| A4 normal | 216 | 4 / 10 | 1 / 5 | 1 / 3 | 1 / 8 |
| A4 gentle | 162 | 27 / 64 | 7 / 40 | 3 / 21 | 5 / 39 |
| Lite after swipes | 144 | 4 / 5 | 2 / 1 | 2 / 1 | 3 / 2 |
| A4 held-start reference | 108 | 23 / 35 | 9 / 17 | 3 / 8 | 8 / 16 |
| Lite held-start reference | 108 | 8 / 14 | 2 / 6 | 1 / 1 | 3 / 8 |

For the aligned normal and gentle A4 taps, Cone reduced the 74
joins to 24. Guarded left 47. Neither needs an additional scan
beyond the existing one-scan buffer in this offline model.

### Small movements can change the verdict

Moving the pending coordinate by just one unit (1/64 of a pitch)
made Cone reject six of eight variants at stroke 3 scan 768 and
three at stroke 10 scan 522. Forward rejected two at 768. Guarded
rejected none of the 80 variants. These are sensitivity checks.
They do not measure physical jitter or the rate of split swipes.

### A normal tap that still passes

The [fifth normal tap](#198-can-tighter-limits-preserve-both-taps-and-swipes)
after the first weak point of stroke 8 survived all three checks
at its recorded position. The incoming step was (0, 61). The
constructed return moved (3, 7), a turn of about 23°. The real
return at stroke 10 scan 508 went from (1, 37) to (13, 18),
about 34°. Any fixed upper angle limit that keeps this swipe
also keeps the tap. Guarded skips the tap's short second step.

Keep the controller unchanged. The tap slowed sharply while
remaining close to the projected direction. Check whether a
change in speed can distinguish it from natural deceleration
before adding delay or tightening the angle further.
