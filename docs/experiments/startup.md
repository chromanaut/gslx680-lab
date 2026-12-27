# OEM scans and register setup

[Experiment index](README.md#oem-scans-and-register-setup) · [Offline replay](../replay.md) · [Reader setup](../reader.md)

Experiments 2–5 and 7 need a local V1.1.7 backup. Experiment 6 uses the counter build.
Run commands from the repository root.

> Before a hardware run, [test the connection](../reader.md#1-test-the-connection-with-the-sparc-counter). Keep USB connected and skip the ESP-IDF flash commands.

## 2. Record and replay a touch session

Keep your backup outside the repository and replace the path below with its location.
The build extracts the verified touch program and includes it in the temporary bridge image.

```sh
./build.sh "/path/to/local-v1.1.7-backup.bin"
python run.py a4lite captures/session.log --seconds 90
```

1. Wait for `Touch now` in the terminal.
   The first five seconds establish a baseline, so keep your fingers off the screen.
2. Hold the center and then each corner for a few seconds, lifting between touches.
3. Swipe slowly across the screen and then down it.
   Try the bezel separately, especially the bottom center.

When the runner prints `Recorded`, generate the heatmap.

```sh
python3 view.py captures/session.log captures/session.html
```

Open `captures/session.html` in your browser and select a peak to see where you touched the screen.
Choose fresh filenames each time because the runner and viewer won’t overwrite existing files.

> Keep the generated bridge image and packed OEM table in the ignored `build/` directory.
> The MIT license covers the project code.
> It does not grant rights to distribute the OEM program.

See the [channel map and example recordings](../../FINDINGS.md#2-oem-acquisition) for comparison.

## 3. Observe the scan engine after a software restart

Reuse the build from [experiment 2](#2-record-and-replay-a-touch-session).
No touches are needed for this test.

```sh
python run.py a4lite captures/handoff.txt --handoff
```

Look for 24 records with the signature `47534c32` and an increasing heartbeat.
The scan index can stay still while the monitor runs.
Compare your results with [the two recorded runs](../../FINDINGS.md#3-can-the-scan-engine-keep-running-after-software-restart).

<details>
<summary>How to read the monitor log</summary>

After checking the counter and OEM startup, the bridge keeps GPIO3 high, replaces pages zero and one with the [monitor](../../firmware/monitor.s) and performs the software restart.
The monitor reads the four address slots once, then repeatedly samples the index and the first word of each buffer.

Each line starts with elapsed seconds and the letter `M`.
The remaining values are hexadecimal, in this order.

| Fields after `M` | Meaning |
|---|---|
| 1–3 | Signature, heartbeat and index change count |
| 4–7 | Four address slots read once at startup |
| 8 | Current scan index |
| 9–10 | First word at each original buffer address |

The bridge reads the samples and counters in separate I²C transactions.

</details>

## 4. Watch the scan buffers during OEM processing

Use the build from [experiment 2](#2-record-and-replay-a-touch-session) or rebuild with your local backup.
No touches are needed.
Run each command with a fresh log filename.

```sh
python run.py a4lite captures/first.txt --live first
python run.py a4lite captures/last.txt --live last
```

The first run samples at the start of the processing loop.
The second samples only when the loop reaches the end.
Each run adds a [small routine](../../firmware/live.s) to the copy in RAM and saves 16 lines starting with `L`.
The runner checks that the OEM counter keeps advancing after it reads the samples.

Read the first two hexadecimal values after `L` as the frame number and scan index.
The next four are buffer addresses, followed by the first word at `5F80` and the first word at `60C0`.
Compare the frame numbers before interpreting the index.
[On our Lite](../../FINDINGS.md#4-which-buffer-changes-during-live-acquisition), the second run sampled every fourth frame and always saw the same index.

## 5. Compare scan registers before and after restart

Use the build from [experiment 2](#2-record-and-replay-a-touch-session) with your local backup.
No touches are needed.

```sh
python run.py a4lite captures/registers.txt --registers
```

Look for the seven-register comparison at the end of the terminal output.
Each line shows the distinct values seen before OEM startup, during scanning and after software restart.
On our Lite the scan index cycled only in the middle column.

The log saves 16 samples per phase in that order.
After the phase letter comes a heartbeat for `I` and `P` or a frame number for `G`.
The next seven values follow [the register table](../../FINDINGS.md#5-which-scan-settings-change-after-restart) from top to bottom.

## 6. Set and restore scan registers

Use the build from [experiment 1](../reader.md#1-test-the-connection-with-the-sparc-counter) or rebuild without a backup.
No touches are needed.

```sh
./build.sh
python run.py a4lite captures/setup.txt --setup
```

Look for `Verified 14 readbacks` in the terminal.
The [probe](../../firmware/setup.s) saves the two dimension registers and four buffer addresses, applies the settings from experiments 4 and 5, then restores the original values.
It does not request a scan.

The first and last `U` lines should match apart from the heartbeat.
In between, look for alternating addresses `5F80` and `60C0`.
Compare your log with [the A4 Lite results](../../FINDINGS.md#6-can-we-set-the-scan-registers-without-the-oem-program).

## 7. Separate the last two startup writes

Rebuild with your local backup if you just ran [experiment 6](#6-set-and-restore-scan-registers).
No touches are needed.
Run each order once with a fresh log filename.

```sh
./build.sh "/path/to/local-v1.1.7-backup.bin"
python run.py a4lite captures/mask-first.txt --startup mask-first
python run.py a4lite captures/control-first.txt --startup control-first
```

The first run keeps the OEM write order and adds a pause between the interrupt mask and scan control writes.
The second reverses the order in RAM.
Both runs finish the OEM startup sequence and check that the frame counter advances.

Compare the **Between writes** summaries.
[On our Lite](../../FINDINGS.md#7-which-write-advances-the-scan-index), the scan index advanced only in the control-first pause.
The frame counter stayed still in both pauses.

## 54. Compare counter and report cadence

No device or backup is needed. From the repository root run
`python3 -m lab.cadence`.

Compare the first and last pre-read B4 values with host elapsed time in
the three OEM recordings. The two dispatch traces give the counter steps
at opposite ends of processing. The GPIO9 figures use the median gap
between rising edges less than 50 ms apart to exclude gaps between gestures.
For the combined program, each of 30 resets contributes one scan-period
estimate from the first to last report of the short trial.
[Results](../../FINDINGS.md#54-how-often-does-the-oem-program-report)

The next hardware check should timestamp reset, last upload write, B0,
counter progress through startup and the first valid report separately.
Compare bank index changes, waits in the same poll loop and elapsed
microseconds. Read back the [candidate registers](../../REVERSE_ENGINEERING.md#candidates-for-the-scan-interval)
first. Avoid changing analog settings based only on their values.
Recheck scan overruns with the [dense inputs](multi-touch.md#50-time-the-combined-touch-program)
before trying any faster cadence in a reader.

## 55. Replay short baselines

Run `python3 -m lab.baseline` and `python3 -m unittest tests.test_startup_analysis`.
These use the consecutive middle rows saved by the held-start probes,
including Home where present. No OEM image or reader is needed.
The model subtracts a rounded mean for each alternating bank from
the signed differences. The original mean cancels out. The first 2N
scans become the new reference. A five-scan lift detector with one
follow-up scan starts immediately afterward. Refinement, when enabled,
uses the current scan only after scoring it and stops after 64 scans
or on the first excursion outside the quiet range.

Use the same four [retap recordings](recovery.md) and the A4 and Lite
[Home recordings](../../FINDINGS.md#37-does-the-lite-recover-both-regions)
for every setting. A clean retap is one contiguous response within the
return touch and none outside it. The held-start comparison checks the
screen and Home independently from lift onward and expects silence
before lift. [Results and limitations](../../FINDINGS.md#55-how-short-a-baseline-should-we-try)

To check assembly only, run this with LLVM on PATH.

```sh
out=$(mktemp -d)
for shift in 2 3 4 5; do
  llvm-mc -triple=sparc -filetype=obj --defsym=BASELINE_SHIFT=$shift \
    -I firmware firmware/combined.s -o "$out/$shift.o"
  llvm-objcopy -O binary -j .text "$out/$shift.o" "$out/$shift.text"
done
wc -c "$out"/*.text
```

Each live variant should be 2,712 bytes before packing (2,696 at v0.2.0). Shift 5 is the
release setting. Shift 3 means eight samples per bank. The 13-sample
and progressive models exist only in Python.

### Before changing the default

- Use a distinct experimental signature. Update the bridge, replay and
  host readiness checks together. The first report moves from scan 65 to
  17 for eight samples per bank. The recovery deadline moves with it.
- Start at 100 kHz. Compare against the current release on both models.
  Require 30/30 clean starts, a valid first report, uninterrupted scans,
  no incorrect lift corrections and no idle screen or Home events.
- Test held center and Home starts, quick and delayed retaps, light and
  edge contacts, contact overlap and release. Compare missed touches
  and false taps with the control. Repeat the overnight check.
- Time a faster upload separately from steady-state reads. Measure
  reset to first usable report and the first actual tap after wake.
  Treat 300 ms for calibration and 750 ms to ready as targets.

## 56. Test retaps after short calibration

Replay the marked A4 recordings without a device.

```sh
python3 -m lab.held examples/short-idle-a4.log.gz
python3 -m lab.held examples/short-retaps-a4.log.gz
python3 -m lab.held examples/short-retaps-a4-repeat.log.gz
```

For a fresh run use the [counter build](../reader.md#1-test-the-connection-with-the-sparc-counter)
without an OEM backup. Set the reader flat. Keep hands off the screen and bezel through the
entire first command and until the first **Hold** prompt in the second.

```sh
python run.py a4 captures/short-idle.log --held-start short-idle
python run.py a4 captures/short-retaps.log --held-start short-retaps
```

1. Check that the idle search closes at scan 1,041 and all 30 resets pass.
2. On **Hold**, put one finger at the exact center of the visible display. The probe
   waits for 16 consecutive contact scans before resetting the controller under the finger.
3. For trials 1–6, **Again** means lift, immediately tap that same spot once and lift again.
4. For trials 7–10, hold until **Lift**. Lift fully, wait for **Tap**, then tap once.
   Keep the panel clear between trials.

The two center rows must show the hold in both startup banks, a distinct lift and one
return touch. A clean trial has a single uninterrupted screen response within that touch,
no early or trailing points and no Home reports. Replay also shows points outside the
reference interval, including any seen when the two rows miss the tap altogether.
[Results and limitations](../../FINDINGS.md#56-do-retaps-survive-short-calibration)

## 57. Compare first and edge taps

Replay the [marked A4 comparison](../../FINDINGS.md#57-does-short-calibration-preserve-first-and-edge-taps)
with no device attached.

```sh
python3 -m lab.first_taps examples/first-taps-idle-a4.log.gz
python3 -m lab.first_taps examples/first-taps-touch-a4.log.gz
```

Use the [counter build](../reader.md#1-test-the-connection-with-the-sparc-counter)
without a backup for a new recording. Place the reader flat. Leave the panel and
bezel untouched for the first command. Check for 1,025 clear scans per setting.

```sh
python run.py a4 captures/first-taps-idle.log --first-taps idle
python run.py a4 captures/first-taps-touch.log --first-taps touch
```

The second command prints four prompts per round, about 4.5 seconds apart.
Tap once and lift fully each time. Keep the screen clear between prompts.

1. **Gentle center** — touch the middle of the display lightly.
2. **Left** — tap a fingertip inside the left edge at mid-height.
3. **Right** — do the same on the right.
4. **Bottom** — tap just inside the display at bottom center, above the bezel.

The bridge resets the controller before each round. The first and last use
32 samples per bank and the middle two use eight. Each round uses the existing
full-window command (`12` or `02` in hex). Prompts follow reports 25, 271, 517
and 763. [Replay](../../lab/first_taps.py) checks the 24-byte reports, diagnostic
slots, lift state and GPIO9 pulses through report 1,025. Each interval must
begin and end clear with one continuous ID 1 touch in the target region,
a release pulse, no cancellation and no Home event.

In upright sensor units, the center spans x = 160–480 and y = 224–672.
Side taps use the same y range with x ≤ 160 or x ≥ 480. The bottom tap
uses the center x range with y ≥ 736.

## 58. Model taps during calibration

Run `python3 -m lab.boundary_model` and `python3 -m unittest tests.test_boundary_model`.
These use the 30 untouched 96-scan traces per reader from experiments 36 and 37.
No device or backup is needed.

1. Add two four-scan pulses to channel 67 near the middle of the screen.
   Use 400 counts for an ordinary signal and 220 for a near-threshold stress
   case. These are fixed inputs, not pressure measurements.
2. Move the first onset from four scans before the first usable report (−4)
   to one scan after it (+1). At −4 the entire pulse falls in calibration.
   At 0 it begins on the first report. Start the repeat at +16.
3. Recompute each bank's rounded mean using 32, 16 or 8 samples per bank.
   The previous integer baseline cancels when subtracting the new mean
   within the same bank. Score the same 24 subsequent scans for each setting.
4. Count contiguous runs at or above 180 separately for each pulse.
   One run counts as a single contact even if shortened. Zero means a miss
   and multiple runs mean a split. The model checks that electrode alone.
5. Slide the 88-scan window (64 calibration scans plus 24 reports) through
   all nine positions in the recording. Shorter baselines use the final 32
   or 16 calibration scans of the same window. Each range gives the minimum
   and maximum count out of 30 across these overlapping positions.

[Results](../../FINDINGS.md#58-can-one-early-tap-affect-the-next)

## 59. Test calibration overlap on the controller

[Replay the marked A4 results](../../FINDINGS.md#59-can-a-single-pulse-produce-two-presses)
without a device or firmware backup.

```sh
python3 -m lab.boundary examples/boundary-idle-a4.log.gz
python3 -m lab.boundary examples/boundary-touch-a4.log.gz
```

Each triple counts trials with **zero / one / two** separate contacts.
At onset −4 the entire first pulse falls in calibration, so expect zero
first contacts. At every other onset expect one. Always expect one repeat.
A split means that a release separated two active runs within one pulse.
Replay checks every report and the GPIO9 pulses, including releases.

### Run in RAM

Use the [counter build](../reader.md#1-test-the-connection-with-the-sparc-counter).
Place the reader flat and **leave the screen and bezel untouched throughout
both commands**, including `touch`. The controller supplies the test signal.

```sh
python run.py a4 captures/boundary-idle.log --boundary idle
python run.py a4 captures/boundary-touch.log --boundary touch
```

Require 24 clear reports per control. Then allow about three minutes for
72 resets. Each setting gets three runs with alternating baseline order.
The [probe](../../REVERSE_ENGINEERING.md#calibration-overlap) adds 400 or
220 counts for four scans to the same electrode twice, keeping the live
sensor noise. Only the equal-strength cases from experiment 58 run here.

### Optional noiseless check

With `llvm-mc`, `llvm-objcopy` and `qemu-system-sparc` on PATH, run
`python3 -m tools.boundary_sim`. The simulator builds temporary SPARC
images, advances the scan index over constant buffers and maps peripheral
registers into RAM. It compares all 24 reports, recovery states, peaks and
GPIO assertion decisions per case with the model. The simulation cannot
measure physical interrupts, scan timing or analog noise.

## 60. Compare paired samples with the ordinary mean

Keep eight samples per bank and the pulse schedule from experiment 59.
Compare the ordinary mean with a [paired estimate](../../firmware/boundary_pair.s)
that discounts a high reading if its partner eight scans away is lower
by more than 64 counts. The first usable report is scan 17 for both.

### Check the model and controller code offline

```sh
python3 -m unittest tests.test_boundary_model tests.test_startup_analysis
python3 -m tools.boundary_sim
```

The tests cover recorded idle noise, held starts, bursts up to eight
scans and two failure cases. The [simulator](#optional-noiseless-check)
adds 13 paired cases to the previous 26, plus four probes at ±64 and ±65
to exercise both sides of the cutoff.

### Replay the marked A4 comparison

```sh
python3 -m lab.boundary examples/boundary-paired-idle-a4.log.gz
python3 -m lab.boundary examples/boundary-paired-touch-a4.log.gz
```

Each triple gives counts of zero, one and two contacts, in that order.
Look for `0/3/0` on every paired repeat. A single contact can still be
short. Run `python3 -m unittest tests.test_boundary` to check that all
four scans of each paired repeat were active and the next scan pulsed
on release.

### Compare on the reader

Use the [counter build](../reader.md#1-test-the-connection-with-the-sparc-counter).
Leave the screen and bezel untouched for both commands. Run the second
only if both controls give 24 clear reports each.

```sh
python run.py a4 captures/boundary-paired-idle-a4.log --boundary paired-idle
python run.py a4 captures/boundary-paired-touch-a4.log --boundary paired-touch
```

The 72 resets alternate the order of the two estimates. Require one contact
and one release per repeat. The first pulse should also give one contact
and one release unless entirely inside calibration (onset −4). Check both
strengths and all six onsets. Run real held starts separately before
considering a change to the release.

## 61. Extend a touch through calibration

[Results](../../FINDINGS.md#61-how-long-can-a-touch-overlap-calibration)

### Replay on recorded noise

```sh
python3 -m lab.boundary_model --overlap
python3 -m unittest tests.test_boundary_model tests.test_startup_analysis
```

Start a 220- or 400-count signal on channel 67 between 16 and zero scans
before the first report. Hold it through reports 1–4, leave reports 5–16
clear and add 220 counts at reports 17–20. The two four-report windows
stay fixed as the time spent in calibration changes.

Compare the 32-sample mean, eight-sample paired estimate and second-lowest
of eight. Each row combines 30 clear recordings and the nine overlapping
alignments from experiment 58. Read each group of four counts as follows.

- **Full** means all four reports reached the 180-count threshold.
- **Short** means only one contiguous part reached it.
- **Split** means activity stopped and restarted within the pulse.
- **Miss** means no report reached it.

### Check the controller code

Run `python3 -m tools.boundary_sim` with the [simulator tools](#optional-noiseless-check).
This includes both quiet controls and 32 sustained inputs in addition to
the 43 earlier cases. Three extra cases inject a downward step to
exercise replacement of the minimum. Check reports, peaks, recovery, GPIO
and readback of all 40 input words.

### Replay the marked A4 comparison

```sh
python3 -m lab.boundary examples/boundary-overlap-idle-a4.log.gz
python3 -m lab.boundary examples/boundary-overlap-touch-a4.log.gz
```

The four counts use the same full, short, split and miss categories as
the model. Each line covers three resets. Replay checks the input
readback, contact reports and release interrupts.

### Run in RAM

Use the [counter build](../reader.md#1-test-the-connection-with-the-sparc-counter).
Leave the screen and bezel untouched throughout. Run the second command
only after both estimates give 24 clear reports each.

```sh
python run.py a4 captures/boundary-overlap-idle-a4.log --boundary overlap-idle
python run.py a4 captures/boundary-overlap-touch-a4.log --boundary overlap-touch
python3 -m lab.boundary captures/boundary-overlap-touch-a4.log
```

Allow about three minutes for 96 resets. The paired and second-lowest
estimates alternate order across three repeats at each strength and
overlap of 4, 8, 9, 10, 12, 13, 14 and 16 scans. Require full responses
and one release per pulse through eight scans for pairing and twelve
for second-lowest. Check for splits at the next scan and misses beyond.

## 62. Test second-lowest calibration with real touches

Use the [counter build](../reader.md#1-test-the-connection-with-the-sparc-counter).
The [live probe](../../firmware/combined_second.s) shares experiment 61's
estimator and reads the panel directly. Each bank keeps the second-lowest
of eight readings per electrode. The first report is scan 17.

### Replay the marked A4 results

[Findings](../../FINDINGS.md#62-does-second-lowest-calibration-survive-real-starts)

```sh
python3 -m lab.starts examples/starts-second-idle-a4.log.gz
python3 -m lab.first_taps examples/first-taps-second-touch-a4.log.gz
python3 -m lab.starts examples/starts-second-home-a4.log.gz
python3 -m lab.starts examples/starts-second-center-a4.log.gz
```

### Check an untouched reader first

Place the marked A4 flat and keep the screen and bezel clear for about
four minutes. For a Lite use `a4lite` and distinct log names throughout.

```sh
python run.py a4 captures/starts-second-idle-a4.log --second-start idle
```

Require 30 clean resets of 96 reports each, then a full 1,025-report
window with recovery closing at scan 1,041. The subsequent two-minute
watch must show a steady scan counter and no GPIO9 edges.

### Follow the action prompts

```sh
python run.py a4 captures/first-taps-second-touch-a4.log --first-taps second-touch
python run.py a4 captures/starts-second-home-a4.log --second-start home
python run.py a4 captures/starts-second-center-a4.log --second-start center
```

1. Tap the visible screen once per prompt. Start with a gentle center tap,
   then tap near the left, right and bottom edges. Repeat after the second
   reset. Require eight clean single contacts with releases, no Home events
   and no cancellations. See [experiment 57](#57-compare-first-and-edge-taps)
   for target regions.
2. Hold Home when prompted, **before reset**. Lift on cue, hold Home
   again, add a finger at screen center, lift Home first, then lift center.
   On the Lite, use the unmarked center of the bottom bezel.
3. Repeat with a finger at screen center through reset. After lifting,
   hold center again, add a second finger to the right, lift center first,
   then release the right finger.

For both held starts require a clear startup, a lift correction in the
right region, a continuous overlap and the remaining contact keeping its
ID. Replay checks every reported touch and release interrupt, plus the
[program signature](../../REVERSE_ENGINEERING.md#multi-touch-reset-trials).

## 63. Retap after second-lowest calibration

[Results](../../FINDINGS.md#63-does-second-lowest-calibration-preserve-quick-retaps)

### Replay the marked A4 recordings

```sh
python3 -m lab.held examples/second-idle-a4.log.gz
python3 -m lab.held examples/second-retaps-a4.log.gz
```

Read the **Before reset** lines separately from the retap score. They
describe the last 16 consecutive contact scans in the reference rows
before each reset. Look for 16 screen points in one run without Home.
The first hold uses the untouched startup. Each subsequent hold tests
what the previous lift correction left behind.

### Run on a reader

Use the [counter build](../reader.md#1-test-the-connection-with-the-sparc-counter).
This loads the same controller program as experiment 62. The bridge now
records the center two rows and Home alongside the screen point so the
lift and return can be timed even when the controller misses the tap.

Place the reader flat with the entire bottom edge clear. Leave it untouched
through the first command and until the first **Hold** prompt in the second.

```sh
python run.py a4 captures/second-idle-a4.log --held-start second-idle
python run.py a4 captures/second-retaps-a4.log --held-start second-retaps
```

1. Check that the idle reference stays clear to scan 1,041 and that all
   30 resets pass. The next command takes its own untouched reference.
2. On **Hold**, press the center of the visible screen. The bridge waits
   for 16 consecutive contact scans before resetting under the finger.
3. On **Again** (trials 1–6), lift and immediately tap the same spot once.
4. For trials 7–10, hold through the longer pause. Lift on **Lift**, then
   wait for **Tap** before tapping once. Keep clear between trials.

Apply the [same criteria as experiment 56](#56-test-retaps-after-short-calibration).
A clean trial has no early points and one uninterrupted screen contact
within the reference tap, with no Home flags. The reference measures
the two center rows relative to the untouched startup. A point just
outside this interval needs inspection because other rows can see the
finger too. This probe checks the point before tracking. Use
[experiment 62](#62-test-second-lowest-calibration-with-real-touches)
for finger IDs and release interrupts.

## 64. Replay lift recovery

Run from the repository root with the checked-in A4 and Lite recordings.
No reader is required.

```sh
python3 -m lab.lift_replay
python3 -m unittest tests.test_lift_replay
```

The [model](../../lab/lift_replay.py) verifies the logs, then uses the
original differences on channels 60–79 and Home where available. Each
start keeps its recorded calibration. All runs use five scans, a
1,024-scan window, a 64-count correction margin and one follow-up
opportunity. A decision takes effect on the next scan.

Compare the 64-count stability limit with 65, 80, 96 and 128. **Global**
applies the new limit to every channel on both correction scans. **Local**
requires two of the eight physical neighbors to qualify at 64 on the
initial scan. Extra channels cannot qualify others. Home and the
follow-up keep the original limit. Discard the extra group if it would
take the correction above 12 channels.

1. Count one contiguous screen response within the reference retap,
   with no early or trailing points and no Home. Exclude unresolved
   retaps. Score the next 16-scan setup hold separately when present.
2. Compare every screen and Home decision with the 64-count model.
   Inspect lost scans even if a tap still passes. Check overlaps against
   the untouched reference after lift and check idle differences against
   both thresholds.
3. Run the synthetic tests for a temporary drop that rebounds after
   correction. A false contact here rules out adopting the rule as is.

See [results and limitations](../../FINDINGS.md#64-can-nearby-electrodes-help-recover-a-split-hold).

## 65. Retry after a retap

Run the [offline model](../../lab/lift_rebound.py) and synthetic controls
on the recordings from [experiment 64](#64-replay-lift-recovery).

```sh
python3 -m lab.lift_rebound
python3 -m unittest tests.test_lift_rebound
```

1. Keep the 64-count rule. Save potential extra screen corrections
   from the local 96-count rule without applying them. Keep a proposal
   only if one of its original qualifying neighbors registers a touch
   on the very next scan, blocking the usual follow-up.
2. After that contact ends, check the first five quiet scans against the
   original stability rule. Try once more on scans two through six if
   none qualify. Cancel on another contact or expiry of the original
   recovery window. Accept corrections within 64 counts of the proposal
   and keep the smaller amount starting on the next scan.
3. Compare applying the correction unconditionally with requiring an
   original neighbor to reach 0, 32, 64 or 180 on each scan. Check for
   lost retap scans, extra points, Home changes and split holds.
4. Simulate channel 67 returning to zero after confirmation during the
   quiet interval of A4 trial four. Count false screen scans. The unit
   tests also cover the immediate rebound and a simultaneous neighbor rise.

See [results and limitations](../../FINDINGS.md#65-can-a-second-check-reject-a-rebound).

## 66. Test neighbor support

Run the [offline comparison](../../lab/lift_support.py) from the repo root.

```sh
python3 -m lab.lift_support
python3 -m unittest tests.test_lift_support
```

1. Assume [experiment 65](#65-retry-after-a-retap) has confirmed the
   extra correction on 67. Subtract each approved correction from its
   startup offset. In channel order 67, 63, 77 the remaining errors
   are (86, 99, 104) and (86, 102, 110) for the two banks.
2. Place that pattern over channel 72 in the full-grid recordings
   from experiments 39 and 40. Rotate the right and upper neighbors
   together by quarter turns. Test all four orientations and both
   banks on each sample. Use seconds 7–11 (end excluded) of each
   light hold. Verify the corrected center reaches 180 in every case.
3. For idle samples, simulate the center returning to raw zero. The
   extra 518 counts would trigger a point if allowed. Test with no
   additional rise, then add 64 or 128 counts across the screen, to
   either neighbor alone and to both together. Reject controls where
   the rise alone would trigger a point.
4. Require the stronger corrected neighbor to reach 32. Compare that
   rule with also requiring the weaker one to reach −64 (the high
   reading used for its original correction). Repeat both checks after
   subtracting the median of the other 137 screen electrodes from the
   neighbors. Leave the center threshold alone.

The test isolates the decision to use an extra correction. It assumes
the A4 offsets transfer to the new positions and to the Lite. It does
not replay startup timing or tracking. See the [results](../../FINDINGS.md#66-can-two-neighbors-distinguish-a-light-touch-from-a-rebound).

## 67. Record the neighborhood after a retap

Use the [RAM probe](../reader.md) on the marked A4. Leave the screen
and bezel clear through the idle run and the next reference startup.

```sh
./build.sh
python run.py a4 captures/neighborhood-idle-a4.log --held-start neighborhood-idle
python run.py a4 captures/neighborhood-touch-a4.log --held-start neighborhood-touch
```

Require a clear reference through scan 1,041 and 30/30 clear resets.
For each of the six rounds follow the terminal cues.

1. **Hold center** on the visible screen until the controller restarts.
2. On **Again**, lift and immediately tap the same spot once. Lift again.
3. On **Gentle hold**, press lightly on the same spot or about half a
   fingertip to the left or right of center as indicated. Keep still
   until **Lift**, then leave the screen clear until the next cue.

The [recorder](../../bridge/main/probe.c) reads channels 50–89 plus Home
on each scan of the second-lowest image. It keeps the upload and startup
reads at 100 kHz and reads four-row frames at 200 kHz. A missing scan,
stale slot or inconsistent correction stops the run.

Score retaps as in [experiment 63](#63-retap-after-second-lowest-calibration).
A complete gentle hold requires one uninterrupted reference interval,
screen points on exactly those scans and no Home. The reference compares
the four rows with the untouched startup, using the matching scan bank.

The [analysis](../../lab/neighborhood.py) picks the electrode with the
largest average startup offset. Skip incomplete neighborhoods and
unsettled corrections. Count reference scans during the gentle hold
where only that electrode crosses 180 within the four rows and only
with its correction. Compare two checks on those scans.

- At least one adjacent electrode from the initial correction reaches 32.
- At least two of the eight adjacent electrodes reach 32, including
  electrodes outside the correction group.

See the [findings](../../FINDINGS.md#67-what-do-the-eight-neighbors-see-after-a-retap).

## 68. Follow the starting touch

Use the [RAM probe](../reader.md) on the marked A4. Keep the panel and
bezel clear until the first hold cue.

```sh
./build.sh
python run.py a4 captures/follow-idle-a4.log --held-start follow-idle
python run.py a4 captures/follow-touch-a4.log --held-start follow-touch
```

Require all 11 four-row positions to pass the idle check. Each has 32
clear reference scans, a second startup and 96 scans at the selected
position. The log must replay without a stale or missing scan.

1. On **Hold**, touch halfway between the left and right edges at
   the requested height. Use the center for **middle** and halfway toward the top
   or bottom of the visible screen for **upper** or **lower**.
2. Keep holding through the reset. On **Again**, lift and immediately
   tap the same spot once, then lift again.
3. On **Gentle hold**, touch lightly at that height in the same spot
   or about half a fingertip left or right as requested. Wait for
   **Lift**, then leave the screen clear until the next hold cue.

Repeat the three heights twice. Each round starts with fresh untouched
calibration. The [recorder](../../lab/held.py) selects four rows from the
median height of 16 consecutive screen reports. It reads the saved
untouched values for those rows and Home before the held reset. The
rows stay fixed until the round ends.

Check that the strongest startup electrode has all eight neighbors
in view. Use the [same scores as experiment 67](#67-record-the-neighborhood-after-a-retap)
and inspect any unsupported scans at the start and end of each hold.
See the [results](../../FINDINGS.md#68-can-the-recorder-follow-a-held-touch).

## 69. Replay the five-scan gap

Run this [comparison](../../lab/short_gap.py) offline.

```sh
python3 -m lab.short_gap
python3 -m unittest tests.test_short_gap
```

Combine the retaps and overlapping starts from [experiment 64](#64-replay-lift-recovery)
with the four-row captures in experiments 67 and 68. Skip each untouched
reference reset. Use the logged startup baseline and original deltas
for decisions. Only the next scan sees an update. Each replay sees
20 or 40 screen electrodes and Home where recorded.

Compare five stable scans with four. Then keep five scans and try the
following fallback only when the ordinary initial decision fails.

1. Keep ordinary qualifying electrodes. For other screen electrodes,
   require the last four samples to lie between −1536 and −180 with a
   span of at most 64. The shift is the smallest drop minus 64.
2. Require a first drop of at least 116 counts, shallower than all four
   later drops. With the shift applied, that first sample must be at
   most zero (settling +0) or 64 (settling +64).
3. Allow at most 12 proposals. Keep only electrodes with another
   proposal among their eight physical neighbors. Leave the independent
   Home rule and the follow-up scan unchanged.

Score a clean retap as one uninterrupted screen report sequence confined
to the reference tap, with no Home reports, from startup through 24
clear scans after the tap. One of 84 attempts has no separate reference
tap. Compare individual active scans over the full logs too, including
the five overlapping starts and the split hold after trial four of
experiment 63.

Finally replay trial four of experiment 67 through scan 139. Instead of
the tap, repeat the final sample with just electrode 52 back at zero.
Check whether the resulting peak reaches 180. The tests also cover a
pair of drops returning together and weak contact at onset and lift.
See the [results](../../FINDINGS.md#69-can-five-clear-scans-be-enough-for-a-retap).

## 70. Confirm a provisional correction

Run the [offline comparison](../../lab/retap_confirm.py) and the
[regression cases](../../tests/test_retap_confirm.py).

```sh
python3 -m lab.retap_confirm
python3 -m unittest tests.test_retap_confirm
```

Use the [same inputs and scoring](#69-replay-the-five-scan-gap).
Run the ordinary five-scan rule and settling +64 independently.
Keep ordinary peaks at or above 180 and all Home decisions. On a
quiet screen, allow a proposed peak of at least 180 for this scan only.
Neither history sees that decision. Save the raw screen readings on
the scan that first proposes the correction.

Compare these checks on physical neighbors in the recorded rows.

- **Pair** requires another provisionally shifted electrode reaching
  64 after correction.
- **Away** adds a requirement that both original differences be more
  than 64 counts from the current median of unshifted screen electrodes.
- **Positive** starts from Pair. The peak electrode must be more than
  64 below that median and any neighbor at least 32 above it.
- **Third** and **Fourth** start from Away. Require one or two other
  neighbors of the peak to rise at least 32 counts above the median
  change of all recorded screen electrodes since the saved scan.

Repeat scan 139 of the missed tap as scan 140. Return 52 to zero alone,
then with 57. Also test 52 at −128 with 57 at +64 or +128. On the split
hold recording, repeat the [late rebound](#65-retry-after-a-retap) and
inject partial returns on scans 140–250. Count screen activity before
tracking. The tests also vary channel 56 on the actual tap and preserve
the weak onset and lift from experiments 68 and 67.
See the [results](../../FINDINGS.md#70-can-the-return-confirm-an-early-correction).

## 71. Time the returning signal

Run the [timing comparison](../../lab/retap_timing.py) and
[regression tests](../../tests/test_retap_timing.py) offline.

```sh
python3 -m lab.retap_timing
python3 -m unittest tests.test_retap_timing
```

Use the [experiment 70](#70-confirm-a-provisional-correction) recordings
and its Away check. On each scan subtract the previous raw reading on
each screen electrode, then subtract the median of those changes.
Require both members of the proposed pair to rise at least 64 counts
on the same scan. Check the other physical neighbors of the peak.

- **Every** requires one more rise of at least 32 on every active scan.
- **Third**, **Fourth** and **Strong** check only at onset. Require one
  rise of 32, two of 32 or one of 64 respectively. Carry confirmation
  forward only while the same peak and partner still pass Away.
- **Sustained** starts like Third. On later scans require at least one
  other neighbor to remain 32 counts up relative to the scan just
  before onset, after removing the median change over that interval.

Keep the ordinary recovery path and Home decisions independent.
Compare active scans, retap scores and the split hold. Repeat the
six-count reduction on 56 at scan 140 of the missed tap.

Reuse experiment 70's simulated returns. For the timing sweep, set
67 and 77 to −128 starting at scan 140 of the split hold recording.
Add 64 to 62 and 72 starting one to 110 scans later and count trials
with any activity through scan 250. Also try the extra rise for scan
140 alone. Finally, move the simultaneous onset through scans 140–250,
keeping the entire original prefix before each injection. Count only
the injected scan in this last sweep.
See the [results](../../FINDINGS.md#71-can-timing-separate-a-returning-finger-from-a-rebound).

## 72. Measure local rises at idle

Run the [comparison](../../lab/idle_rises.py) and its
[tests](../../tests/test_idle_rises.py) offline.

```sh
python3 -m lab.idle_rises
python3 -m unittest tests.test_idle_rises
```

Use the 13 untouched recordings listed in `IDLE`. They contain the
original screen differences on consecutive scans in two or four rows.
Keep every reference and reset separate. Exclude Home. Full-grid
snapshots in the earlier idle logs skip scans, so they cannot supply
the same measurement. Score the possible edge contact from experiment
67 separately.

1. Difference successive samples of each electrode. Compare the raw
   changes with the [experiment 71](#71-time-the-returning-signal)
   rises after subtracting the median change of the recorded strip.
2. Count transitions with an adjacent pair rising at least 32. Check
   whether both rise at least 64 with another neighbor of either
   member rising at least 32. Use physical adjacency. No proposed
   correction or screen report is required for this signal check.
3. Count a center as complete when all its physical neighbors are
   in the strip. A panel edge has fewer neighbors than an interior
   location. Never fill missing readings with zero.

For each scorable retap, split off the final transition inside the
reference-clear gap before the tap. Also measure the 23 transitions
within the 24 reference-clear scans after the tap. Exclude transitions
across contact boundaries. Replay Sustained to find new contact onsets
absent from the ordinary path. Select the highest qualifying peak,
breaking ties by channel numbers. See the [results](../../FINDINGS.md#72-how-often-do-nearby-electrodes-rise-together-at-idle).

## 73. Hide one row of neighbors

Run the [offline comparison](../../lab/retap_coverage.py) and
[regression tests](../../tests/test_retap_coverage.py).

```sh
python3 -m lab.retap_coverage
python3 -m unittest tests.test_retap_coverage
```

Select the strongest startup electrode by the sum of its two calibration
offsets, as in experiment 67. Keep only four-row trials covering all
eight neighbors. Check that the original strip reproduces the A4's
screen activity. Hold the reference tap and later hold intervals fixed.

1. Hide the entire row immediately above or below the target. For
   comparison also drop the distant row, leaving two contiguous rows.
   Keep Home, scan numbers and physical channel numbers unchanged.
2. First limit visibility while applying the recorded corrections on
   their original schedule. Then rerun ordinary recovery and
   [Sustained](#71-time-the-returning-signal) from startup with the
   reduced inputs. Compare active scans and delay from reference onset.
3. On the first reference scan of each gesture, check the startup
   electrode and its two strongest visible neighbors for rises of
   at least 64, 64 and 32. Do this with the original median change
   and again with the median of the remaining rows. This measures
   available evidence independently of the recovery decision.

Separately compare ordinary replay with the controller's screen peak
on the [four gained onsets](#72-measure-local-rises-at-idle). These
incomplete recordings cannot serve as full-neighborhood controls.
See the [results](../../FINDINGS.md#73-can-missing-neighbors-make-a-real-tap-disappear-in-replay).

## 74. Shorten centered retaps

Run the [offline comparison](../../lab/centered_retaps.py) and
[protocol tests](../../tests/test_centered_retaps.py).

```sh
python3 -m lab.centered_retaps
python3 -m unittest tests.test_centered_retaps
```

Use the first retap in each [centered recording](#68-follow-the-starting-touch).
Stop after 24 clear scans, before the gentle hold. Replay the original
samples, then remove the last two or four clear scans immediately before
each return. Keep the lift and the returning samples unchanged. Move
the return and release earlier by whole pairs of scans to preserve
bank parity. Recompute both correction paths. Only the original
timing has actual controller reports. See the
[results](../../FINDINGS.md#74-what-if-a-centered-retap-returns-sooner).

### Record physical retaps

Use the [RAM probe](../reader.md) on the marked A4. Check all 11 idle
positions before the gesture run. Allow the reader to reboot between
commands.

```sh
./build.sh
python run.py a4 captures/centered-idle-a4.log --held-start follow-idle
python run.py a4 captures/centered-retaps-a4.log --held-start follow-retaps
python -m lab.centered_retaps captures/centered-retaps-a4.log
```

Each of eight rounds starts with an untouched reference. On **Hold
center**, hold the middle of the screen through the reset. On **Again**,
lift and immediately tap the same spot once. Leave the screen and
bezel clear until the next hold cue.

Look for five or six clear scans before the tap. Check the startup
electrode and every returning reference peak, including ties. A
startup of `None` or a return with fewer than eight neighbors means
the recording has incomplete coverage. Keep unresolved gestures
separate. Compare individual active scans, reports outside the tap
and Home activity. The experimental rules run only in replay.

## 75. Measure centered retaps

Replay the [idle sweep](../../examples/centered-idle-a4.log.gz) and
[eight physical retaps](../../examples/centered-retaps-a4.log.gz)
from the marked A4.

```sh
python3 -m lab.held examples/centered-idle-a4.log.gz
python3 -m lab.held examples/centered-retaps-a4.log.gz
python3 -m lab.centered_retaps examples/centered-retaps-a4.log.gz
python3 -m unittest tests.test_measured_retaps
```

For a fresh capture use the [eight-round protocol](#record-physical-retaps).
Keep all attempts, including gaps shorter than five scans. Check the
starting electrode and each returning reference peak separately. They
can differ even when the finger aims for the same spot.

Use the untouched reference to count consecutive clear scans between
the initial hold and the tap. Group trials by that measured gap.
Compare the actual screen reports with Five, Pair, Away and Sustained
over the recorded four rows. Check for points before the tap, during
the 24 clear scans after it and on Home. Score both tap detection and
duration so a one-scan report cannot hide a truncated contact. See
the [results](../../FINDINGS.md#75-what-did-the-a4-report-on-real-short-retaps).

## 76. Separate onset and continuation

Run the [offline comparison](../../lab/retap_continuation.py) and
[regression tests](../../tests/test_retap_continuation.py).

```sh
python3 -m lab.retap_continuation
python3 -m unittest tests.test_retap_continuation
```

Combine the [experiment 71](#71-time-the-returning-signal) recordings
with the eight [measured retaps](#75-measure-centered-retaps). Check
Sustained against the original replay on every start. Use its onset
check unchanged. On subsequent scans require the same directed pair,
corrected readings of at least 180 and 64 respectively, and another
neighbor still at least 32 up relative to the pre-contact scan after
median subtraction. If the pair fails, require a new onset.

Compare the following distance checks during continuation. Use raw
differences relative to the current median of the unshifted screen
electrodes. Leave ordinary reports, recovery decisions and Home alone.

- **Sustained** requires both members more than 64 from that median.
- **Onset only** skips the distance check during continuation.
- **One** requires at least one member more than 64 away.
- **Witness** accepts both members as in Sustained. If just one
  qualifies, an extra neighbor satisfying the 32-count rise must
  also be unshifted and more than 64 above the current median.

Repeat the earlier rebound, timing and weakened-tap checks. Add two
tests that change the evidence after an accepted onset.

1. On the split-hold recording, start the simultaneous disturbance
   on scan 140 as in experiment 71. From 141 through 250 set 67 to
   zero. Repeat with 72 also set to +96.
2. Keep centered trial 4 through scan 132. During the next 24 scans
   set 52 and 57 to zero. Repeat with 57 at −128, then with 57 at
   −128 and 62 at +96. Keep all other readings as recorded.

See the [results](../../FINDINGS.md#76-can-we-relax-the-rebound-check-after-a-tap-starts).

## 79. Compare neighbor rises at onset

Replay the [results](../../FINDINGS.md#79-can-the-size-of-a-neighboring-rise-rule-out-a-false-press)
without a reader.

```sh
python3 -m lab.retap_onset
python3 -m unittest tests.test_retap_onset
```

Use the recordings and post-lift controls from experiment 76. Keep
[Sustained](#71-time-the-returning-signal) for continuation. Only
change how a pair first qualifies for a provisional correction.

After subtracting the median change, take the larger rise in the pair
and the largest rise among the peak's other recorded neighbors.
Compare four checks, each requiring the original Sustained onset.

- **Sustained** adds no restriction.
- **Quarter** requires the other rise to reach a quarter of the larger pair rise.
- **Either** accepts Quarter or a pair member whose raw reading exceeds
  the current median of unshifted screen electrodes by more than 64.
- **Half** uses the same exception with a fraction of one half.

Run the timing sweep from experiment 71. For each of the 111 clear
scans, keep the recorded history up to that scan, then set 77 to −128
and 67 to −128 or −256. Add 64, 96, 128 or 160 to both 62 and 72.
Count only the injected scan. Each variation uses the same recording.

Separately, in trial 4 of `neighborhood-touch-a4`, copy scan 139 over
140, set 52 to −128 and 57 to +96, then add 0, 31 or 32 to 62.
Compare the corrected peak with the ordinary five-scan result.

## 80. Wait one scan on ambiguous presses

Replay the [results](../../FINDINGS.md#80-can-one-more-scan-confirm-an-ambiguous-tap)
without a reader.

```sh
python3 -m lab.retap_delay
python3 -m unittest tests.test_retap_delay
```

Start with [Either](#79-compare-neighbor-rises-at-onset). Keep ordinary
reports, Home and persistent corrections intact. For delayed presses,
require the same peak and partner to pass Sustained continuation on the
next scan. Report only the current scan. Never backfill the first
scan or extend a release.

- **Wait** delays every provisional pair.
- **Selective** reports immediately if the largest other rise reaches
  half the larger rise in the pair. Otherwise it waits.
- **Growth** uses the same immediate path. For a waiting pair, both
  electrodes must also rise at least 32 above the median change between
  the first and second scans. A failed pair stays suppressed until it breaks.

Compare the first report within each reference tap with Either. Count
a miss if the whole interval is clear. Check the next 24 scans for late
reports. Repeat the weakened tap and post-lift checks. In the five-scan-gap
tap reduce electrode 52 by 13 or 14 on scan 141 only.

For experiment 79's three-electrode overshoot, follow the pulse with
a clear scan, a repeated pulse or a pulse with both pair members 32
higher. End each trial clear.

For the split-hold recording, inject at each of the first 109 of 111
quiet scans. This leaves room for a second sample and a clear control.
Set 67 and 77 to −128 and add 160 to the recorded readings on 62 and 72.
For the stronger relative rise set 67 to −256 and add 208 instead.
Also repeat with −128 and 128, and −256 and 96. Test one scan, two
scans with the same pair values, and two scans with both members raised
by 32 on the second. Count each placement once if any of those three
scans reports a press. Separately hold each disturbance across all
111 scans and count active scans.

## 81. Isolate the four-scan gap

Run the [comparison](../../FINDINGS.md#81-why-did-the-four-scan-retap-disappear)
without a reader.

```sh
python3 -m lab.four_scan
python3 -m unittest tests.test_four_scan
```

Compare ordinary five-scan recovery with a permanent switch to four
stable scans. Independently freeze the first four-scan proposal before
the follow-up scan. Try it only on the next scan, alongside ordinary
five-scan recovery. It can add a screen point during a quiet scan.
It never changes persistent shifts, Home or ordinary reports.

Use the last sample of the proposal as the anchor. Require a corrected
peak of at least 180, a corrected adjacent partner of at least 64 and
the [Sustained onset rises](#71-time-the-returning-signal) relative to
that anchor. Recheck the same ordered pair on each scan until it fails.
Measure distance from the current median of unshifted screen electrodes.

- **Both** requires both pair members more than 64 from background.
- **One** requires at least one member that far away and an unshifted
  neighbor of the peak more than 64 above background.
- **Two** adds a second unshifted neighbor more than 32 above background.
- **Strong** raises that second limit to more than 64.

Each qualifying unshifted neighbor must also have risen at least 64
after subtracting the median change. In centered trial 8, repeat with
4 and 5 added to electrode 52 on scan 129 only.

For the timing controls remove whole bank pairs from the clear gaps in
experiment 68 trials 3, 4 and 6 and centered trial 2 until four scans
remain. Keep the tap and 24 following scans. Replay the post-lift cases
from experiment 76 and the overshoots and sustained disturbances from
experiments 79–80 separately.

Finally replace the tap in centered trial 8 with copies of scan 128.
For one or four scans set 52 and 57 to −128 and add 64, 142, 143 or
160 to both 62 and 67. Repeat with 52 at −256 and both neighbors
raised by 208. End with a clear sample.

## 82. Measure the first scan after a proposal

Replay the [measurements](../../FINDINGS.md#82-how-large-are-the-first-rises-after-lift)
without a reader.

```sh
python3 -m lab.post_lift
python3 -m unittest tests.test_post_lift
```

Use the 97 starts from [experiment 81](#81-isolate-the-four-scan-gap).
Freeze the first four-scan correction. Skip starts without a screen
proposal or an adjacent pair. Measure only the very next scan. Require
four reference-clear samples during the proposal and no bezel contact
through the following two scans where bezel readings are available.

Classify the measured scan by the untouched reference. A return reaches
180. A last clear scan stays below 180 but the following scan reaches
it. Otherwise both scans are clear. Separately mark long-hold trials
7 onward in the retap series where the measurement preceded the tap
cue. Reconstruct the cue from the 576 initial frames and the first
24 consecutive clear frames after the lift cue.

1. Subtract the median screen change from each electrode's change.
2. For each adjacent shifted pair take the smaller rise. Report the
   largest such value for the scan.
3. At each possible peak in those pairs, rank the rises of its recorded
   unshifted neighbors. Maximize first and second place independently
   across peaks. Never fill missing readings with zeros.
4. Compute the projected screen peak and run experiment 81's Two check
   on the original geometry. Count each scan at most once.
5. Separately replay the +142 and +143 injections from centered trial 8.
   Recompute the reference from the modified samples using the matching
   bank on scan 129. Exclude both injections from the recorded counts.

## 83. Hold and lift without retapping

Replay the [marked A4 results](../../FINDINGS.md#83-can-a-lift-alone-look-like-a-retap)
without a reader.

```sh
python3 -m lab.held examples/lift-control-idle-a4.log.gz
python3 -m lab.lift_control examples/lift-control-a4.log.gz
python3 -m lab.lift_control examples/lift-control-repeat-a4.log.gz
python3 -m unittest tests.test_lift_control
```

To repeat on a reader, build with `./build.sh`. Run the idle sweep
untouched. Wait for all 11 bands to pass and the reader to reboot
before starting the second command.

```sh
python run.py a4 captures/lift-control-idle-a4.log --held-start follow-idle
python run.py a4 captures/lift-control-a4.log --held-start follow-lifts
```

Watch the terminal for eight rounds. Leave the reader clear during
calibration. Lay it flat and keep the bottom edge clear.
At **Hold center**, hold one finger still in the middle of the display.
At **Lift**, lift completely and wait for the next hold cue. Do not
retap. Give any spoken instructions before starting the recording
so the first hold begins only after calibration.

Each round uses a fresh untouched reference. Sixteen consecutive
screen points select four rows around the hold. After the held reset,
record 80 scans before the lift cue and exactly 288 scans after it.
The recorder keeps that entire window even if the screen never clears
or appears to register a second contact.

Check the held reference, full-screen reports and Home throughout.
Count reference returns after the first clear scan following the cue.
A missing lift remains unresolved. Independently check the first scan
after a four-scan proposal using [experiment 82](#82-measure-the-first-scan-after-a-proposal).
Report incomplete coverage and missing proposals separately. The
two-neighbor rule runs only in replay.

Read the replay table in scans. `Held` counts reference touches in
the 80 scans before the cue. `Delay` counts scans until the recorded
rows first fall below 180. From that scan onward, `Returns` counts
reference touches, `RefPeak` gives the maximum reference reading and
`After` counts actual screen reports. These are undefined if the hold
never clears.

`Screen`, its `Bottom` subset (y ≥ 832) and `Home` cover the whole
held start. `Closed` marks recovery closed without a correction.
`LocalTwo` counts simulated screen reports using the four recorded
rows. `First`, `Rise`, `Peak` and `Coverage` describe the first scan
after the local proposal. The replay cannot see electrodes outside
the band, even when the controller reports a point there.

## 84. Replay an early edge report

Reproduce the [results](../../FINDINGS.md#84-can-an-early-edge-report-hide-a-later-tap)
without a reader.

```sh
python3 -m lab.early_contact
python3 -m unittest tests.test_early_contact
```

1. Replay all 16 held starts from [experiment 83](#83-hold-and-lift-without-retapping)
   using only the four measured rows and Home. Where the A4 reported
   bottom contact, represent just the first report with one extra
   screen electrode at its recorded peak for that scan. Leave it at
   zero otherwise. Check whether this alone closes recovery.
2. Use the six [follow-up taps](#74-shorten-centered-retaps) and eight
   [short retaps](#75-measure-centered-retaps). Verify the five-scan
   replay against the controller's screen activity, Home flag, recovery
   state, shifts and tap peaks before adding any signal.
3. Add a single 180-count pulse on the extra electrode at scan 17,
   the first scan after calibration. Repeat in tests at the other
   three observed closure times. Check 179 as a negative control.
   A pulse on the correction scan can still block it. One scan later
   it can prevent additions but cannot undo an applied correction.
4. Use the untouched reference to locate the first return after lift.
   Count a tap if any scan in that interval reaches 180. Exclude the
   injected point itself and the later gentle holds. Compare the
   strongest electrode at held calibration with the electrode at
   maximum reference signal during the tap.

The extra electrode stands in for activity outside the sampled rows.
No bottom-row waveform or coordinates are inferred. This tests the
recovery decision before ID assignment or reader gesture handling.

## 85. Pause recovery during contact

Reproduce the [comparison](../../FINDINGS.md#85-can-recovery-resume-after-another-contact)
offline.

```sh
python3 -m lab.pause_recovery
python3 -m unittest tests.test_pause_recovery
```

While still searching, publish each screen or Home contact and clear
the lift history. Require five new clear scans before a correction.
Preserve the original deadline, stability limits, one follow-up scan
and cap of twelve corrections. Never reopen a completed decision.

1. Repeat [experiment 84](#84-replay-an-early-edge-report) at scan 17.
   Move the pulse from seven scans before the first reference tap scan
   to one scan before it. Score the tap interval only. Verify that the
   pulse survives and the following 24 release scans stay clear.
2. Replay the 16 lift controls with each reported bottom peak on an
   extra electrode at its original scan. Other samples on that electrode
   are zero. Check the current rule against the archived reports first.
3. Reconstruct ordinary contacts by adding back each matching bank's
   calibration offset in the 14 retaps and 16 lifts. Use these separate
   runs to check for corrections after an untouched startup.
4. Compare the two rules on all 97 original starts, including the five
   screen and Home overlap trials. Check changes to the signed samples
   on scan 136 of centered trial 6 after its new correction.
5. The tests also check the earlier single and correlated disturbances
   on the split hold, a temporary negative step after ordinary contact,
   and interruptions at the original deadline.

Only the recorded rows and available Home readings enter the model,
apart from the explicit edge pulses. They cannot reproduce electrical
interactions across the whole panel. The output counts active scans
before tracking or interrupt delivery.

## 86. Exclude the area around a contact

Reproduce the [results](../../FINDINGS.md#86-does-distance-protect-recovery-from-a-second-touch)
offline.

```sh
python3 -m lab.distant_recovery
python3 -m unittest tests.test_distant_recovery
```

Start with [experiment 85](#85-pause-recovery-during-contact). During
the search, remember every screen electrode at or above 180 and its
physical neighbors, including diagonals. Exclude their union and Home
from the initial correction and the one permitted follow-up. A Home
report still ends the search. Preserve the five fresh scans, original
deadline and overflow check before exclusions.

1. Compare the current rule, unrestricted pause and this narrower rule
   on the 14 retaps and 16 lifts. Use one extra electrode for bottom
   reports. No measured band includes either of the bottom two rows,
   so no bottom-row position can block a measured channel.
2. Check the 97 original starts and replay the 30 retap and lift trials
   against untouched calibration. Repeat the centered trial 6 injections.
3. After a simulated press on 66, insert five scans at −244 on nearby
   52 and 62, Home alone, or distant 2 and 7. Return to zero and check
   each region. The screen pairs are physically adjacent in both cases.
4. For the four lifts with bottom reports, select the largest correction.
   On the second scan after the decision, replace that electrode's raw
   difference with 179 or 180 minus the correction. Replay the same
   inputs with and without the bottom reports. Leave every other
   measured sample unchanged.

The extra electrode represents reported activity. Its raw waveform
and any interactions with the center were outside the recorded band.

## 87. Pair center retaps with a second contact

Does a separate bottom-screen touch during a held start change the
next center tap? Replay the [Lite results](../../FINDINGS.md#87-can-a-real-bottom-tap-interfere-with-a-center-retap)
without a reader.

```sh
python3 -m lab.held examples/second-contact-idle-a4lite.log.gz
python3 -m lab.second_contact examples/second-contact-a4lite.log.gz
```

To collect new data, follow the [reader setup](../reader.md). The
commands below use the Lite. For a marked A4 substitute `a4` for
`a4lite` in the device name and filenames.
Run the first command with the display and bezel untouched. Wait for
11/11 clear bands and a reboot before the second command.

```sh
python run.py a4lite captures/second-contact-idle-a4lite.log --held-start follow-idle
python run.py a4lite captures/second-contact-a4lite.log --held-start follow-pairs
python3 -m lab.second_contact captures/second-contact-a4lite.log
```

Lay the reader flat. Leave it clear until the terminal prompts you.
Use the same center spot throughout the eight rounds.

| Cue | Action |
|---|---|
| Hold center | Hold one fingertip still in the middle of the screen. |
| Keep holding | Keep that finger down. Do nothing with the other hand. |
| Tap bottom | Keep holding the center. With the other hand, tap once about 1 cm above the bottom of the visible display. Avoid the bezel. |
| Lift | Remove the center finger. Wait for the next cue. |
| Tap center | Tap the original spot once and lift. Keep clear until the next round. |

### Scoring

Run four pairs. The control comes first in pairs 1 and 3. Each trial
starts with fresh untouched calibration, then resets with the center
held. Give the second cue after 64 scans and the lift cue 208 scans
later. Wait for 24 clear center scans before prompting for the retap.
Allow 288 scans for it to start. Use the untouched reference to find
the tap even if the controller reports nothing.

Require one center hold, a release, one retap and a final release.
Reject Home activity. A control needs a quiet hold. In the other trial,
require one continuous run of bottom reports (y ≥ 768) after the second
cue, with at least 24 scans of continued center contact after it ends.
Verify that the first bottom report closed recovery. Keep the sampled
band clear of the bottom three rows.

Reject ties for the strongest retap electrode, including ties across
scans. Match the startup and retap electrodes within
one physical neighbor, both within a trial and across its assigned pair.
Keep invalid trials visible and exclude their pairs from the totals.
Count detection if the controller reported a screen point during the
reference tap. Count extra reports outside that interval separately.

Replay [experiment 86](#86-exclude-the-area-around-a-contact) using the
recorded center rows and each bottom report's screen peak as a separate
input. Only compare projections when the current model reproduces the
recorded screen activity, Home, recovery state and sampled shifts in
both trials. Count any other changed reports separately. This does not
reconstruct the raw bottom waveform or test reader gestures.

Run `python3 -m unittest tests.test_second_contact` without a reader.
The tests cover the Lite results and a synthetic recording with missed taps.

## 88. Check neighbors after distant recovery

Reproduce the [results](../../FINDINGS.md#88-can-neighboring-sensors-distinguish-a-retap-from-a-rebound)
offline.

```sh
python3 -m lab.recovery_rebounds
python3 -m unittest tests.test_recovery_rebounds
```

1. Replay the four bottom trials in [experiment 87](#87-pair-center-retaps-with-a-second-contact).
   Keep trial 3 separate when scoring retaps. Repeat on the 14 marked
   A4 returns with the simulated pulse at scan 17 from experiment 84.
2. Apply corrections starting the scan after each decision. Keep all
   ordinary screen reports. For each additional scan, test whether
   any electrode reaching 180 has at least one or two physical neighbors
   with positive centroid weight (corrected reading above 64). Require
   complete neighborhoods and count each scan once.
3. For the Lite bottom trials and the four marked A4 lift controls
   with edge reports, start the quiet interval after the follow-up
   opportunity. Exclude the reference tap. Measure the peak and
   the smallest additional rise needed to reach 180 on a shifted
   electrode. Compare consecutive quiet scans only, skipping the
   transition across the tap.
4. Independently replace one, two or three shifted readings with
   zero before correction on each quiet scan. Include each distinct
   group once if it contains a shift of at least 180 adjacent to all
   other members. Keep the applied shifts and all other inputs fixed.
   Check a partial return at the 64/65 boundary on Lite trial 6.

The model scores screen activity before finger tracking. It uses
the four recorded rows and a proxy for the earlier bottom reports.
No additional sensor samples are inferred.

## 89. Lift after a bottom tap

Check for false presses after a bottom tap with no intentional retap.
Replay the [Lite results](../../FINDINGS.md#89-does-a-bottom-tap-cause-a-false-press-after-lift)
without a reader.

```sh
python3 -m lab.held examples/second-lift-idle-a4lite.log.gz
python3 -m lab.second_lift examples/second-lift-a4lite.log.gz
python3 -m unittest tests.test_second_lift
```

For a new recording, follow the [reader setup](../reader.md). Leave the
display and bezel untouched for the first command. Wait for 11/11 clear
bands and a reboot before starting the second.

```sh
python run.py a4lite captures/second-lift-idle-a4lite.log --held-start follow-idle
python run.py a4lite captures/second-lift-a4lite.log --held-start follow-second-lifts
python3 -m lab.second_lift captures/second-lift-a4lite.log
```

Lay the reader flat. Repeat these cues six times.

| Cue | Action |
|---|---|
| Hold center | Hold a fingertip still at the center of the visible display. |
| Tap bottom | Keep holding. With your other hand, tap once about 1 cm above the bottom of the visible display. |
| Lift | Lift both hands. Leave the reader clear until the next cue or completion. |

Each round uses the [paired test](#87-pair-center-retaps-with-a-second-contact)
through the lift cue. Continue recording through scan 1041 even if
contact returns. Count device reports and returns above the untouched
reference threshold from the first clear center scan onward.

For replay, require a continuous hold through the lift cue and one
uninterrupted bottom tap that closes recovery at least 24 clear scans
before lift. Keep any later activity in the results. Represent the
bottom reports with one remote electrode. Check that ordinary replay
reproduces the device's screen and Home flags and final correction
before comparing distant recovery.

Count projected reports from lift. Measure signal changes only after
the follow-up scan, when the final shifts apply. For each consecutive
pair of scans, take the smaller rise on each physically adjacent pair
in the four screen rows, then the largest across pairs. Repeat after
subtracting the median change across the 40 screen electrodes on that
transition. Never compare scans across resets.

## 90. Record the full grid through lift

Check the [Lite results](../../FINDINGS.md#90-does-distant-recovery-work-across-the-full-grid)
offline. The paired counts show the current rule first and distant
recovery second.

```sh
python3 -m lab.held examples/grid-idle-a4lite.log.gz
python3 -m lab.grid_recovery examples/grid-lifts-a4lite.log.gz
python3 -m unittest tests.test_grid_recovery
```

For a new run, follow the [reader setup](../reader.md) and rebuild the
bridge with `./build.sh`. Lay the reader flat. Leave the display and
bezel clear for the first command. Wait for two clear trials and a
reboot before the second.

```sh
python run.py a4lite captures/grid-idle-a4lite.log --held-start grid-idle
python run.py a4lite captures/grid-lifts-a4lite.log --held-start grid-lifts
python3 -m lab.grid_recovery captures/grid-lifts-a4lite.log
```

Repeat the [hold, bottom tap and lift](#89-lift-after-a-bottom-tap)
six times. In rounds 2, 3 and 6, wait for **Tap center** after
lifting, then tap the original spot once. Otherwise keep both hands
clear until the next prompt. Every round gets a fresh untouched
reference and continues through scan 1041 regardless of activity.

The RAM bridge uses 400 kHz for full-grid reads and 100 kHz for
uploads. The first 32-byte reads fell seven scans behind by scan
35. Page-bounded reads of up to 64 bytes kept the maximum lag to
four scans during idle and three during gestures. Reject missing
or stale slots and check each screen peak, strongest-point centroid
and Home flag against the recorded differences.

1. Reproduce the controller's ordinary recovery independently from the
   141 readings per scan. Replay [distant recovery](#86-exclude-the-area-around-a-contact)
   on those same readings.
2. Use the strongest calibration offset across both banks and its
   eight neighbors to locate the center hold and first return after
   a retap cue against the untouched reference. Count a retap scan
   when the strongest point falls in that region. Check all local
   peaks for activity outside it, even when the center wins. A scan
   can count toward both totals. Also count screen activity between
   lift and the retap or after the retap as outside. Track Home
   separately and flag interruptions or extra reports during the hold.
3. Repeat distant recovery with only the four rows selected from the
   last 16 placement reports, Home and a proxy for the bottom reports.
   Compare the decision scan, every correction amount and screen
   and Home activity on every scan. This checks detection before
   finger tracking.

## 91. Test distant recovery on the controller

Start with the [offline results](../../FINDINGS.md#91-does-the-sparc-implementation-match-distant-recovery).
The second command needs LLVM and `qemu-system-sparc` on your path.

```sh
python3 -m unittest tests.test_distant_probe
python3 -m tools.distant_sim
```

The simulator runs two SPARC programs. The fixed variant reads 14 grids
from a table and repeats the last one through expiry. The live variant
gets each recorded difference added to a constant seed in the simulated
buffers after calibration. Temporary code advances the index and latches
the GPIO pulse. This checks the report logic without measuring time or
reproducing analog settling.

For the hardware check, follow the [reader setup](../reader.md), rebuild
with `./build.sh` and leave the display and bezel untouched. These RAM
tests use the same two programs. Wait for the reader to reboot between
commands.

```sh
python run.py a4lite captures/distant-replay-a4lite.log --held-start distant-replay
python run.py a4lite captures/distant-idle-a4lite.log --held-start distant-idle
```

1. Check all eight fixed cases. The recorder compares each of the
   14 grids per start to the selected inputs. The first case keeps
   scans 188, 194, 383–390 and 629–632 from Lite round 6, shortening
   the gaps around release and retap.
2. Require two clean idle starts through scan 1041. Each timed read
   waits for the next scan to complete the poll count. A positive
   count indicates spare time waiting for the next index change.
   The recorder rejects missing or stale slots and checks the
   strongest point, Home, decisions and correction trace against
   Python using all channels.
3. Run the [same six rounds](#90-record-the-full-grid-through-lift)
   as experiment 90. Compare the live distant rule with ordinary
   recovery replayed on the same readings. Check all bottom contacts,
   retaps, releases and any unexpected screen or Home activity.

```sh
python run.py a4lite captures/distant-lifts-a4lite.log --held-start distant-lifts
python3 -m lab.grid_recovery --distant captures/distant-lifts-a4lite.log
```

The hardware logs check the strongest screen point before tracking.
Use the simulator for the complete two-finger reports and GPIO decisions.

## 92. Move one reading before lift

Reproduce the [results](../../FINDINGS.md#92-can-a-nearby-contact-prevent-recovery)
offline with the first two commands. The last command also runs the
experimental SPARC program and needs LLVM and `qemu-system-sparc`.

```sh
python3 -m lab.nearby
python3 -m unittest tests.test_nearby
python3 -m tools.distant_sim --sweep
```

1. Use the original untouched reference to locate the center lift
   and retap in Lite rounds 2, 3 and 6 from [experiment 90](#90-record-the-full-grid-through-lift).
   Freeze these intervals before changing any readings.
2. On the last held scan (381, 390 or 383 respectively), replace
   one signed difference with 179 or 180. Try all 140 screen cells
   and Home independently. Leave every other sample unchanged.
3. Compare the decision scan, final shifts and number of peaks on
   each retap scan with the unmodified distant replay. Count peaks
   within one cell of the original center, including diagonals.
   Track other screen reports and all Home reports from lift through
   scan 1041. The injected contact occurs before that interval.
4. For each case, verify the full report, peak, recovery state and
   GPIO decision on every scan and all final shifts with the
   [simulator](#91-test-distant-recovery-on-the-controller).

For a follow-up on hardware, record a small movement of the held
finger just before lift. Check which electrodes reach 180 and whether
a subsequent tap on the original spot still registers. Keep the
standard bottom-tap test separate so the results remain comparable.

## 93. Check distant recovery on the Lite

Replay the [hardware results](../../FINDINGS.md#93-can-the-lite-keep-up-with-distant-recovery)
without a reader.

```sh
python3 -m lab.held examples/distant-replay-a4lite.log.gz
python3 -m lab.held examples/distant-idle-a4lite.log.gz
python3 -m unittest tests.test_distant_probe
```

To repeat on a Lite, follow the [RAM test instructions](#91-test-distant-recovery-on-the-controller)
through step 2. Keep the screen and bezel clear for both commands.

1. The fixed program substitutes 14 grids per case after calibration.
   Check the input, strongest screen point, Home flag, recovery state
   and correction trace against Python. In the first case look for
   bottom points on scans 17–18 and center points on scans 27–29.
2. The live program reads the panel. Each trial starts with a fresh
   32-scan reference, then a separate startup covering scans 17–1041.
   Require no contacts or baseline corrections through expiry.
3. Require consecutive scans and a positive wait count for every grid.
   The controller counts loop iterations until the sensor index
   changes. Compare the minimum within each run. The count depends
   on the loop and cannot be read directly as a duration.

These recordings cover the strongest point before tracking. Full
two-finger reports and interrupt decisions were checked in simulation.

## 94. Repeat the bottom tap with live recovery

Replay the [Lite results](../../FINDINGS.md#94-does-the-lite-recover-real-retaps-after-a-bottom-tap).
Only the last command needs LLVM and `qemu-system-sparc`.

```sh
python3 -m lab.held examples/distant-lifts-idle-a4lite.log.gz
python3 -m lab.grid_recovery --distant examples/distant-lifts-a4lite.log.gz
python3 -m unittest tests.test_grid_recovery
python3 -m tools.distant_sim
```

For a fresh recording, follow the [reader setup](../reader.md) and
rebuild with `./build.sh`. Lay the Lite flat. Keep the display and bezel
clear for both idle trials and wait for the reader to reboot.

```sh
python run.py a4lite captures/distant-lifts-idle-a4lite.log --held-start distant-idle
python run.py a4lite captures/distant-lifts-a4lite.log --held-start distant-lifts
python3 -m lab.grid_recovery --distant captures/distant-lifts-a4lite.log
```

1. Repeat [experiment 90](#90-record-the-full-grid-through-lift) with
   the live distant recovery program. Keep holding the center while
   tapping about 1 cm above the bottom of the visible display with the
   other hand. Lift on cue. Retap the original spot only when prompted
   in rounds 2, 3 and 6.
2. Compare the recorded bottom points with all local peaks against
   the untouched reference. Check for other screen points before lift
   (`other_hold_scans`). Keep flagged rounds and check whether the two
   rules agree before any correction takes effect.
3. Read each pair as ordinary replay first and live distant recovery
   second. Compare `detected` with the reference retap length (`tap`).
   Check `outside` and `home` separately. Require continuous scans and
   positive wait counts through scan 1041.
4. Replay both sets of six held starts in QEMU to check finger IDs,
   reports, interrupt decisions and final corrections against Python.

## 95. Subtract the screen median during recovery

Reproduce the [comparison](../../FINDINGS.md#95-can-median-subtraction-suppress-extra-reports-during-a-hold)
offline.

```sh
python3 -m lab.held_noise
python3 -m unittest tests.test_held_noise
```

1. Use the original untouched references from experiments 90 and 94 to
   locate the first lift and the cued center retap. Freeze these windows
   and the 16 placement scans before each reset. Compare the unfiltered
   bottom reports with all local peaks against the reference.
2. Replay distant recovery from scratch for each variant. Take the
   median of the 140 original screen differences, scale it, round once
   to the nearest integer (ties to even) and subtract it from each
   screen cell. Leave Home alone. Apply previously committed baseline
   shifts to score this scan. New shifts first affect the next scan.
3. Use the adjusted readings for both detection and recovery, except
   in `reports`, where recovery still uses the original differences.
   Check the raw replay against the recorded screen peak and Home flag
   in experiment 94. The original recording in experiment 90 used
   ordinary recovery, so its distant results are projections.
4. Count bottom and other peaks separately during the hold. Count each
   uninterrupted sequence of other reports as one run. After lift,
   require the strongest retap peak to lie on the original electrode
   or a neighbor. Count any remote peak separately, even during a tap.
5. Check both references and idle trials from experiments 90, 93 and
   94. Recheck the two earlier Lite logs from [experiment 39](peaks.md#39-measure-the-idle-cycle)
   for screen threshold crossings. Keep the recorded scan times fixed
   even if a different filter would delay a placement cue.

## 96. Vary one held finger before lift

Replay the [Lite results](../../FINDINGS.md#96-can-a-firmer-hold-or-small-slide-hide-the-next-tap)
offline. Only the last command needs LLVM and `qemu-system-sparc`.

```sh
python3 -m lab.held examples/distant-movement-idle-a4lite.log.gz
python3 -m lab.held_movement
python3 -m unittest tests.test_held_movement
python3 -m tools.distant_sim
```

For a new run, follow the [reader setup](../reader.md) and rebuild
with `./build.sh`. Lay the Lite flat. Leave it clear for both idle
trials and wait for the reboot between commands.

```sh
python run.py a4lite captures/movement-idle.log --held-start distant-idle
python run.py a4lite captures/movement.log --held-start distant-movement
python3 -m lab.held_movement captures/movement.log
```

Use one finger. Start each round with a normal center hold and follow
the next cue once. Maintain that position and pressure until **Lift**.
At **Tap center**, tap the original spot once and lift.

| Rounds | Action after the hold starts |
|---|---|
| 1 and 6 | Stay still. |
| 2 and 5 | Press a little more firmly without deliberately sliding. |
| 3 and 4 | Slide down about 2 mm without lifting, then stop. |

Use the fresh untouched reference to locate the hold, lift and retap.
Compare the first 64 scans after calibration with the last 64 before
the lift cue. To allow for reaction time, also check a late window of
64 scans ending 16 scans before the observed lift. Use the late window
for the comparison in the findings. In a five-by-five patch around the center
electrode, subtract the screen median and 64 counts. Use the positive
remainder as the weight. Compare median centroid coordinates in units
of electrode spacing and the ratio of median total weights. These
measurements describe the signal. They cannot measure force or verify
the exact distance moved.

During each screen report before lift, check the eight physical
neighbors of the strongest cell for a drop of at least 180 counts
relative to the held baseline. Repeat on the earlier full-grid holds
and bottom taps. Score the retap against the untouched reference and
compare the live result with [pause replay](#85-pause-recovery-during-contact).

## 97. Check raw support for a restored retap

Reproduce the [results](../../FINDINGS.md#97-can-a-raw-neighbor-confirm-the-missed-retap)
without a reader.

```sh
python3 -m lab.guarded_retaps
python3 -m unittest tests.test_guarded_retaps
```

1. Replay ordinary and distant recovery alongside a third model.
   On screen activity this model restarts the quiet interval and
   excludes Home, leaving all screen cells eligible. Keep the
   original expiry, overflow and Home closure rules. Compute each
   report before applying any new corrections from that scan.
2. Keep ordinary detections. For additional reports after a press,
   require a corrected peak of at least 180 and raw support above
   64. Check the strongest corrected cell and its physical neighbors.
   In the stricter variant, only uncorrected neighbors qualify.
   Use only recorded cells in partial grids. Combine each check with
   distant recovery by accepting either result on each scan.
3. Use the untouched references to fix retap windows for the 18 Lite
   rounds in experiments 90, 94 and 96. Check the six no-retap rounds
   throughout. Repeat [experiment 88](#88-check-neighbors-after-distant-recovery)
   with the marked A4 pulse, the four earlier Lite bottom trials and
   the four marked lift controls. Check Home separately. Score screen
   presence only. Coordinates, finger IDs and interrupts remain untested.
4. Repeat the single-scan returns to zero on groups of one, two and
   three corrected electrodes after the follow-up opportunity. On
   experiment 96 round 2, independently perturb scan 407 before the
   retap at scans 618–622. Compare 64 and 65 on electrode 62 alone
   and on neighbor 66 with 62 at zero. The tests also cover the
   earlier centered rebound, nearby and distant drops, Home and the
   partial three-cell rebound.

## 98. Compare neighbor rises with waiting

Reproduce the [results](../../FINDINGS.md#98-can-simultaneous-rises-confirm-a-retap-on-its-first-scan)
without a reader.

```sh
python3 -m lab.retap_rises
python3 -m unittest tests.test_retap_rises
```

1. Reuse [experiment 97](#97-check-raw-support-for-a-restored-retap)'s
   trials and independent fallback. Keep ordinary reports immediately.
   For an extra report, use the strongest corrected peak from distant
   recovery if it detected contact, otherwise use the nearby correction.
2. Subtract the previous raw scan and remove the median screen change.
   Exclude Home and use only recorded neighbors. Require a rise of at
   least 64 at the peak and two physical neighbors. Compare requiring
   a third rise of at least 32 or 64. Retry on each candidate scan until
   accepted, then keep reporting while the fallback stays active.
   Separately compare requiring two consecutive fallback scans.
3. In experiment 96 round 2, set electrode 62 to zero and 66 to 65
   for scan 407 or scans 407–408. Separately add 52 at zero, then
   both 52 and 67 at zero on scan 407. To simulate a one-scan tap,
   keep the recorded history through scan 618 and replace the next
   sample with scan 617. Score screen presence only.
4. Repeat the single-scan returns to zero from experiment 97. Start
   each injection with its own unmodified history. Separate them by
   whether independent fallback reported the preceding scan. Count
   extra active scans, including any that would delay release.

## 99. Check retaps against the last clear scan

Reproduce the [results](../../FINDINGS.md#99-can-a-retap-end-on-time-after-a-rebound)
without a reader.

```sh
python3 -m lab.retap_release
python3 -m unittest tests.test_retap_release
```

1. Replay [experiment 98](#98-compare-neighbor-rises-with-waiting)
   with Three at onset. Preserve every ordinary report. For an extra
   report during contact, measure the rise at the current corrected
   peak and its neighbors relative to the last scan each rule reported
   clear. Keep that reference fixed until release. Remove the median
   screen change and exclude Home.
2. Compare unconditional continuation with requiring a rise of 64 or
   more at the peak and two neighbors. Three also requires a third
   neighbor to rise by at least 32. Strong requires 64 there. Check
   for splits, lost scans, activity after release and changes outside
   the tap. Include the shortened tap and simulated onset controls.
3. On the first clear scan after contact, repeat the returns to zero
   from experiment 98. Include four-cell groups and repeat each case
   for three consecutive scans. Replay the full history separately
   for each disturbance. Check that reports before and after it match
   the unmodified replay. Recheck the early triggers separately.
4. On Lite trial 3, scan 524, set 67, 72 and 77 to zero. Compare
   adding 0, 6 and 7 counts to electrode 62. Score screen presence
   only. Coordinates, finger IDs and host delivery remain untested.

## 100. Check Home and nearby contacts

Reproduce the [results](../../FINDINGS.md#100-can-home-or-a-nearby-contact-still-hide-a-retap)
without a reader. The command sweeps all 18 full-grid rounds.
The tests use selected rounds for faster regression checks.

```sh
python3 -m lab.retap_home
python3 -m unittest tests.test_retap_home
```

1. Run [experiment 99](#99-check-retaps-against-the-last-clear-scan)'s
   Three rule on the five Home and center starts from experiment 64.
   Compare Home with the controller flags and center activity with
   ordinary recovery on the same two rows. Use the untouched reference
   from the first lift onward to check both regions.
2. Fix the center, lift and retap window from the unmodified recordings
   in experiments 90, 94 and 96. Raise Home to 179 on the last held
   scan, then separately to 180 on the first retap scan. Verify that
   neither control changes the screen reports.
3. Raise one reading to at least 180 for the last one or three held
   scans. Test Home separately from the held center and each physical
   neighbor. Keep stronger readings intact. Check every Home flag,
   preserve ordinary screen detections on the same inputs and require
   unchanged screen activity outside the pulse and retap. Include the
   six rounds with no retap. Score screen presence only.
4. Where a one-scan pulse at center loses a tap, inspect each possible
   onset under the nearby correction. Record the strongest uncorrected
   neighbor and check simultaneous rises independently. A missing
   result means the corrected screen peak stayed below 180.

## 101. Remove the raw neighbor cutoff

Reproduce the [results](../../FINDINGS.md#101-can-simultaneous-rises-replace-the-raw-neighbor-cutoff)
without a reader. The command runs the full sweep. The tests focus
on the missed gestures and disturbance controls.

```sh
python3 -m lab.retap_rise_only
python3 -m unittest tests.test_retap_rise_only
```

1. Replay [experiment 100](#100-check-home-and-nearby-contacts)
   alongside a variant that omits the independent raw neighbor check
   for nearby corrections. Keep ordinary reports, give distant recovery
   priority and verify Home on every scan. Use each rule's own last
   clear scan for the three-neighbor test. Apply corrections only
   after scoring the current scan.
2. Repeat the one- and three-scan nearby pulses on all 18 Lite
   recordings. Keep the original retap windows. Check for losses,
   splits and changes outside the tap. Include the marked A4 pulse,
   earlier bottom and lift controls and all 97 historical starts.
3. Repeat the shortened tap and false presses from experiment 98
   and the release injections from experiment 99. Check the fourth
   reading at scan 524 with 0, 6 and 7 added counts.
4. For each recovered center placement, keep the one-scan pulse.
   Independently set groups of one to four corrected electrodes to
   zero on the second scan after the correction decision, then on
   the first scan after the reference tap. Use groups around a
   corrected peak that can reach 180 at raw zero. Replay the complete
   history each time and verify every other report stays unchanged.
   Distinguish a new press from a delayed release by the preceding
   screen report. Score screen presence only.

## 102. Require a rise on an uncorrected neighbor

Reproduce the [results](../../FINDINGS.md#102-can-a-rise-on-an-uncorrected-neighbor-reject-rebounds)
without a reader.

```sh
python3 -m lab.retap_neighbor_rise
python3 -m unittest tests.test_retap_neighbor_rise
```

1. Repeat [experiment 101](#101-remove-the-raw-neighbor-cutoff).
   Keep the 180-count peak threshold and the three-neighbor test
   for onset and continuation. For the nearby correction only, compare
   requiring a physical neighbor with zero correction to rise by at
   least 16, 24, 32 or 64. Use each rule's own last clear screen scan.
   Remove the median change and exclude Home and unrecorded cells.
2. Replay both pulse durations, the original starts, the marked A4
   pulse, the earlier release controls and the shortened tap. Repeat
   the 82 center injections from experiment 101 with full histories.
3. For the same three center placements, independently return 52, 57,
   62 and 67 to zero on every quiet scan after corrections are final.
   Score only the injected scan using the unchanged preceding history.
   Exclude the reference retap. The six four-cell cases above are
   included in this sweep.
4. Separately replay each full sequence with that rebound one or two
   scans before the tap. Compare the rise at the original onset with
   the rise on the injected scan. Count reports during the original
   tap window even if the rebound was rejected.

## 103. Retain the previous clear scan

Reproduce the [results](../../FINDINGS.md#103-can-the-previous-clear-scan-save-the-next-tap)
without a reader.

```sh
python3 -m lab.retap_reference
python3 -m unittest tests.test_retap_reference
```

1. Compare [experiment 102](#102-require-a-rise-on-an-uncorrected-neighbor)
   at 24 counts with a one-scan exception. After a nearby onset passes
   the three-neighbor rise test but fails the independent rise check,
   report clear and retain the prior reference for one more decision.
   Allow this only from clear and only once. An accepted contact keeps
   its reference through the press. A release replaces it immediately.
2. Use the same three center placements. Return all four corrected
   electrodes to zero for one, two or three scans ending immediately
   before the tap. Also try one disturbance with a clear scan between
   it and the tap. Count early and in-window activity separately.
   Repeat with just the first tap sample followed by the unmodified
   pre-tap reading to simulate immediate release.
3. Sweep every possible one- to three-scan disturbance wholly within
   a quiet interval after corrections settle. Start each window with
   a copy of the unmodified state. Carry decisions forward within that
   window only. Check the pre-tap windows against full replays.
4. Repeat the full-grid and marked retaps, both nearby pulse durations,
   bottom and lift controls, historical starts, early triggers and
   delayed releases. Score screen presence only and check that Home
   decisions stay unchanged.

## 104. Pause screen recovery during Home

Reproduce the [results](../../FINDINGS.md#104-can-screen-recovery-resume-after-home)
without a reader.

```sh
python3 -m lab.home_pause
python3 -m unittest tests.test_home_pause
```

1. Keep the [previous clear reference](#103-retain-the-previous-clear-scan)
   in both runs. Compare closing recovery on Home with discarding
   partial history and waiting for five new quiet scans. Keep the
   1,024-scan deadline and any committed correction. After any report
   exclude Home from correction. Apply the usual screen exclusions
   even when Home is down.
2. Compare all historical starts and check the recorded Home flags
   and center rows in the [overlap trials](#100-check-home-and-nearby-contacts).
3. On each of the 18 full-grid Lite starts, raise Home to 180 for
   one or three scans ending just before lift. Repeat with the held
   screen electrode raised too. Check a single scan at 179 and a
   Home press at retap onset as controls. Also hold Home from one
   scan before lift until four, five or six scans before the retap.
   Check Home on every scan, reject split taps and flag unexpected
   activity outside the retap.
4. Use rounds 90/6, 94/3 and 96/6. After a one-scan Home pulse with
   or without the center pulse, set channels 57, 62 and 67 to zero
   for the scan immediately before the tap. Repeat including 52.
   Count early reports separately from active scans inside the tap.

## 105. Check a neighbor after Home

Reproduce the [results](../../FINDINGS.md#105-can-a-neighbor-reject-rebounds-after-home)
without a reader.

```sh
python3 -m lab.home_neighbor
python3 -m unittest tests.test_home_neighbor
```

1. Run the [Home pause trials](#104-pause-screen-recovery-during-home).
   Mark a pause only if Home is active while all raw screen readings
   are below threshold and distant recovery is still open. Keep the
   original deadline, Home reports and screen exclusions.
2. Compare pausing alone with requiring a [24-count rise](#102-require-a-rise-on-an-uncorrected-neighbor)
   on an uncorrected neighbor for extra distant reports. Check every
   scan or only when the previous report was clear. Both versions
   keep the usual nearby checks and the [one-scan reference](#103-retain-the-previous-clear-scan).
   Count tap scans separately so an early release is visible.
3. Use experiment 90 round 6, experiment 94 round 3 and experiment
   96 round 6. Add a single Home pulse just before lift. Once the
   corrections settle, use a separate copy of the state at each
   quiet scan. Return channels 52, 57, 62 and 67 to zero on that
   scan only. Count reports before and after the reference tap.
4. Replay the full histories with returns lasting one or three scans
   immediately after the tap. Separately return all four cells or
   each group of three to zero one scan before the tap. Repeat the
   pre-tap cases with a center pulse simultaneous with Home.

## 106. Retain the reference after a partial rise

Reproduce the [results](../../FINDINGS.md#106-can-a-partial-rise-preserve-the-next-tap)
without a reader.

```sh
python3 -m lab.partial_rise
python3 -m unittest tests.test_partial_rise
```

1. Start with the [every-scan check](#105-check-a-neighbor-after-home).
   On a proposed extra report, try retaining the previous clear scan
   when the peak and two neighbors rise at least 64 counts but the
   third neighbor rises less than 32. Keep the 24-count independent
   neighbor check and all acceptance thresholds. Defer replacing the
   reference only from clear and only once. Never defer a release.
2. Repeat the original starts and Home pulse timings. Use the same
   three full-grid Lite retaps as experiment 105. After a one-scan
   Home pulse just before lift, wait for corrections to settle.
3. At each quiet position before and after the tap, copy both histories.
   Return channels 52, 57, 62 and 67 or any three of them to zero for
   one to three scans. Keep the same channels throughout each run.
   Stop at the tap boundary or the end of the recording.
4. Count windows with activity separately from reports inside the
   reference tap. For windows ending immediately before the tap, follow
   both histories through release. Cross-check single returns against
   full replays with Home alone and with simultaneous center contact.
5. Pair every pre-tap duration and electrode group with a three-scan
   return on the same cells starting at release. Replay each recording
   from startup and keep the reference through the tap. Check the
   pre-tap and tap counts against the isolated sweep, then record every
   active scan after the reference tap.

## 107. Check lifts without a retap

Reproduce the [results](../../FINDINGS.md#107-can-recovery-report-a-touch-when-no-retap-follows)
without a reader.

```sh
python3 -m lab.no_retap
python3 -m unittest tests.test_no_retap
```

1. Select the six full-grid Lite trials without a center retap.
   Count recorded reports from the first clear reference scan through
   the end. Replay both [experiment 106](#106-retain-the-reference-after-a-partial-rise)
   rules on the original samples and with Home raised to 180 on the
   last held scan. Count screen reports before altering any electrodes
   on the screen.
2. Resolve the corrections for each run. Use distant recovery first
   and keep nearby-only trials separate. Skip the injection sweep
   if neither path corrected any cells. Wait through the follow-up
   scan and check that the preceding sample supplies a clear reference.
3. At each remaining position, return every nonempty subset of the
   corrected electrodes to zero for one, two or three scans where they
   fit. Start each window independently and carry the reference through
   the disturbed scans. Count each window once if any report occurred.
4. Replay each recording from startup twice more. Disturb all corrected
   cells in the first complete three-scan window, then in the last
   window on the second run. Check counts and look for reports outside
   each window. For active groups measure the strongest rise on an
   uncorrected neighbor at onset.

## 108. Check distant recovery without Home

Reproduce the [results](../../FINDINGS.md#108-can-distant-recovery-require-an-uncorrected-neighbor)
without a reader.

```sh
python3 -m lab.distant_neighbor
python3 -m unittest tests.test_distant_neighbor
```

1. Compare the previous rule with minimum rises of 24 and 15 counts on
   one uncorrected neighbor. Apply this only to extra distant reports.
   Leave ordinary reports alone and keep the 24-count check for nearby
   recovery and Home. Run each setting with the every-scan reference
   first and partial-rise retention second. Each has its own history.
2. Compare original starts, Lite full-grid retaps, marked A4 retaps,
   lift and bottom controls. Repeat the marked taps with an extra
   bottom electrode at threshold on the first scan. Check for changes
   outside each tap and split reports inside it.
3. Repeat the [no-retap sweep](#107-check-lifts-without-a-retap)
   without Home. Check the first and last complete three-scan windows
   against full replays. Also try 14 and 16 on the four-cell return in
   experiment 94 round 5 and on marked A4 trial 5 with the bottom pulse.
4. Repeat the [paired disturbances](#106-retain-the-reference-after-a-partial-rise)
   with and without Home. Separate trials where ordinary recovery had
   already corrected the screen. Count early, in-window and late
   reports separately, then count taps with neither early nor late
   activity.

## 109. Measure recorded rebounds

Reproduce the [results](../../FINDINGS.md#109-do-real-readings-resemble-the-simulated-rebounds)
without a reader.

```sh
python3 -m lab.rebound_margins
python3 -m unittest tests.test_rebound_margins
```

1. Use all 18 full-grid Lite trials from experiments 90, 94 and 96.
   On the marked A4 use the 14 four-row retap trials and both
   [lift controls](#83-hold-and-lift-without-retapping). Keep earlier
   edge reports separate. Stop 24 scans after the marked retaps to
   exclude the later gentle hold. Use the recorded readings throughout.
2. Label the center lift and tap using the untouched reference.
   Keep the three scans before and after each tap separate from the
   remaining quiet scans. Keep trials without retaps separate as well.
3. Replay both correction paths. Measure each scan before applying
   decisions from that scan. Check that the nearby path contains
   every distant correction at the same value. Use this wider set
   once, including corrections absent from the installed program.
   Skip scans without an active correction when measuring peaks.
4. Require all physical neighbors to be visible. Form groups of three
   and four corrected screen electrodes. If their raw differences
   returned to zero, the largest correction must reach 180 and the
   others must neighbor its electrode. Break ties by channel number.
5. For each group take the largest absolute raw difference from the
   held baseline. Keep the smallest such distance. Separately compare
   with each of the prior three scans since lift. Subtract the median
   change across the recorded screen channels, excluding Home. Keep
   the largest minimum rise within a group over a common interval.

## 110. Recheck the four-scan gap

Reproduce the [results](../../FINDINGS.md#110-can-four-stable-scans-recover-both-centered-taps)
without a reader.

```sh
python3 -m lab.four_scan_rise
python3 -m unittest tests.test_four_scan_rise
```

1. Run ordinary five-scan recovery throughout. In parallel, freeze
   [experiment 81’s first four-scan proposal](#81-isolate-the-four-scan-gap)
   and the screen readings at that decision. Require at least two
   proposed screen corrections. Exclude Home from the rise checks.
2. Start only on the very next scan. Stop on a skipped scan, a failed
   check, an ordinary screen report or the end of the 1,024-scan
   window. Never write the temporary corrections back.
3. Require a corrected peak of at least 180. Subtract the median
   screen change since the frozen scan. Require rises of at least 64
   on the peak and two physical neighbors, and 32 on a third. At least
   one uncorrected neighbor must rise by 24. Repeat on each scan
   against the same frozen readings.
4. For the second version, take the highest reading among uncorrected
   neighbors rising by at least 24. Subtract the current median of
   uncorrected screen channels. Require 116 (180 minus 64) on the
   first report and 64 on each continuation.
5. Compare the 97 starts, 18 full-grid Lite recordings and 16 marked
   lift controls separately. Repeat the [paired disturbances](#106-retain-the-reference-after-a-partial-rise)
   with and without Home. Check the complete projections for equality.
6. Repeat the shortened gaps and injections from experiment 81.
   In centered trial 8 also raise channel 52 by five at onset, then
   separately replace the tap with the +194 and +195 disturbances.
   Pad the prefix with quiet scans to test the deadline.

## 111. Shorten Lite retap gaps

Reproduce the [results](../../FINDINGS.md#111-does-the-four-scan-rule-transfer-to-lite-taps)
without a reader.

```sh
python3 -m lab.four_scan_lite
python3 -m unittest tests.test_four_scan_lite
```

1. Use all twelve retaps from [90](../../examples/grid-lifts-a4lite.log.gz),
   [94](../../examples/distant-lifts-a4lite.log.gz) and
   [96](../../examples/distant-movement-a4lite.log.gz). Locate lift and
   retap from the untouched reference. Replay the original timing first.
2. Starting at lift, find the earliest four consecutive clear scans
   that produce a temporary correction on their own and leave an even
   number of scans to remove. Delete only those intervening pairs.
   Renumber scans and keep every raw reading from tap through release.
3. Replay the shortened trace with all earlier history intact. Then
   replay it starting with only the four selected scans before the tap.
   In both cases use the [unchanged rules from 110](#110-recheck-the-four-scan-gap).
   A delay of zero means the tap starts on the only eligible scan.
   A positive delay means the opportunity passed. `None` in the delay
   column indicates recovery closed before lift.
4. Repeat each replay on the same timeline using the four rows selected
   from the last 16 placement points plus Home. Recalculate corrections
   and neighbor evidence using only those readings.
5. Compare the three tap traces (`x` for a report and `.` for a miss).
   Count activity from lift to tap and after the reference release
   separately. The onset level is the strongest qualifying neighbor
   above background for an immediate opportunity.

## 112. Pair center retaps on the marked A4

Repeat [experiment 87](#87-pair-center-retaps-with-a-second-contact)
on the marked A4 with the same order, timing and matching criteria.
Reproduce the [results](../../FINDINGS.md#112-can-a-bottom-tap-also-interrupt-recovery-on-the-marked-a4)
without a reader.

```sh
python3 -m lab.held examples/second-contact-idle-a4.log.gz
python3 -m lab.second_contact examples/second-contact-a4.log.gz
python3 -m unittest tests.test_second_contact
```

For each matched pair compare the control, the trial with a bottom
tap and the distance replay. In trials 2 and 3 omit only the bottom
reports and replay ordinary recovery. Compare the correction tables
and every tap peak. For the remaining misses check the strongest
return electrode against the applied corrections. In trials 6 and 8
check every five-scan window from lift to just before the retap for
electrodes eligible to correct.

## 113. Check second-lowest calibration on the Lite

Replay the [Lite results](../../FINDINGS.md#113-does-second-lowest-calibration-work-on-the-a4-lite)
without a reader.

```sh
python3 -m lab.starts examples/starts-second-idle-a4lite.log.gz
python3 -m lab.held examples/second-idle-a4lite.log.gz
python3 -m lab.first_taps examples/first-taps-second-touch-a4lite.log.gz
python3 -m lab.starts examples/starts-second-home-a4lite.log.gz
python3 -m lab.starts examples/starts-second-center-a4lite.log.gz
python3 -m lab.held examples/second-retaps-a4lite.log.gz
```

For a live repeat, use the [reader setup](../reader.md) and substitute
`a4lite` for `a4` in the commands and capture names in
[62](#62-test-second-lowest-calibration-with-real-touches) and
[63](#63-retap-after-second-lowest-calibration). Run both idle checks
first. Let the reader reboot between runs.

1. Follow the first and edge tap cues twice. Tap inside the visible
   panel for the bottom target.
2. For Home use the unmarked spot halfway down the bottom bezel,
   centered horizontally. Hold it through reset. Follow the lift
   and overlap cues. Repeat with screen center held through reset.
3. Run six quick retaps and four longer holds as in experiment 63.
   Compare each retap with the untouched reference. Inspect the
   16 scans before each reset separately for missed or split holds.

## 114. Compare recovery combinations

Run the [comparison](../../FINDINGS.md#114-which-recovery-rules-work-together)
offline from the repository root.

```sh
python3 -m lab.combined_recovery
python3 -m unittest tests.test_combined_recovery
```

Each rule runs on the same samples. Combine decisions only when
reporting a screen point. Keep correction histories independent and
check that ordinary reports and Home survive. This measures possible
coverage before tracking, without modeling feedback between rules.

| Rule | Decision |
|---|---|
| Five | Ordinary five stable scans. |
| Distance | Resume away from earlier screen contacts as in 86. Home closes recovery. |
| Guard | Test distant then nearby corrections, allowing a Home pause. Require simultaneous rises and a 24-count rise on an uncorrected neighbor. Retain the clear reference once if only the neighbor check fails. |
| Partial | Also retain it once if the peak and two neighbors rise but the third falls short. |
| Lower | Use 15 instead of 24 for distant corrections without a Home pause. Otherwise use Partial. |
| Level | Add the temporary four-scan correction from 110 to Partial with the 116/64 level check. |
| Rise | As Level, dropping the 116/64 check. |
| Settle | Add the sustained pair check from 71 to Level. Cap temporary reports at the original 1,024-scan deadline. |

Read missed, short (one incomplete run), split and full as mutually
exclusive. The scans column counts all active samples inside the reference.
Clean requires one run and zero early or late reports. A short tap
can be clean. Score setup holds separately on their final 16 scans.

- History uses the 91 reference taps from 110, checking from startup
  through 24 scans after each tap. One start has no reference retap.
  Score Lite 113 through the start of the next hold or the recording end.
- For the matched pairs in 87 and 112, restore the measured bottom
  peaks on a distant electrode outside the center rows. Check ordinary
  reports against the recorder. Count early reports only from lift.
  Grid uses all recorded electrodes at the original timing.
- Short and Isolated use 111's bank-matched gaps with and without
  earlier history. Bottom pulse adds a single startup contact.
  Paired changes samples before and after a tap with and without
  a Home pulse. The final rows count false scans in selected quiet
  intervals from 71, 110 and 107.

## 115. Test a rise below threshold

Run the [comparison](../../FINDINGS.md#115-can-a-rise-below-threshold-recover-the-marked-retap)
offline with the same recordings and scoring as [114](#114-compare-recovery-combinations).

```sh
python3 -m lab.below_threshold
python3 -m unittest tests.test_below_threshold
```

Keep every Guard report. When Guard rejects a new crossing after
two consecutive scans without a screen report or proposal, try
the older reading as the reference. Require Guard's rise and
neighbor checks against it on every added scan. Stop on a gap,
a failed check, an ordinary or Guard report, loss of the proposal
or the end of the original 1,024-scan window.

- Retry uses that older reference directly.
- Onset also checks the preceding scan. With the current corrections
  the same electrode must have peaked at 116–179. Require the usual
  simultaneous rises and an uncorrected neighbor rising at least 24.
- Continuing requires the same neighbor to rise at least 24 again
  as the peak crosses 180. Two requires two such neighbors.

The change count compares every scan with Guard before the new
simulations. For the final rows use the first settled window of
Lite 94/5, with and without Home just before lift. Set 62, 67, 72
and 77 to the same raw level for a corrected maximum of 152 once
and 196 three times. Add the listed offsets to electrode 57 alone
or to both 57 and 52. The later offset applies to each of the last
three scans. Check the rest of the interval after lift for reports.

## 116. Record gentle retaps on the marked A4

Replay the [results](../../FINDINGS.md#116-does-the-older-reference-help-on-fresh-a4-retaps)
using the fixed rules from [115](#115-test-a-rise-below-threshold).
The last two columns separately compare Distance and Partial.

```sh
python3 -m lab.held examples/grid-onsets-idle-a4.log.gz
python3 -m lab.grid_onsets examples/grid-onsets-a4.log.gz
python3 -m unittest tests.test_grid_onsets
```

For a new run use the [reader setup](../reader.md) and `./build.sh`.
Lay the reader flat. Keep the screen and Home clear for both idle
windows and wait for reboot before starting the second command.

```sh
python run.py a4 captures/grid-onsets-idle-a4.log --held-start grid-idle
python run.py a4 captures/grid-onsets-a4.log --held-start grid-onsets
python3 -m lab.grid_onsets captures/grid-onsets-a4.log
```

1. At **Hold center** hold normally on the center of the screen.
   Keep that finger still through the next cue.
2. At **Tap bottom** use the other hand to tap 1 cm above the bottom
   of the visible display. At **Keep holding** make no second contact.
3. At **Lift** take both hands off. Only at **Tap center gently**
   tap the original spot once. Wait for the next round.

Pair rounds 1–2, 3–4 and 5–6. Require the held and returned peaks in
each pair to match or be physical neighbors. Rounds 7 and 8 end with
a lift alone, with and without a preceding bottom tap respectively.
Record all 141 channels through expiry. Use the untouched reference
to locate the tap independently of any controller report. Score
reports before, during and after it separately. Check whether a
rejected proposal actually followed a rise from 116–179.

## 117. Check neighbor support before retaining a partial rise

Run the [comparison](../../FINDINGS.md#117-can-an-uncorrected-neighbor-confirm-a-partial-rise)
offline. No reader or firmware build is needed.

```sh
python3 -m lab.partial_witness
python3 -m unittest tests.test_partial_witness
```

1. Start with [Guard and Partial](#114-compare-recovery-combinations).
   Change only the case where the corrected peak and two neighbors
   rise by at least 64 but the third rises by less than 32. Keep the
   clear reference for one more scan only if a physical neighbor with
   zero correction rose by at least 24 or 64. Subtract common movement
   first. Keep Guard's full checks on every published extra report.
2. Compare [the eight marked A4 rounds](#116-record-gentle-retaps-on-the-marked-a4),
   the complete 114 replay and the 115 ramps. Count gains and losses
   separately against Guard, including scans outside the tap windows.
   The count includes repeated simulations of the same recordings.
3. For the last four rows, use the first settled window of Lite
   94/5. For four scans set electrodes 62, 67 and 72 to the same raw
   value so the corrected peak on 67 is 202. Add 24 to electrode 57
   once and 64 on the next three scans. Repeat with only 62 and 67
   set, adding 82 to 57 throughout and moving the 24 then 64 change
   to 52. Run both cases with and without Home just before lift.
   Count false scans in the window and check the surrounding silence.

## 118. Test peak growth after a partial rise

Run the [comparison](../../FINDINGS.md#118-does-peak-growth-confirm-a-partial-rise)
offline using the stored A4 and Lite recordings.

```sh
python3 -m lab.partial_growth
python3 -m unittest tests.test_partial_growth
```

1. Start with [Witness24](#117-check-neighbor-support-before-retaining-a-partial-rise).
   When it retains a partial rise, save the maximum corrected screen
   value. On the next scan only, require an increase of at least 1
   or 64 counts for an extra report. Keep the original checks against
   the last clear scan. Ordinary contacts, retries after full rises
   and continued reports have no growth requirement.
2. Repeat the complete 114–116 comparison. Check marked A4 round 6
   and Lite 94/3 with electrodes (52, 62, 67) or (57, 62, 67) set
   to zero for one scan before the tap and three after it. Compare
   each with and without the Home pulse.
3. Repeat the four delayed-neighbor windows from 117. Keep the first
   corrected peak at 202. Add 0, 1, 63, 64 or 80 to electrode 67 on
   all three remaining scans. Count false reports and check silence
   from lift to the window and after it.

## 119. Test neighbor growth after a partial rise

Run the [comparison](../../FINDINGS.md#119-can-rising-neighbors-confirm-a-retap-when-the-peak-falls)
offline with the same recordings as [118](#118-test-peak-growth-after-a-partial-rise).

```sh
python3 -m lab.partial_neighbors
python3 -m unittest tests.test_partial_neighbors
```

1. Keep Witness24's last clear scan for the usual Guard checks.
   When it retains a partial rise, also save that scan's raw screen
   readings. Use them only for the next decision. Subtract the
   median change across the screen from each raw change. Count
   physical neighbors of the current corrected peak, excluding
   the peak itself and Home. Two24 and Three24 require at least
   two or three rises of 24 counts. Two64 requires two rises of 64.
   The peak itself may fall.
2. Repeat the 114–116 replay. Compare marked A4 round 6, both
   lift-only controls and the four disturbed versions of Lite 94/3.
   Count any losses against Guard across the complete histories.
3. Repeat all 20 delayed-neighbor windows from 118. For peak
   increases of 0 and 80, also add 40 to electrode 63 on scans
   two through four. In a separate run add 80 each to 63 and 73
   on those scans. Use both original electrode groups with and
   without Home. Check silence before and after each window.

## 120. Measure neighboring rises after real lifts

Run the [analysis](../../FINDINGS.md#120-how-often-do-neighbors-rise-together-after-real-lifts)
offline. Use the original full-grid captures without injected samples,
Home pulses or shortened gaps.

```sh
python3 -m lab.post_lift_neighbors
python3 -m unittest tests.test_post_lift_neighbors
```

1. Replay all 18 Lite starts from [90](../../examples/grid-lifts-a4lite.log.gz),
   [94](../../examples/distant-lifts-a4lite.log.gz) and
   [96](../../examples/distant-movement-a4lite.log.gz), plus the eight
   [marked A4 starts](../../examples/grid-onsets-a4.log.gz) from 116.
   Verify the recorded controller decisions. Locate the center lift
   and any retap using the untouched reference for each start.
2. Score from the first clear scan after the held finger lifts.
   Separate the first eight scans after each release and the eight
   immediately before a retap. This leaves a quiet interval before
   any retap and a separate tail after it. A lift-only trial has
   no approach window. The eight-scan margins are analysis choices.
3. Subtract the median of the 140 raw screen changes between
   consecutive scans. Find the second-largest change among physical
   neighbors of the original hold, then take the maximum of that
   statistic over all possible centers. Exclude Home. Count scans
   reaching 24 once per statistic, even if several centers qualify.
4. Replay Guard and [Two24](#119-test-neighbor-growth-after-a-partial-rise)
   from startup. Count proposed extra reports, decisions following
   a retained partial rise and actual screen reports separately.
   Print non-contact coincidences, retries and disagreements.

## 121. Repeat gentle retaps on the A4 Lite

Compare the [results](../../FINDINGS.md#121-do-gentle-lite-retaps-need-the-partial-retry)
with the marked reader. Use the same untouched references and
pair checks as [116](#116-record-gentle-retaps-on-the-marked-a4).
Keep Guard and [Two24](#119-test-neighbor-growth-after-a-partial-rise)
fixed before collecting the new data.

```sh
python3 -m lab.held examples/grid-onsets-idle-a4lite.log.gz
python3 -m lab.gentle_retaps examples/grid-onsets-a4lite.log.gz
python3 -m lab.gentle_retaps examples/grid-onsets-a4.log.gz
python3 -m unittest tests.test_gentle_retaps
```

For a new run follow the [reader setup](../reader.md) and build
with `./build.sh`. Keep the Lite flat and clear through both idle
windows. Wait for reboot, then follow the eight rounds in 116.
Tap the visible display above the bezel at **Tap bottom**.

```sh
python run.py a4lite captures/grid-onsets-idle-a4lite.log --held-start grid-idle
python run.py a4lite captures/grid-onsets-a4lite.log --held-start grid-onsets
python3 -m lab.gentle_retaps captures/grid-onsets-a4lite.log
```

The controller runs ordinary five-scan recovery. Replay Guard and
Two24 from startup, counting proposals and partial retries from the
first lift. Compare their screen reports scan by scan. Check for
missed, shortened, split, early and late reports against the
independent contact window. A proposal can pass immediately or be
rejected without triggering a retry. Check the last two rounds for
activity after lift alone.

## 122. Isolate the Guard correction paths

Run the [comparison](../../FINDINGS.md#122-does-guard-need-both-correction-paths)
offline. Keep the partial retry disabled throughout.

```sh
python3 -m lab.guard_paths
python3 -m unittest tests.test_guard_paths
```

1. Preserve ordinary five-scan reports. On every other scan expose
   both proposed corrections before selecting one. Guard takes the
   distant proposal when available, even if it subsequently fails
   the rise checks. Far uses only distant proposals. Near allows
   corrections on all screen electrodes after a pause. Both paths
   keep the same Home exclusion, deadline and overflow checks.
2. Give each variant its own last clear scan. Apply the same
   [Guard checks](#114-compare-recovery-combinations) to the selected
   proposal. Compare every screen decision with Guard, including
   scans outside the scoring windows. The totals include repeated
   simulations, so count measured retaps separately.
3. Repeat the matched gentle rounds from [116](#116-record-gentle-retaps-on-the-marked-a4)
   and [121](#121-repeat-gentle-retaps-on-the-a4-lite), the 114
   history, Home overlaps, lifts, paired disturbances and stress
   cases, the 115 ramps and the [119 windows](#119-test-neighbor-growth-after-a-partial-rise).
4. For every added report in the original full grids from 90, 94,
   96, 116 and 121, calculate the centroid using each selected
   correction and the untouched calibration. A missing position
   means that rule had no report on that scan. Exclude partial-grid
   recordings from this coordinate comparison.

## 123. Replay nearby recovery with one state

Run the [comparison](../../FINDINGS.md#123-can-one-recovery-state-reproduce-the-nearby-path)
offline. The model uses one correction history. Only the verifier
runs the previous rules alongside it.

```sh
python3 -m lab.single_recovery
python3 -m unittest tests.test_single_recovery
```

1. Start with ordinary five-scan recovery. On a screen or Home
   contact before a decision, clear the five-scan window and remember
   that recovery paused. Keep the original 1,024-scan deadline.
2. After a pause, exclude Home from new corrections. Count all
   eligible electrodes before excluding Home for the 12-entry cap.
   Initial overflow closes recovery. Follow-up overflow discards
   additions and preserves the initial group.
3. Keep ordinary reports and positions. After a pause only, check
   corrected proposals on raw-clear scans with the [nearby rule](#122-isolate-the-guard-correction-paths).
   Keep the partial retry disabled. Apply new corrections starting
   on the next scan. A corrected peak at threshold blocks additions
   on that one follow-up scan even if the rise checks hide it.
4. Repeat the experiment 122 sweep. Stop at the first difference
   in ordinary activity, screen presence, Home or full-grid centroid.
   Separately count how often applying resumed corrections to a
   visible ordinary contact would change its position. Repeat on
   the original full grids alone.
5. The tests compare correction state and shifts after every scan
   of the eight [fixed inputs](../../lab/distant_probe.py). They also
   cover expiry, Home exclusion, both overflow cases and a rejected
   proposal during the follow-up.

## 124. Check single recovery on the Lite

Replay the [hardware results](../../FINDINGS.md#124-can-the-controller-pause-and-resume-one-recovery-history)
or run the controller in QEMU with LLVM and `qemu-system-sparc`.

```sh
python3 -m lab.held examples/single-replay-a4lite.log.gz
python3 -m unittest tests.test_single_probe
python3 -m tools.distant_sim
```

For a new capture, follow the [reader setup](../reader.md), rebuild
with `./build.sh` and leave the Lite screen and bezel clear. The test
runs in RAM and reboots the reader when finished.

```sh
python run.py a4lite captures/single-replay-a4lite.log --held-start single-replay
```

1. Load the [probe](../../firmware/single_replay.s) and one of ten
   [input banks](../../lab/single_probe.py) per controller start.
   After 16 calibration scans the program substitutes 14 fixed grids
   and repeats the last. Record 14 scans per case and 1,025 for
   expiry. QEMU runs every case through scan 1041.
2. Compare each grid, state, ordinary screen peak and position, Home
   and correction trace against experiment 123. Check the initial
   group and the union before filtering Home. Keep a corrected peak
   for the follow-up veto even when publishing raw points.
3. Require positive wait counts and consecutive slots. Load the
   Python model before the first start. The first attempt loaded it
   during capture and reached scan 24 before reading scan 17, so the
   recorder rejected that run. The example contains the complete retry.
4. In QEMU check the two-contact report, IDs, interrupt decision and
   final shifts. Suppress every extra point until the rise checks
   are implemented, including the three center samples in Lite round 6.

## 125. Check the rise criteria on the controller

Replay the [Lite result](../../FINDINGS.md#125-can-the-controller-recover-a-retap-using-neighboring-rises)
and run the tests. The last two commands require LLVM and
`qemu-system-sparc`.

```sh
python3 -m lab.held examples/rise-replay-a4lite.log.gz
python3 -m unittest tests.test_rise_probe
python3 -m tools.distant_sim
python3 -m tools.distant_sim --rise-sweep
```

For hardware, follow the [reader setup](../reader.md), rebuild with
`./build.sh` and keep the screen and bezel clear. This runs in RAM
and resets the Lite afterward.

```sh
python run.py a4lite captures/rise-replay-a4lite.log --held-start rise-replay
```

1. Repeat the ten [single-history cases](#124-check-single-recovery-on-the-lite)
   and six [rise cases](../../lab/rise_probe.py). The bridge stores
   each distinct 64-byte I2C payload once. The tests reconstruct all
   24 banks, including the eight older distant-recovery cases.
2. After a pause, use raw weights for ordinary points. Only test a
   corrected proposal when the raw screen is clear. Find the highest
   corrected cell, breaking ties by lower channel. Measure raw changes
   from the last clear screen and subtract their screen-wide median.
   Exclude Home throughout.
3. Require rises of 64 at the peak and two physical neighbors, 32 at a
   third neighbor and 24 at an uncorrected neighbor. The [controller](../../firmware/rise.inc)
   computes the largest shared drift each test allows. Count changes
   at or below the bound. At exactly 70, compare the sum of the two
   middle changes with twice the bound to preserve half steps.
4. Keep the reference during a screen contact. If only the uncorrected
   neighbor fails after a clear scan, keep the reference for one more
   scan. The partial retry stays off. Verify release, both corners,
   simultaneous Home and a confirmed point blocking the follow-up.
5. Compare the strongest position, Home, recovery trace and poll
   counts on the Lite. QEMU checks both tracked points and the GPIO
   decision through scan 1041. The sweep moves a corrected peak of
   180 across the grid, changing its rise from 63 to 64.

## 126. Replay complete scans through contact tracking

Run the [tracking comparison](../../FINDINGS.md#126-can-a-recovered-tap-introduce-another-finger)
offline. The last command requires LLVM and `qemu-system-sparc`.

```sh
python3 -m lab.rise_tracking
python3 -m unittest tests.test_rise_tracking
python3 -m tools.distant_sim --full-grids
```

1. Use all 34 original full grids from [experiment 123](#123-replay-nearby-recovery-with-one-state).
   The [guarded program](../../firmware/rise.s) reads the sensor buffers.
   QEMU holds both buffers at 0xAAAA through 16 calibration scans,
   then adds the recorded differences to that seed for scans 17–1041.
   This preserves the original intervals and exercises subtraction
   after calibration. The fixed-input selector is absent.
2. Compare each 24-byte report with the [model](../../lab/rise_tracking.py),
   including both tracked coordinates and IDs, cancellation and Home.
   Check the peak, recovery state and GPIO decision, including the
   first clear scan after activity. Compare all 141 shifts after every
   scan. New shifts apply to the following scan.
3. Count uninterrupted screen contacts. Classify each containing
   additional samples by whether it restores a whole contact,
   extends one or joins separate ordinary contacts. For each restored
   sample, raise each shifted cell outside the strongest peak's 3×3
   neighborhood to 179 in a separate replay.
4. Separately inject Home on scan 17, then five scans at −384 on
   channels 0, 62, 67 and 139. On scan 23 compare the supported center
   with isolated corner spikes, alone and together. Return to the
   quiet grid through expiry. Check the pulse after cancellation too.

The simulator checks controller decisions. Physical interrupt delivery,
scan timing and the likelihood of these disturbances require hardware.

## 127. Compare support for weaker peaks

Run the [comparison](../../FINDINGS.md#127-how-should-we-check-weaker-peaks-on-recovered-scans)
offline. The [model](../../lab/peak_support.py) filters recovered points
before counting contacts and assigning IDs.

```sh
python3 -m lab.peak_support
python3 -m unittest tests.test_peak_support
```

1. Keep the [rise check](#125-check-the-rise-criteria-on-the-controller)
   on the strongest corrected peak. Compare keeping all peaks with
   keeping only that peak. For the other four rules require each
   weaker peak and two neighbors to rise by 64, a third neighbor by
   32. Use changes from the same clear reference after subtracting
   the screen median. Exclude Home.
2. Three stops there. Each also requires an uncorrected neighbor
   rising by 24. Separate adds a neighbor rising by 24 outside the
   strongest peak's neighborhood. Strict requires one cell to meet
   both conditions. Check *all* peaks so an unsupported runner-up
   cannot hide a supported third peak.
3. Compare the ordered points on all 34 [original recordings](#126-replay-complete-scans-through-contact-tracking).
   On each recovered scan, try every unshifted cell outside the
   winning 3×3 area. Substitute a clear reference of −384, a shift of
   +320 and a raw reading of −140. This brings that cell to 180.
   Recheck the leader, score the second point and discard the change
   before the next trial.
4. Verify ordinary tracking on the four recordings from the
   [ID tests](../../lab/ids.py). For each two-point sample separately,
   start with Home and five scans at −768 on every screen cell that
   reached 180 in that sample. Add the recorded shape to this grid
   for one scan and release. These synthetic starts place both peaks
   below the raw threshold and exercise recovery with 2–12 shifts.
5. Test the original corner spikes, fully corrected neighbors,
   shared support, a 23/24 boundary, simultaneous Home, strength
   changes, ambiguous IDs and a stronger unsupported peak. Check
   release pulses even when the contact assignment is cancelled.

## 128. Check secondary peaks in QEMU

Run this [offline comparison](../../FINDINGS.md#128-can-the-controller-reject-unsupported-second-fingers)
with LLVM and `qemu-system-sparc`. No reader or OEM image is needed.

```sh
python3 -m unittest tests.test_secondary_probe tests.test_peak_support
python3 -m tools.distant_sim --secondary
```

1. Run [secondary.s](../../firmware/secondary.s) with simulated scan
   buffers. Start each trial from reset, calibrate for 16 scans and
   stop at the last supplied grid. Compare every report, status word,
   GPIO decision and correction table with [Separate](../../lab/peak_support.py).
2. Replay the [controls](../../lab/secondary_probe.py), including a
   plateau where the first cell visited loses the raw-channel tie,
   a median of 0 versus 0.5 at the outside-support threshold, and
   twelve isolated peaks. Require three supported peaks to cancel.
   Rejecting a weaker peak must leave later candidates eligible.
3. Replay all 34 startup recordings and the four original gesture
   recordings. Then give each two-finger sample its own eight-scan
   masked trial as in [experiment 127](#127-compare-support-for-weaker-peaks).
   Keep the ordinary and simulated results separate.
4. To compare work on a short control, assemble `rise` and `secondary`
   separately with `tools.distant_sim.assemble`, setting `count` to the
   trial length. Read `poll`, `wait_index`, `rise_median` and `sim_done`
   from `llvm-nm sim.o`. For the instruction counts we used QEMU 11.2
   with `-accel tcg,one-insn-per-tb=on -d exec,nochain -D trace` and
   `-dfilter` from address zero through the instruction before
   `sim_done`. Count executed instructions from `poll` up to but
   excluding `wait_index` on scan 23 (scan 24 for twelve supported
   peaks with equal limits). Count visits to `rise_median` in the
   same interval. This excludes the simulator’s buffer and report
   copies. Physical scan timing remains open.

## 129. Time secondary peak checks

Replay the [Lite measurements](../../FINDINGS.md#129-can-we-measure-the-time-left-after-checking-secondary-peaks).
Only the last command needs LLVM and `qemu-system-sparc`.

```sh
python3 -m lab.held examples/secondary-replay-a4lite.log.gz
python3 -m lab.budget examples/budget-lite.log.gz
python3 -m unittest tests.test_secondary_timing tests.test_rise_probe
python3 -m tools.distant_sim --secondary-timing
```

For physical timing, follow the [reader setup](../reader.md). Keep the
screen and bezel clear. The bridge runs in RAM and resets the reader
after all eight trials.

```sh
./build.sh
python run.py a4lite captures/secondary-replay-a4lite.log --held-start secondary-replay
python -m lab.held captures/secondary-replay-a4lite.log
```

1. Run the [eight cases](../../lab/secondary_probe.py) from a fresh
   controller reset each time. Use Home and five clear scans to
   establish corrections. For the twelve-peak cases, start with a
   screen contact in place of Home. Repeat the test sequence on scans 23–28.
   Check release on scan 29 and silence on scan 30.
2. Compare the center, a supported pair, a pair behind an unsupported
   spike, a strength swap with Home, an ambiguous lift and three
   supported contacts. Then alternate one supported peak and twelve
   at equal limits. Finish with twelve decreasing limits that force
   a new median test at every peak.
3. Require consecutive scans, exact input grids, matching recovery,
   positions by ID, report headers and pulse decisions. Each slot
   must have a completed, nonzero wait. After each index change the
   controller stores the previous scan’s remaining countdown. The
   recorder subtracts it from 65,536 to count completed wait loops.
4. Compare the minimum wait on scans 23–28 to the [empty wait](../../FINDINGS.md#42-do-the-two-contact-calculations-fit-in-one-scan)
   of 18,644 polls. More polls mean more time left. Treat this ratio
   as an estimate. Resolve any stalled scans or timing failures
   before testing live gestures.

## 130. Check live two-finger recovery

Replay the [Lite measurements](../../FINDINGS.md#130-can-the-lite-keep-both-fingers-after-a-held-start).
The final command uses LLVM and QEMU.

```sh
python3 -m lab.held examples/secondary-idle-a4lite.log.gz
python3 -m lab.held examples/secondary-pairs-a4lite.log.gz
python3 -m unittest tests.test_live_pairs
python3 -m tools.distant_sim --secondary-live examples/secondary-idle-a4lite.log.gz examples/secondary-pairs-a4lite.log.gz
```

Follow the [reader setup](../reader.md) and build with `./build.sh`.
Keep the Lite flat and clear for both idle starts. Check for zero
contacts and pulses before starting the gestures. Each command runs
in RAM and resets the reader afterward.

```sh
python run.py a4lite captures/secondary-idle-a4lite.log --held-start secondary-idle
python run.py a4lite captures/secondary-pairs-a4lite.log --held-start secondary-pairs
```

1. Start each round clear. Follow the [prompts](../../lab/live_pairs.py).
   Rounds 1–2 use one finger at screen center. Rounds 3–6 use two fingers
   from one hand halfway down the screen at about 25% and 75% of its
   width. Hold through the calibration reset. It starts after 16 scans
   with the requested contact count.
2. At “Tap bottom” keep holding and tap once with the other hand about
   1 cm above the bottom of the visible display. Rounds 1 and 3 skip
   this tap. At “Lift all” clear the screen.
3. Return to the same spots when cued. For one finger, tap once, then
   hold when asked. For two, shift pressure slightly to the named side
   without lifting either finger. Lift the right finger first and keep
   the left down until its cue.
4. Compare both assigned positions, header and pulse decision to the
   model on every scan. Starting at the return cue (scan 401), add
   each bank’s baseline difference back to the samples to reconstruct
   the untouched reference. Count drops from two contacts to one only
   when both consecutive reference grids show two peaks. Separately
   count scans where one raw peak and two corrected candidates produced
   one point. Use the shifts in effect **before** processing that scan.
   Check the final release and the following quiet scan.

## 131. Compare mixed raw and corrected contacts

Replay the [Lite rounds](#130-check-live-two-finger-recovery) offline.
No reader or toolchain is needed.

```sh
python3 -m lab.mixed_peaks
python3 -m unittest tests.test_mixed_peaks tests.test_mixed_spikes
```

1. Replay each rule with its own tracking history. After a calibration
   pause, consider adding a point only when one raw contact has a valid
   ID and earlier scans supplied shifts and a clear reference. Require
   exactly one corrected peak within the raw peak’s 3×3 neighborhood.
   A candidate outside that neighborhood must be shifted and below 180
   in the raw grid.
2. Measure rises since the last clear scan after subtracting median
   drift. Apply [Separate](../../lab/peak_support.py) relative to the
   raw leader. Require rises of 64 at the candidate and two neighbors,
   and 32 at a third neighbor. At least one unshifted neighbor and one
   neighbor outside the raw leader’s neighborhood must rise by 24.
   Different electrodes can meet those two conditions.
3. [Independent](../../lab/mixed_peaks.py) also needs a neighbor rising
   by 64 outside the union of the raw and matched corrected neighborhoods.
   Disjoint excludes all overlap. Continue applies Independent only after
   a pair. Keep the raw report unless exactly one candidate qualifies.
   Give it the free ID only if prior tracking agrees. With no prior
   contact, the raw point keeps ID 1 even when it starts on the right.
4. Score returns and drops as in experiment 130. Check every changed
   scan against the original report, including subsequent lift and
   release. The untouched calibration is used only for scoring.
5. Challenge each spatial rule for one decision at a time. For each
   ordinary two-peak sample, keep either maximum visible and subtract
   768 from every other active screen cell. Apply a correction of 704
   there and check which peak returns.
6. On paused scans with one raw and one corrected peak, inject a single
   corrected peak of 180 outside the raw neighborhood (clear −384,
   raw −140, shift +320). Stay within 12 shifts. Repeat separately on
   the 738 ordinary one-peak samples with a synthetic zero reference
   and a second quiet shifted corner. Count admission of the injected
   cell before tracking. Each injection starts from the original sample.

See the [results and remaining miss](../../FINDINGS.md#131-can-we-recover-a-second-finger-beside-a-visible-one).

## 132. Replay fixed calibration errors through joins and lifts

Run the [trace comparison](../../lab/mixed_traces.py) offline.

```sh
python3 -m lab.mixed_traces
python3 -m unittest tests.test_mixed_traces
```

1. Take each uninterrupted active gesture from the four recordings
   in [experiment 131](#131-compare-mixed-raw-and-corrected-contacts).
   Include the single-finger portions before and after each pair.
   Also reconstruct all six experiment 96 trials using the untouched
   calibration for each bank. Trace names use zero-based sample indices
   for gestures and one-based round numbers for experiment 96.
2. Starting at the sixth pair sample (sixth active sample for a
   single-finger gesture), take the first 3×3 peak neighborhoods with
   at least two cells reaching 180 apiece. In separate trials subtract
   768 from those active cells around either peak for the entire trace.
   Also try subtracting the full sixth grid of each experiment 96 trial.
   Use one Home pulse to pause recovery, five clear samples with the
   same offset to learn shifts, then the trace and two clear samples.
3. Compare Current, Independent and Track. Track uses Independent’s
   evidence but assigns both points by least total squared movement
   when there is history. Keep the solo report on an ambiguous joint
   match. With no history the raw finger starts with ID 1.
4. Track the unmasked points separately. An ID switch means the same
   reported ID is closest to different reference fingers on adjacent
   samples. Count the delay to the first pair in recorded samples.
   A missed gesture is separate from a delayed join. For missed pairs
   with one raw peak, repeat the support check with the known clear
   grid before the gesture. This diagnostic never feeds the tracker.
5. For the three spikes from experiment 131, replay `local-touch`
   samples 548–710 with a fixed drop of 384 on channel 0 and one of
   57, 73 or 77. Compare to the same replay with that channel set to
   −140 on sample 549 only. Check the remaining reports through release.

See the [join, pressure and lift results](../../FINDINGS.md#132-which-finger-keeps-its-id-when-the-other-lands).

## 133. Compare clear readings for a second finger

Run the [offline comparison](../../lab/clear_reference.py) on the
[fixed masks](#132-replay-fixed-calibration-errors-through-joins-and-lifts)
and unmodified startup recordings.

```sh
python3 -m lab.clear_reference
python3 -m unittest tests.test_clear_reference tests.test_clear_history
```

1. Start with Track’s last clear screen reading. Give only the mixed
   pair check a separate copy. Use shifts already applied on this scan.
   Keep the copy while a contact is reported. On release or without
   shifts, resume using the ordinary reference.
2. On an unreported sample, Peak keeps the copy if the strongest
   corrected screen cell is shifted and reaches 180. Margin lowers
   this to 116 (180 minus the 64-count correction margin). Cluster
   also requires rises of 64 at the peak and two neighbors and 32
   at a third neighbor, relative to the copy after median drift removal.
   Brief allows Cluster to defer replacement for up to two consecutive
   missed samples. When a check fails, take the ordinary reference.
3. Replay each rule with independent ID history. Count drops only
   between consecutive two-peak reference samples. Check each added
   point against the earlier clean-reference diagnostic after replay.
   Verify the original point and ID, shifts, Home, cancellation and
   pulse decisions. On unmodified starts compare references whenever
   one raw peak is visible with shifts in effect.
4. Simulate a −384 drop on cells 62, 67, 72 and 77. Disturb one or
   all four to reach corrected levels 115, 116, 151, 180 or 320 for
   one, two, three or five samples. On the next sample, touch the
   corner and return either the same cells or all four to raw zero.
   Add 0, 23, 24 or 64 to unshifted cell 57. Count second points and
   check both the release pulse and subsequent silence.

See [the results](../../FINDINGS.md#133-can-an-earlier-clear-reading-recover-the-stationary-finger).

## 134. Follow a confirmed finger through weaker support

Run the [offline comparison](../../lab/pair_continuity.py) using the
[fixed calibration errors](#132-replay-fixed-calibration-errors-through-joins-and-lifts).

```sh
python3 -m lab.pair_continuity
python3 -m unittest tests.test_pair_continuity tests.test_continuity_history
```

1. Use [Cluster](#133-compare-clear-readings-for-a-second-finger) for
   every join. Only try continuation after a two-point report when
   exactly one raw point remains and the normal second-point check
   fails. Require exactly two corrected peaks and a unique match to
   the raw peak. Keep the rise checks at the other peak and three
   neighbors, including a strong neighbor outside both neighborhoods
   of the raw finger. Waive the unshifted-neighbor check.
2. Near requires the corrected centroid to stay within 32 units (half
   a sensor spacing) of the previous position for that ID. Joint
   assignment must preserve the raw point's ID. Broad also requires
   four neighbors rising by at least 64 since the clear reference.
   Stable instead limits the change since the previous sample to 64
   per cell across the current 3×3 patch. Both applies all checks.
3. Replay each rule with independent tracking history. Check each
   changed report against the original ID and position, cancellation,
   Home, shifts and pulse decision. Count pair losses only between
   consecutive two-peak reference samples.
4. Use the first pair in `motion-touch/342`. Remove the left half of
   the signal and keep the right finger down. On the six masked cells
   use either a flat offset of 768 or the individual values from the
   sixth pair sample. For three samples force each possible subset
   of the six cells to raw zero, including the empty subset. Check
   the remaining finger, then lift it and verify release and silence.
5. Repeat the 240 delayed-neighbor cases. In a second pass, clear
   cell 57 while retaining the corner touch and the disturbance for
   three more samples. Count false joins and extensions separately.
   On unmodified starts check Near, the least restrictive fallback.
   If it never accepts, the three stricter rules also leave every
   position and ID unchanged.

See the [continuity and lift results](../../FINDINGS.md#134-can-a-confirmed-finger-survive-a-loss-of-neighbor-support).

## 135. Transfer measured startup offsets

Run the [offline bank replay](../../lab/bank_replay.py) with the
[continuation rules](#134-follow-a-confirmed-finger-through-weaker-support).

```sh
python3 -m lab.bank_replay
python3 -m unittest tests.test_bank_replay tests.test_bank_lifts
```

1. Keep the first 384 recorded samples of each paused start from
   experiment 130 (rounds 2, 4, 5 and 6). This preserves the bottom
   tap, correction history and clear readings before the return cue.
2. For each of the six returns, add back its own held-start offset
   relative to the untouched reference, then subtract the destination
   offset for the same bank. Add the startup index and scan number.
   Odd sums select A and even sums select B. Check all four same-round
   reconstructions against the original grids before scoring the 20
   transfers separately.
3. Transfer the four older gesture logs onto each paused start.
   Preserve scan-number parity through gaps. Try both starting phases
   because those logs omit the startup index. Each stored sample drives
   one decision. Do not interpolate missing scans or interpret these
   replay counts as independent physical trials.
4. Compare Cluster, Both and Stable. Track unmodified gestures to
   identify joins, drops during a continuous pair, ID changes and
   releases. Count a drop only on a transition from two reports to
   fewer while both reference samples contain a pair. Check missed
   samples for a second corrected peak.
5. Apply the four full-rate two-finger returns to the three paused
   two-finger starts. Mirror each reference gesture horizontally
   before applying offsets to simulate the other lift order. Require
   a pair immediately before the first lift. For three samples set
   every shifted cell on the lifted half to −16, 0 or +16. Compare
   the complete report sequence against the same replay without
   that disturbance. Check the surviving ID and final silence.

See the [comparison and limits](../../FINDINGS.md#135-does-continuity-help-with-measured-startup-offsets).

## 136. Record close and wide holds

Replay the [full-rate comparison](../../lab/close_holds.py) offline.
The final command uses LLVM and QEMU.

```sh
python3 -m lab.close_holds
python3 -m unittest tests.test_close_holds
python3 -m tools.distant_sim --secondary-live examples/close-idle-a4lite.log.gz examples/close-pairs-a4lite.log.gz
```

Follow the [reader setup](../reader.md). Keep the Lite flat and clear
through both idle starts. Wait for the reboot between commands.

```sh
python run.py a4lite captures/close-idle-a4lite.log --held-start secondary-idle
python run.py a4lite captures/close-pairs-a4lite.log --held-start secondary-close
```

1. Follow the terminal prompts. At “Hold center” keep one fingertip on
   the middle of the screen through calibration. At “Tap bottom” leave
   it down and tap once with the other hand about 1 cm above the bottom
   of the visible screen. Clear the screen at “Lift all”.
2. Place both index fingers side by side at mid-height. For “Hold close”
   leave a small gap between them around the center. For “Hold wide”
   use the quarter and three-quarter marks. Lift only the named finger
   until the next “Lift all”. Repeat for four rounds.
3. Use the matching untouched bank to estimate both positions. Score
   from the return cue at scan 401. Compare live reports with Cluster,
   Both and Stable, including joins, drops, IDs and releases. Measure
   separation and the weaker peak on each reference pair.
4. Repeat the [bank transfer](#135-transfer-measured-startup-offsets)
   in both directions with the Both rule. Replay the new returns on
   experiment 130 round 2 and transfer the older `local-touch` log to
   each new startup with both bank phases. Count reports and corrected
   peaks reaching 180 during its gentle center hold (samples 93–211,
   zero-based). The older log has gaps between samples.

See the [results and limitations](../../FINDINGS.md#136-do-close-fingers-drop-out-at-full-scan-rate).

## 137. Trace gentle center returns

Replay the [single-finger comparison](../../lab/gentle_center.py).
The last command needs LLVM and QEMU and checks the original rule.

```sh
python3 -m lab.gentle_center
python3 -m unittest tests.test_gentle_center
python3 -m tools.distant_sim --gentle-center
```

Use the first 384 scans of each experiment 136 held start. Subtract
its measured bank offsets from the first 236 samples of `local-touch`
in both possible alignments. Score samples 93–211 (zero-based).
Repeat while skipping the reference update at 93, then at both 93
and 94. Keep the shifts, thresholds and other state updates intact.

### Full-rate follow-up on the Lite

Use the [reader setup](../reader.md) and keep the panel and bezel
clear for both idle starts. Wait for the reboot between commands.

```sh
python run.py a4lite captures/gentle-idle-a4lite.log --held-start secondary-idle
python run.py a4lite captures/gentle-center-a4lite.log --held-start secondary-gentle
python3 -m lab.gentle_center captures/gentle-center-a4lite.log
```

1. At “Hold center”, hold the center normally. At “Tap bottom”, keep
   holding and tap once with your other hand about 1 cm above the
   bottom of the visible display. Lift both hands at “Lift all”.
2. Return to the same spot with one fingertip. Use very light contact
   at “Hold gently” and ordinary pressure at “Hold normally”. Hold
   steady until “Lift all”. The order is gentle, normal, normal, gentle.
3. Compare the first untouched, raw and corrected threshold crossings
   with the first report. The trace gives the reference scan used,
   whether it was replaced, the peak rise, three largest neighbor
   rises and best unshifted neighbor rise. Check for extra reports
   and a single release pulse at the final lift.

See the [offline results](../../FINDINGS.md#137-why-does-the-gentle-center-hold-disappear-in-replay).

## 138. Replay gentle taps at full scan rate

Use the [recorded A4](../../examples/grid-onsets-a4.log.gz) and
[Lite](../../examples/grid-onsets-a4lite.log.gz) trials. The last
command needs LLVM and QEMU.

```sh
python3 -m lab.gentle_rate
python3 -m unittest tests.test_gentle_rate
python3 -m tools.distant_sim --gentle-rate
```

1. Keep the first 464 post-calibration scans from each startup with
   a bottom tap (rounds 2, 3, 6 and 7). From the return cue onward,
   try each of the same reader’s six taps and two lift-only controls.
2. Reconstruct each sample against its untouched bank. Subtract the
   startup offset for the matching bank. Preserve all consecutive
   scans through 1041. Require exact reconstruction when both parts
   come from the same recording.
3. Use the untouched threshold crossing to mark the tap independently.
   Run the original rule and skip the first one or two reference
   updates in separate Python replays. Count reports in the interval
   and check for activity outside it. Score a tap once if any scan
   reports it. Check all 64 original-rule sequences in QEMU, including
   tracking, corrections, release pulses and report slots.

See the [results and limitations](../../FINDINGS.md#138-can-a-gentle-tap-disappear-at-full-scan-rate).

## 139. Check sustained center holds

Run the [hold analysis](../../lab/gentle_holds.py) offline. The last
command uses LLVM and QEMU.

```sh
python3 -m lab.gentle_holds
python3 -m unittest tests.test_gentle_holds
python3 -m tools.distant_sim --gentle-holds
```

1. Keep the 384 post-calibration scans before the return cue in each
   experiment 136 trial. Append 455 scans beginning at the long hold
   cue in experiment 130 round 1 or 2. This excludes the preceding tap
   and preserves 131 quiet scans before the original hold.
2. Reconstruct the source against its untouched calibration. Keep
   100%, 75% or 50% of the positive deviation above each scan’s screen
   median, including quiet scans. Leave lower readings and Home
   unchanged. Subtract the destination startup offset for the matching
   bank. Require the two bank sequences to align.
3. Use the resulting reference peak at 180 to locate the hold before
   applying startup offsets. Count leading misses, gaps between reports
   and trailing misses separately. A completely missed hold has no
   endpoints. Check for extra contacts, cancellation and release pulses.

For a new [four-round Lite recording](#full-rate-follow-up-on-the-lite),
run both commands below. The first reports coverage directly from the
verified recording. The second shows the threshold crossings and rises.

```sh
python3 -m lab.gentle_holds captures/gentle-center-a4lite.log
python3 -m lab.gentle_center captures/gentle-center-a4lite.log
```

See the [simulation results](../../FINDINGS.md#139-can-a-sustained-hold-end-early-in-replay).

## 139. Live hold comparison

Repeat the [four-round Lite test](#full-rate-follow-up-on-the-lite).
Use the same lab image for the second set. Keep the center finger
down alone at “Keep holding”. Lift at “Lift all”, then follow the
same gentle or normal cue. Check for early activity even without a
bottom tap.

```sh
python run.py a4lite captures/gentle-control-a4lite.log --held-start secondary-control
```

Replay both recordings and verify the compiled lab probe with QEMU.

```sh
python3 -m lab.gentle_center examples/gentle-center-a4lite.log.gz
python3 -m lab.gentle_center --control examples/gentle-control-a4lite.log.gz
python3 -m lab.gentle_holds examples/gentle-center-a4lite.log.gz
python3 -m lab.gentle_holds --control examples/gentle-control-a4lite.log.gz
python3 -m tools.distant_sim --secondary-live examples/gentle-idle-a4lite.log.gz examples/gentle-center-a4lite.log.gz examples/gentle-control-a4lite.log.gz
```

Compare the actual pause flag, first crossings, uninterrupted contact
length and release pulses. See the [Lite measurements](../../FINDINGS.md#139-live-follow-up-on-the-a4-lite).

## 140. Replay slow approaches

Run the [screen-presence model](../../lab/slow_approach.py) offline.

```sh
python3 -m lab.slow_approach
python3 -m unittest tests.test_live_holds
```

1. Start each model after 16 calibration scans. Keep the controller’s
   ordinary path, shifts and Home decisions. Compare Current with
   the recorded points before scoring from the return cue.
2. **Wait** applies only after a pause. When an inactive scan would
   replace the reference, retain it if the winning corrected electrode
   has a shift and reaches 116. To begin at or above 180, require a
   peak rise of 64, two neighboring rises of 32 and an unshifted
   neighbor rising by 24. Limit this to eight consecutive updates.
   Starting a report still requires the original checks.
3. **Bridge** adds one exception after a guarded report. Continue for
   one scan at 116–179 only on the same shifted peak with the original
   rise and unshifted-neighbor checks. A continuation cannot authorize
   another one. Preserve the previous reference on that scan.
4. Check each hold for fragmentation and reports outside the untouched
   interval. Compare earlier recordings, then repeat the 90 paired
   disturbances from experiment 114. Reject changes to Home, lost
   reports in those simulations or changes outside their reference taps.

See the [results and remaining risks](../../FINDINGS.md#140-can-a-slow-approach-keep-the-last-clear-reading).

## 141. Check slow lifts on the Lite

Keep the [experiment 140 rules](#140-replay-slow-approaches) fixed.
Use the same RAM probe as in [139](#139-live-hold-comparison).
Run the idle check with the panel and bezel clear. Each of the other
commands records three trials. Wait for the cues before touching.

```sh
python run.py a4lite captures/slow-idle-a4lite.log --held-start secondary-idle
python run.py a4lite captures/slow-singles-a4lite.log --held-start secondary-lifts
python run.py a4lite captures/slow-pairs-a4lite.log --held-start secondary-lift-pairs
```

1. Hold center normally through startup. Tap once with the other hand
   about 1 cm above the bottom of the visible screen. Lift both hands
   at “Lift all”.
2. In the first set, return to center gently, normally, then leave the
   screen clear in the third trial. Take about one second to lift
   when cued.
3. In the second set, return gently each time. At “Add bottom”, keep
   the center finger down and hold the bottom spot too. Slowly lift
   bottom first in trial 1 and center first in trial 2. Keep the other
   finger down until “Lift all”. Trial 3 repeats the gentle single lift.

Replay the saved examples or pass both new gesture logs with
`--singles PATH --pairs PATH`. QEMU checks the compiled probe on
the recordings. Wait and Bridge run only in Python.

```sh
python3 -m lab.slow_lifts
python3 -m lab.lift_fades
python3 -m unittest tests.test_slow_lifts
python3 -m tools.distant_sim --secondary-live examples/slow-idle-a4lite.log.gz examples/slow-singles-a4lite.log.gz examples/slow-pairs-a4lite.log.gz
```

From the return cue, compare first and last reports with the same
samples under untouched calibration. Use y = 640 to separate the
two widely spaced targets. Check missing and extra contacts, ID
changes between regions, Home, cancellation and the pulse on the
first clear scan. This measures threshold crossings. There is no
independent timestamp for fingertip separation.

For a repeatable boundary test, take the eight holds from 139.
Replace the final 32 active scans with an 8- or 32-scan linear fade
between held and clear readings paired by scan bank. Append 16
clear readings. Replay each return on its own startup and the four
[close and wide startups](#136-record-close-and-wide-holds).
Score the final contact against the last reference peak of at least
180 and check that the release pulse is followed by silence.

See the [results](../../FINDINGS.md#141-does-bridge-delay-release).

## 142. Replay abrupt returns after a held start

Run these commands offline. The first scores the missed pair from the
[second Lite recording](../../examples/slow-pairs-a4lite.log.gz) in
[experiment 141](#141-check-slow-lifts-on-the-lite). The second runs
the longer control sweep. Neither requires hardware.

```sh
python3 -m lab.clear_history
python3 -m lab.history_controls
python3 -m unittest tests.test_abrupt_returns
```

1. Start with [Wait](#140-replay-slow-approaches). After a pause with
   corrections, save consecutive raw screen readings only while the
   corrected screen peak stays below 116 and Home is clear. Clear
   the history on any correction change.
2. **Back2, Back4, Back8** try the oldest of the last 2, 4 or 8 such
   scans once, only on a direct jump to at least 180. Require a full
   history, no raw screen point, failure against Wait’s reference
   and success against the older one. Keep the same peak, neighbor
   and unshifted-neighbor checks. A gradual rise still uses Wait.
3. **Grow4, Grow8** postpone that retry by one scan. Require the same
   leading electrode to rise by at least 64 more counts and pass
   the checks again against the saved reading. Discard the pending
   retry on Home, a correction change or a failed confirmation.
   Wait can still publish independently.
4. For **+pair**, apply the [Independent check](../../lab/mixed_peaks.py)
   when a single raw point is visible. Track the two positions
   together as in experiment 132. Compare Wait and Grow4 with and
   without this check.
5. Use untouched calibration to identify the center-only, paired
   and bottom-only intervals for scoring. Check both IDs through
   the join and lift, the final release pulse and quiet tail.
   The decision code never receives these labels.

The control sweep compares each rule with Wait on the earlier
full-grid recordings, 90 paired disturbances, 24 attenuated holds
and 80 simulated releases. It lists changes for the recordings and
attenuated holds, then gives totals for disturbances and fades.
Check for extra reports, lost contacts, splits, changed Home or
cancellation and reports past the last reference crossing.

See the [results](../../FINDINGS.md#142-can-an-older-reading-recover-the-missed-pair).

## 143. Stress second contacts beside one finger

Replay the same Grow4 startup and ID assignment as in
[142](#142-replay-abrupt-returns-after-a-held-start). The first
command runs the false contact challenges. The second checks the
earlier recordings, simulated masks and both lift orders.

```sh
python3 -m lab.false_pairs
python3 -m lab.pair_controls
python3 -m unittest tests.test_false_pairs
```

Only consider a second point that passes Independent beside a single
raw screen peak. Run each rule with its own tracking history.

| Rule | Additional condition for the second point |
|---|---|
| Open | None. This is Grow4 + pair from 142. |
| Prior | At least one screen ID on the preceding scan. |
| Nearby | A preceding position within half a sensor pitch (32 units) of the proposed point. |
| Spread | Nearby, or two unshifted neighbors rising by at least 24 counts, one by at least 64. Exclude the raw peak’s neighborhood and that of its corrected counterpart. |

1. Repeat the [240 corner cases](../../lab/clear_reference.py) with
   a disturbance at center. Repeat again with the bottom four sensor
   rows from eight consecutive scans of the surviving bottom finger
   in [141](#141-check-slow-lifts-on-the-lite). Start the bottom hold
   one scan before the join. Keep the disturbance for six scans, with
   the rise on electrode 57 present for the first three. In the last
   set copy that rise to 56 too. Count a false join once per case and
   record how many scans it lasts.
2. Check the additions to Grow4 across the 62 starts from 142.
   Compare IDs through the center and bottom lifts. Replay the fixed
   masks from 132, counting pairs already visible in the raw samples
   separately from pairs added by recovery.
3. Repeat the 128 subset lifts from 134. Insert one unmasked pair
   immediately before the masked pair to give every rule a tracked
   starting point. For the 24 measured startup combinations from
   135, count only confirmed pairs before the lift. Set the departing
   side’s shifted cells to −16, 0 or +16 for three scans. Check whether
   the lifted contact persists, the survivor loses its ID, or the
   release pulse changes.

See the [results](../../FINDINGS.md#143-when-does-one-finger-look-like-two).

## 144. Confirm new second contacts

Use the [143 inputs](#143-stress-second-contacts-beside-one-finger)
and Grow4 startup recovery. These commands replay existing recordings
and synthetic disturbances offline.

```sh
python3 -m lab.confirm_pairs
python3 -m lab.confirm_controls
python3 -m unittest tests.test_confirm_pairs
```

Only the extra point beside a single raw contact needs confirmation.
Keep the ordinary raw reports, Home, cancellation and pulse decisions.
Use the same sensor samples for all rules, with separate ID histories.
An eligible point must pass Independent on the current scan.

1. **Open** admits it immediately as in experiment 142.
2. For all other rules, continue immediately within 32 units of a
   previous position. When two IDs were already down, allow a full
   sensor pitch (64 units) instead. **Tight** always uses 32.
3. Otherwise compare the candidate with the immediately preceding
   scan. Quiet, rejected and raw-pair scans clear pending evidence.
   **Repeat** requires an eligible candidate on both scans. **Close**
   also limits the distance between those candidates to 32 units.
4. **Grow** and **Tight** add two conditions to Close. The same
   electrode must win and its corrected level must rise by at least
   64. **Expand** adds a rise of at least 64 on one common unshifted
   neighbor outside the visible finger’s raw and corrected neighborhoods
   on both scans.

Run the original 720 challenges. For another 720, change the 240
two-neighbor cases three ways. **Move** relocates the middle sample
of the disturbance three rows up and then back. **Ramp** starts
the active corrected cells at 180 and raises them to 320 on the
next scan. **Together** adds 64 to electrodes 56 and 57 on the
second and third samples of Ramp.

Compare the first paired scan, missed joins, ID switches and release
on the 62 earlier recordings, fixed masks and lifts. Inspect the
first samples of the masked `local-touch/548` hold separately. A
confirmation rule can still miss an entire hold if no adjacent
samples ever qualify.

See the [results](../../FINDINGS.md#144-what-does-one-scan-of-confirmation-cost).

## 145. Compare spatial support for a second finger

Replay the [confirmation controls](#144-confirm-new-second-contacts)
offline with the same Grow4 startup and tracking decisions.

```sh
python3 -m lab.pair_shape
python3 -m lab.pair_shape --controls
python3 -m unittest tests.test_pair_shape
```

Keep Close and Grow as references. For each new rule, continue
tracked points as Close does. For a new second point, Close requires
eligible candidates within 32 units of each other on consecutive
scans. Then check the shape on the current scan. The peak can be steady or falling.

Subtract the saved reference from each screen reading and remove
the median change across the panel. Count neighbors of the new peak
that rose by at least 24 after this correction. Exclude shifted
electrodes and the raw and corrected neighborhoods of the visible
finger.

- **Three** requires at least three such neighbors.
- **Wide** requires two that form an angle greater than 90 degrees
  at the peak.
- **Falloff** requires the same angle. In both directions, the next
  electrode beyond the neighbor must be on the panel, unshifted and
  at least 16 counts lower in corrected change.

Run all 1,440 earlier disturbances. For each of the 240 Together
cases, make three more variants. Leave channel 62 unchanged and
lower active channels 67, 72 and 77 by 16, 32 and 48 respectively.
On the first three disturbed scans, use the original channel 57
signal to set the following neighbors.

1. **Row** drives 56, 52 and 57 at ¾, full and ½ strength.
2. **Local** adds 66 and 76 at full and ½ strength.
3. **Band** extends Local one electrode farther in each direction,
   eight counts below the inner neighbor with a floor of zero.

Use `--controls` to check the first paired scan of the masked
`local-touch/548` hold, the earlier Lite recoveries, both lift
orders, ID switches and release timing. The edge regression test
checks where the outer electrodes needed by Falloff are missing.

See the [results](../../FINDINGS.md#145-can-spatial-support-recover-a-weakening-second-finger).

## 146. Replay recorded noise beside a bottom hold

Run the [offline comparison](../../lab/recorded_noise.py) and
its regression tests. No device is needed.

```sh
python3 -m lab.recorded_noise
python3 -m unittest tests.test_recorded_noise
```

1. Take the first 400 samples of interrupted rounds 2, 3, 6 and 7
   on the [A4](../../examples/grid-onsets-a4.log.gz) and
   [Lite](../../examples/grid-onsets-a4lite.log.gz). Keep each
   startup intact through its initial lift.
2. For each startup, replay samples 400 onward (zero-based) from
   all eight rounds on that reader. Restore the untouched readings
   using the recorded bank and subtract the startup’s matching bank
   offsets as in [135](#135-transfer-measured-startup-offsets).
   Require the original round to reconstruct exactly.
3. Also transfer `common-idle` and the first 414 samples of
   `common-touch` on the A4. On the Lite use `two-finger-idle`,
   `local-idle` and the first 548 samples of `local-touch`. Stop
   before Home or the two-finger gesture. Try both bank phases,
   preserving scan parity across gaps. Each stored sample drives
   one decision.
4. Repeat each transfer with the bottom four rows held at their
   readings from the strongest bottom tap sample of that startup.
   Apply the offsets after substitution. Restore the original rows
   for the last two samples to check release and silence.
5. Score the transferred samples against the original screen peaks.
   Count a gesture once if any sample in its continuous reference
   contact was detected. Check extra fingers, survivor ID changes,
   late lifts, Home, cancellation and pulse timing.
6. With the bottom hold present, inspect shifted cells during each
   reference gap. Ignore the 180 cutoff for this diagnostic only.
   Require the peak and two neighbors to rise by 64 and a third
   neighbor by 32 after median subtraction. Apply the [145 shape
   tests](#145-compare-spatial-support-for-a-second-finger) at that
   cell. Count samples, including those immediately before or after
   contact. For each gesture Wide missed, check the maximum corrected
   upper reading throughout the gesture.

See the [results](../../FINDINGS.md#146-does-recorded-noise-pass-the-second-finger-check).

## 147. Separate lift correction from retap confirmation

Run the [offline comparison](../../lab/retap_deficit.py) and its
regression tests. No device is required.

```sh
python3 -m lab.retap_deficit
python3 -m unittest tests.test_retap_deficit
```

Keep Grow4, Wide and the 180-count touch threshold from
[146](#146-replay-recorded-noise-beside-a-bottom-hold). Vary only
the five-scan correction after a contact interrupted startup.

- **Current** requires two stable screen electrodes at or below
  −180. It adds the magnitude of the least negative reading on
  each qualifying electrode, less a 64-count margin.
- **Neighbor** allows one qualifying electrode to bring in adjacent
  electrodes at or below −116 (180 minus 64) during the initial
  decision. Each must still stay within a 64-count range across
  five samples, with no reading below −1,536. Keep the margin.
- **Full** keeps the original eligibility rule and removes the
  margin from the correction.
- **Both** combines Neighbor and Full.

Keep the same startup deadline, next-scan join, 12-electrode limit
and Home exclusion. Apply corrections on the following scan.

1. Replay the original eight rounds on each reader. Print the first
   clear reference scan after the hold, the first scan using shifts,
   electrodes that qualified alone, corrections at the transfer
   boundary and reported versus reference tap samples. Check that
   reports before lift stay unchanged and no extra contacts follow.
   Replay both idle starts per reader with Both.
2. Repeat all 208 transfers from 146. Count missed gestures and
   samples lost relative to Current, extra contacts, late releases
   and changes to the bottom finger’s ID.
3. For every A4 retap that Current missed beside the bottom hold,
   print the highest corrected upper reading and counts of Independent
   candidates, Close passes, Wide passes and actual reports. Evaluate
   Close and Wide as new joins with no prior IDs. An established
   contact can continue without passing those checks again.

See the [results](../../FINDINGS.md#147-can-better-lift-correction-recover-the-missed-a4-retaps).

## 148. Sweep the lift correction margin

Run the [offline sweep](../../lab/margin_sweep.py) and the separate
control sets. No reader is needed.

```sh
python3 -m lab.margin_sweep
python3 -m lab.margin_sweep --controls
python3 -m lab.margin_sweep --lifts
python3 -m unittest tests.test_margin_sweep
```

1. Keep the [147 Neighbor rule](#147-separate-lift-correction-from-retap-confirmation)
   and sweep every integer margin from 0 to 64 after interruption.
   Subtract the margin from the magnitude of each qualifying
   electrode’s least negative reading. Keep the five-scan window,
   stability limit, 180-count touch threshold and Wide confirmation.
2. Count the reported upper samples of A4 retap 3 on startup 3
   alone and on startup 7 beside bottom. Repeat the paired check
   with Lite retap 5 on startup 3. Group consecutive margins with
   identical reported sample indices.
3. Separately repeat the old eight-scan correction on trial 2 from
   [experiment 27](../../FINDINGS.md#27-what-happens-with-a-finger-down-at-startup).
   Vary only the margin after that decision on the 20 recorded
   electrodes. Exclude the next setup hold. This checks what would
   happen if the margin also changed on uninterrupted starts.
4. Simulate Home for one scan. Drop 62 by 180 through 244 counts
   and 67 by 116 or 180. Drop 72 and 77 by 64 and 32. After five
   identical scans return all cells to zero and count screen reports
   for 12 scans. Repeat with only four disturbed scans, then with
   five scans and no drop on 72 or 77.
5. With `--controls`, compare Current, 18 and Both (zero margin)
   on the original recordings and 208 transfers from 147. Reuse
   the [90 disturbances](#114-compare-recovery-combinations) and
   [80 simulated fades](#141-check-slow-lifts-on-the-lite).
   With `--lifts`, repeat the [partial and staggered lifts](#143-stress-second-contacts-beside-one-finger).
   Check extra reports, ID changes, missed samples and release timing.

See the [results](../../FINDINGS.md#148-how-much-lift-margin-can-interrupted-starts-retain).

## 149. Delay the stronger lift correction

Use the [offline replay](../../lab/deferred_margin.py). The first
command runs the negative steps and shortened retaps. The other
commands repeat the [148 controls](#148-sweep-the-lift-correction-margin)
and regression tests.

```sh
python3 -m lab.deferred_margin
python3 -m lab.deferred_margin --controls
python3 -m lab.deferred_margin --lifts
python3 -m unittest tests.test_deferred_margin
```

1. Compare Current and immediate margin 18 with Wait8 and Wait16.
   The delayed models use Current for all reports while a second
   five-scan history proposes the same correction as immediate 18.
   Only interrupted starts can switch. Keep the normal opportunity
   for additional electrodes to join on the next scan.
2. For another three or eleven scans, require every proposed cell
   to stay within 64 counts of the least negative value that set
   its correction. Discard the proposal on drift beyond that range,
   a raw threshold crossing, a screen or Home report, overflow or
   expiry of the original recovery window. A successful proposal
   replaces Current’s shifts on the following scan.
3. Repeat the supported four-electrode drops from 148 for 4, 5, 7,
   8, 9, 15, 16, 17 and 32 scans. Count screen reports on the
   12 clear samples after each drop. Check the weak and strong
   neighbor separately.
4. Take interrupted full-grid trials with a single hold, gap, retap
   and release. Keep the initial hold through the immediate correction
   decision. Keep zero to fifteen more quiet samples, removing whole
   scan pairs to preserve the bank. Append the two recorded samples
   before the reference tap, the tap and 24 release samples. Each
   consecutive pair of gap lengths supplies one replay per trial.
   Compare active samples, whole missed gestures, splits, early or
   late activity and release pulses.

See the [results](../../FINDINGS.md#149-does-waiting-prevent-a-persistent-false-touch).

## 150. Check a rising neighbor against startup

```sh
python3 -m lab.neighbor_baseline
python3 -m lab.neighbor_baseline --controls
python3 -m lab.neighbor_baseline --quick
python3 -m lab.neighbor_baseline --lifts
python3 -m unittest tests.test_neighbor_baseline
```

1. Keep Current and immediate margin 18 as controls. For each new
   replay start from immediate 18. On every corrected report require
   an unshifted neighbor with a drift-adjusted rise of at least 24
   from the quiet reference. Require that same cell to clear 1 or
   24 counts above startup, or 24 after subtracting the median of
   the 140 screen cells. Keep Home out of both medians.
2. Check the main recovered peak, weaker recovered peaks and a
   candidate beside a visible finger. Keep the existing exclusions
   around that finger. Leave ordinary raw points alone. Give each
   replay its own quiet reference, confirmation state and IDs.
3. Repeat the 65 depths from 148 with both neighbor strengths for
   five and 32 scans. Then take 48 disjoint 21-scan windows from
   each of two full-rate idle runs per model. Add 300 to Home on
   scan one. For eight scans subtract 280, 144 or 220, 96 and 64
   from electrodes 62, 67, 72 and 77 respectively. Leave the last
   12 scans intact. Compare with the same windows with Home only.
4. On a flat input repeat the 144 case with a 24-count increase
   throughout the return, first across the screen and then on
   72 and 77 alone. Count windows with any report, windows active
   throughout and total active scans.
5. Use `--controls` for the Lite round 2 trace, original retaps,
   transfers, disturbances and fades. The untouched reference only
   scores the result. Repeat the shortened gaps from 149 with
   `--quick`. With `--lifts`, count pairs present immediately before
   a lift separately from challenges to the remaining finger.

See the [results](../../FINDINGS.md#150-can-a-rising-neighbor-distinguish-a-retap-from-a-return-to-zero).

## 151. Check the baseline when a finger appears

```sh
python3 -m lab.onset_baseline
python3 -m lab.onset_baseline --controls
python3 -m lab.onset_baseline --joins
python3 -m lab.onset_baseline --quick
python3 -m lab.onset_baseline --lifts
python3 -m unittest tests.test_onset_baseline
```

1. Compare Current, immediate margin 18 and Median24 from 150 with
   Onset and Grace. Keep the ordinary point, rise, shape and
   confirmation checks. For a new corrected candidate require
   Median24 on each scan until it appears in a report.
2. Match the visible or strongest point first, consuming at most
   one previous point per match. Require a unique nearest point
   within half a pitch after a single report or a full pitch after
   a pair. Onset waives the absolute neighbor level on a match.
   Grace disallows consecutive waivers on the same contact. Only
   reported points carry forward. Keep ID assignment separate.
3. Repeat the simulated Home interruption and eight-scan drop
   from 150. Move the 64-count drop from electrode 77 to 52 so
   52 and 72 flank the peak on 62. Add 24 on both for zero, one
   or two scans at return. Repeat with a steady 300-count point
   on electrode 2 from the return onward.
4. On flat inputs use the 144-count drop on 67 and follow each
   burst for 1,024 scans. Over the recorded A4 and Lite idle
   windows use both 144 and 220 on 67. Count activity during the
   burst and on any or all remaining scans. Check the bottom ID.
5. Repeat the transfer, fade, shortened retap and lift controls
   from 150. For each paired gesture where Grace lacked the first
   upper report seen with immediate 18, use `--joins` to check
   candidate presence on the preceding and current scans and
   whether the pair eventually appeared.

See the [results](../../FINDINGS.md#151-can-we-check-the-startup-baseline-only-on-the-first-report).

## 152. Compare negative drops with recorded starts

```sh
python3 -m lab.drop_coverage
python3 -m unittest tests.test_drop_coverage
```

1. Use the paired full-grid recordings listed in
   [drop_coverage.py](../../lab/drop_coverage.py). Verify each log
   with the original replay. Keep the first 32 clear scans of each
   reference separate from the following idle or held startup.
   Exclude finger placement after the reference check.
2. Score depth on the 140 screen sensors from scans 17–1,040. The
   untouched calibration for the matching bank labels a scan clear
   if both screen and Home are below 180. Reset all runs on every
   other scan. Record four independent maxima per startup.
   - **Depth** is the magnitude of the deepest negative reading.
   - **Sustained** is the largest drop maintained by one sensor
     throughout five consecutive clear scans. Ignore the stability
     limit here to include even noisy excursions.
   - **Duration** is the longest run on one sensor at or below −180.
   - **Width** counts a sensor at or below −180 and its physical
     neighbors at or below −64 throughout the same five scans.
3. Replay Current and immediate margin 18 with their normal
   stability, pause, join and expiry rules. Repeat idle and short
   reference starts with Home set to 300 on scan 17 only. Preserve
   the screen samples and deadline. Exclude that injected scan from
   the quiet report count. The boolean before the rule in the
   summary indicates this injection.
4. For each held start also subtract the untouched baseline for
   the same bank instead of the held calibration, then repeat
   margin 18. This changes the recorded offsets without modeling
   any change to analog settling.
5. Count actual corrections, clear scans with corrections in effect,
   threshold crossings on shifted sensors and reports on clear
   scans through 1,041. As positive controls repeat the eight-scan
   drops and one-scan local rise from 151 on flat input, with
   144 and 220 on electrode 67.

See the [results](../../FINDINGS.md#152-do-the-constructed-drops-resemble-idle-noise).

## 153. Audit active contacts after lift

```sh
python3 -m lab.active_audit
python3 -m unittest tests.test_active_audit
```

1. Replay all 1,025 scans of each held start from
   [152](#152-compare-negative-drops-with-recorded-starts).
   Current keeps a 64-count margin. After an interruption the
   candidate allows one stable 180-count drop and a stable
   116-count neighbor to qualify together, retaining 18 counts
   on corrected cells. Keep the approach, pair and ID rules fixed.
2. Compute separate reference peaks and centroids using each
   recording’s untouched calibration for the matching scan bank.
   Require identical model outputs until the first clear reference
   scan. Check every scan for extra points, cancellation, Home
   and a pulse whenever the current or previous report has a point.
   Require silence at the end.
3. After lift, track the reference positions and match each
   reported point to its nearest reference on that scan. Reject
   ties and duplicate matches. Compare IDs across models and
   on consecutive reports of the same reference finger. Count a
   paired scan as two contact samples. Separate pair misses at
   the first, last and interior scans.
4. Group consecutive scans with any reference point into one
   interval. Compare reported samples, distinct runs, start delay
   and end shortfall. Count every transition to no points while
   the reference remains active as an early release.
5. Compare Euclidean distances to the reference and between
   models on shared samples. Score added points separately.
   Summaries use sensor units and the nearest-rank 95th percentile.

See the [results](../../FINDINGS.md#153-does-the-smaller-lift-margin-preserve-active-contacts).

## 154. Check the paused lift correction in SPARC

Use LLVM and `qemu-system-sparc` for the [lab probe](../../firmware/margin.s).
No reader is needed.

```sh
python3 -m unittest tests.test_margin_probe
python3 -m tools.distant_sim --margin
```

1. Start with [secondary](../../firmware/secondary.s). Keep the
   ordinary five-scan search. After a pause, count strong drops and
   check the 12-cell limit before excluding Home. With exactly one
   screen leader, repeat the stability check on its row and adjacent
   rows. Accept only physical neighbors with all five samples from
   −1,536 through −116 and a span of at most 64. Leave 18 counts on
   each accepted cell. Only strong drops can join on the next scan.
2. Run the [controls](../../lab/margin_probe.py) from reset. Sweep
   every leader with all other cells at −116. Check the span and
   amplitude limits, a second pause, Home, initial and follow-up
   overflow, contact vetoes and the last eligible scan (1,040).
   Keep both false holds from [151](#151-check-the-baseline-when-a-finger-appears).
3. Replay all held starts from [152](#152-compare-negative-drops-with-recorded-starts).
   Use the recorded differences after calibration. Compare reports
   including IDs, Home and cancellation, status, GPIO decision and
   every post-scan shift with `Correction(18)` and the Separate
   peak check. This measures agreement with the model. Timing and
   physical touch accuracy require separate checks.
4. To check room for a future timing probe, assemble this temporary
   wrapper with `llvm-mc -triple=sparc -filetype=obj -I firmware`.
   Measure the uninstrumented `.text` section against the first fixed
   input at `0x1000`. Keep the wrapper out of device builds.

   ```asm
   .set SECONDARY_TIMING, 1
   .include "fixed_input.inc"
   .include "margin.s"
   ```

See the [results](../../FINDINGS.md#154-does-the-controller-reproduce-the-smaller-lift-margin).

## 155. Time the paused lift search

Replay the [Lite capture](../../examples/margin-replay-a4lite.log.gz).
Only the last command requires LLVM and `qemu-system-sparc`.

```sh
python3 -m lab.held examples/margin-replay-a4lite.log.gz
python3 -m unittest tests.test_margin_timing tests.test_rise_probe
python3 -m tools.distant_sim --margin-timing
```

To repeat on a reader, follow the [setup](../reader.md). Leave the
display and bezel clear. The RAM bridge resets the controller once
per input bank and reboots the reader at the end.

```sh
./build.sh
python run.py a4lite captures/margin-replay-a4lite.log --held-start margin-replay
python -m lab.held captures/margin-replay-a4lite.log
```

1. Assemble the [timing probe](../../firmware/margin_replay.s) in
   pages 0–31. Load fourteen grids in pages 32–63. The instrumented
   QEMU copy moves the table to `0x200000` to make room for logging.
   On the Lite check every recorded grid against the expected
   input at the original table location.
2. Run [eight cases](../../lab/margin_probe.py) from reset. Compare
   an isolated leader, dense weak neighbors and a corner, then
   check a strong addition, overflow including Home and a return
   exactly at threshold. Repeat the pair and twelve-peak cases
   from [129](#129-time-secondary-peak-checks).
3. Require consecutive scans 17–30 with completed waits. Check the
   correction state, initial and added shifts, peak, positions by ID,
   report header and pulse decisions. Compare the shortest wait on
   scans 22–30 with the empty wait from
   [42](../../FINDINGS.md#42-do-the-two-contact-calculations-fit-in-one-scan).

See the [results](../../FINDINGS.md#155-does-the-paused-lift-search-fit-in-one-scan).

## 156. Check live returns on the marked A4

Replay the [idle](../../examples/margin-idle-a4.log.gz) and
[gesture](../../examples/margin-lifts-a4.log.gz) captures. Only the
last command requires LLVM and QEMU.

```sh
python3 -m lab.held examples/margin-idle-a4.log.gz
python3 -m lab.margin_live
python3 -m unittest tests.test_margin_live
python3 -m tools.distant_sim --margin-live examples/margin-idle-a4.log.gz examples/margin-lifts-a4.log.gz
```

To record again, follow the [reader setup](../reader.md). The
[4,060-byte lab program](../../firmware/margin_live.s) uses live
input with the same tracking slots as [155](#155-time-the-paused-lift-search).
Keep the display and Home clear through both idle starts. The
reader reboots after each capture.

```sh
./build.sh
python run.py a4 captures/margin-idle-a4.log --held-start margin-idle
python run.py a4 captures/margin-lifts-a4.log --held-start margin-lifts
python -m lab.margin_live captures/margin-lifts-a4.log
```

1. In each round wait for “Hold center” and keep a finger there
   through calibration. At “Tap bottom” tap once with the other
   hand about 1 cm above the bottom of the visible display.
   Keep the center finger down until “Lift all”.
2. Return to the same spot gently, normally or leave it clear,
   following the cue for that round. At “Slow lift center” take
   about a second to lift. Wait for the next placement cue.
3. Check every grid for consecutive scans, completed waits, correct
   shifts, positions by ID, Home, cancellation and pulse decisions.
   Compare each return with the matching bank of the untouched
   calibration. Count missed and extra samples, runs, release
   pulses and the last report relative to the last reference point.
4. [Replay](../../lab/margin_live.py) each recording from startup.
   Previous uses the original 64-count lab rule. Neighbor64 adds
   weak neighbors and Neighbor18 also changes the margin. Wait64
   and Wait18 retain the clear reading during a gradual approach.
   Grow18 adds the four-scan history check to Wait18. Keep mixed
   pairs disabled. Check the A4 slots against Neighbor18 and the
   earlier Lite slots against Previous.
5. On missed reference samples distinguish a corrected peak below
   180 from a rejected crossing. Use the clear reading from before
   each decision to measure peak and neighbor rises.

See the [results](../../FINDINGS.md#156-can-the-marked-a4-recover-a-gentle-return-after-an-interruption).

## 157. Vary the age of the clear reference

Run the [offline comparison](../../lab/reference_age.py) on the
[marked A4 capture](../../examples/margin-lifts-a4.log.gz). No
reader or toolchain is required.

```sh
python3 -m lab.reference_age
python3 -m lab.reference_age --controls
python3 -m unittest tests.test_reference_age
```

1. Replay the first interrupted hold with the 18-count correction.
   From the return cue, find the shortest gap between a quiet
   reading and a corrected peak of at least 180 that passes all
   four rise checks. Search back at most 32 intervals. Discard
   history on a raw contact, Home or a change of correction.
   This search diagnoses what was possible.
2. Separately run the live rule, Wait and twelve alternatives from
   startup. The alternatives add a fallback to Wait. Keep the last
   1–12 consecutive rows with corrected screen peak below 116.
   When a shifted peak enters 116–179 with a full queue, save the
   oldest row. Depth 1 selects the most recent quiet reading.
3. At each corrected crossing, try the saved row only if the normal
   rise check fails. Accept it up to 32 scans after it was sampled.
   A raw contact, Home, changed shifts, return below 116 or a
   successful admission clears the fallback. An accepted contact
   uses the usual continuation and release rules. No cue or
   untouched calibration enters the detector.
4. Score the return against the same samples under the untouched
   calibration. Count active samples covered and reports outside
   that reference separately. Check the two constructed returns
   to zero with a one-scan neighbor rise.
5. With `--controls`, compare Wait and depths 3, 10 and 11 on
   the complete idle and held starts from
   [152](#152-compare-negative-drops-with-recorded-starts) and
   [156](#156-check-live-returns-on-the-marked-a4). Count changed
   scans, including positions, IDs and pulses. Check for unexpected
   Home or cancellation, pulse on contact and first release, and
   silence at the end.

See the [results](../../FINDINGS.md#157-how-long-must-the-clear-reference-survive).

## 158. Combine quiet readings before a return

Run the [offline replay](../../lab/reference_window.py) using
the checked-in A4 and Lite recordings.

```sh
python3 -m lab.reference_window
python3 -m lab.reference_window --controls
python3 -m unittest tests.test_reference_window
```

1. Repeat [157](#157-vary-the-age-of-the-clear-reference) with
   the same correction, fallback conditions and rise checks.
   When a gradual approach begins, skip 0–11 of the most recent
   quiet scans and take the preceding 1, 2, 4, 6, 8, 10 or 12
   scans. Require a full window. Count the 32-scan admission
   limit from the oldest reading used.
2. Compute a mean or median separately at each screen electrode,
   rounding down even for negative values. At widths one and
   two both methods agree. This gives 144 settings. Test each
   on the marked A4 gentle return and both constructed false
   holds from [151](#151-check-the-baseline-when-a-finger-appears).
3. Use the untouched calibration and return cue only for scoring.
   Count reports before, inside and after the reference span,
   separating hits from internal gaps. For ten-scan medians
   skipping 2–6 readings, inspect the corrected peak and rises
   at acquisition and first loss against the accepted reference.
   Repeat that trace on Lite gentle-center round 4.
4. With `--controls`, compare these five placements, the ten-scan
   mean skipping four and the single reading skipping nine with
   Wait. Check all 22 idle and 61 held starts from both devices.
   Compare full reports and pulses, including contact IDs and
   coordinates. Verify silence at the end of each recording.

See the [results](../../FINDINGS.md#158-does-combining-quiet-readings-make-recovery-less-sensitive-to-timing).

## 159. Retry a quiet reference after a brief contact

Run the [offline comparison](../../lab/reference_retry.py) on the
[marked A4](../../examples/margin-lifts-a4.log.gz) and
[Lite](../../examples/gentle-center-a4lite.log.gz) recordings.

```sh
python3 -m lab.reference_retry
python3 -m lab.reference_retry --controls
python3 -m unittest tests.test_reference_retry
```

1. Repeat [158](#158-combine-quiet-readings-before-a-return) with
   ten-scan medians skipping 2, 4 or 6 recent quiet readings.
   Keep the 18-count correction and the existing rise thresholds.
   **Once** consumes the saved median on first admission.
2. **Retry** keeps that median available if the very next scan
   loses support. A continuing contact consumes it. Permit at most
   one more admission, still within 32 scans of the oldest sample.
   Preserve the usual reset on raw contact, Home, changed shifts
   or a corrected peak below 116.
3. **Confirm** also retries, withholding the first point of each
   admission from the saved median before ID assignment. The
   detector still runs on every scan. Publish a continuing point
   at its current position. Ordinary touches remain immediate.
4. Score contact intervals, coverage and release pulses. At skip
   four, retain one to three A4 scans starting at 575 and append
   quiet readings 547–550. Repeat with electrode 67 set to 300
   during the tap to exercise the ordinary path. Check both
   [constructed false holds](#151-check-the-baseline-when-a-finger-appears).
5. Use `--controls` to compare full reports and pulses against
   Once on all idle and held starts. The tests repeat scan 572
   to move the retry across expiry, check the admission limit
   and insert raw screen and Home contacts during the dip.

See the [results](../../FINDINGS.md#159-can-we-retry-a-brief-contact-without-reporting-two-presses).

## 160. Audit short taps under confirmation

Run the [offline audit](../../lab/short_taps.py) on the existing
A4 and Lite recordings.

```sh
python3 -m lab.short_taps --recorded
python3 -m lab.short_taps
python3 -m unittest tests.test_short_taps
```

1. Replay the 61 held starts from [159](#159-retry-a-quiet-reference-after-a-brief-contact)
   with immediate and confirmed retry at skips 2, 4 and 6. Keep
   the original correction, rise thresholds and age limit.
2. Use the [grid](../../lab/held.py) and [pair](../../lab/live_pairs.py)
   cue schedules to locate deliberate center retaps. End the
   scoring window at the next hold cue if present. Require one
   uninterrupted reference interval per cued tap. Separately
   count every interval after the startup finger lifts.
3. Compare complete tap reports and pulses. Count starts and
   releases relative to the reference interval, with positive
   offsets for delays. Track a lost interval only if immediate
   retry covered it and confirmation missed it entirely. At
   skip 4, inspect the signal peaks from A4 grid-onsets rounds
   1 and 3 and the end of Lite slow-singles round 1.
4. Without `--recorded`, vary the [constructed A4 tap](../../lab/reference_retry.py)
   from one to three scans. Keep the early crossing on 571.
   Starting from 575, advance the burst by removing up to two
   scans from the end of the dip or delay it by inserting up
   to seven copies of 572. Append quiet readings 547–550.
5. For each of the 90 inputs, require overlap with the inserted
   burst for detection. Count separate presses after the return
   cue, including an early point that could duplicate a tap.
   Measure timing from the overlapping contact. Verify release
   pulses and the quiet tail.

See the [results](../../FINDINGS.md#160-does-confirmation-lose-recorded-short-taps).

## 161. Compare the cost of saved references

Run the [offline replay](../../lab/reference_cost.py) with the
same held starts and synthetic returns as
[160](#160-audit-short-taps-under-confirmation).

```sh
python3 -m lab.reference_cost
python3 -m lab.reference_cost --controls
python3 -m unittest tests.test_reference_cost
```

1. Keep the confirmed retry and 18-count correction. Sweep the
   oldest input age from each window width through 20 scans.
   Compare one reading, a two-scan mean and medians of three
   and ten on both difficult holds.
2. Compare the skip-four ten-scan median and a single reading
   ten scans back with two rotating snapshots. Test every phase
   of two schedules. Copy the current row every nine scans or
   the row six scans back every three. Require all source and
   intervening scans to belong to one quiet run. On approach,
   use the older copy only if both exist. Count expiry from
   its original scan. Keep the reset conditions from
   [157](#157-vary-the-age-of-the-clear-reference).
3. Count 140 signed halfwords per saved screen grid, excluding
   Home. For consecutive histories assume the seven prior grids
   in the verification ring are available. For periodic copies
   reserve two grids. Compare steady-state copies and the number
   of input values combined when the approach starts.
4. Replay the normal and hands-off A4 controls. For each setting
   move one-, two- and three-scan bursts from two scans earlier
   to seven later. Repeat without the burst, keeping the full
   approach and quiet tail. Check both false holds from
   [151](#151-check-the-baseline-when-a-finger-appears).
5. With `--controls`, compare all reports and pulses against
   the median. Require silent idle starts and unchanged cued
   tap windows. Print differences over the complete recordings.

See the [results](../../FINDINGS.md#161-can-two-quiet-readings-replace-the-median).

## 162. Check quiet snapshots in SPARC

Run the [model tests](../../tests/test_snapshot_probe.py) and
[simulation](../../tools/distant_sim.py) offline. The second
command needs LLVM and `qemu-system-sparc`.

```sh
python3 -m unittest tests.test_snapshot_probe
python3 -m tools.distant_sim --snapshots
```

1. Assemble [the observer](../../firmware/snapshot_probe.s)
   alongside the existing margin program. Use the first sampling
   offset from [161](#161-compare-the-cost-of-saved-references).
   After a pause and a committed correction, copy the screen
   differences from six scans earlier on quiet scans 7, 10, 13
   and every third quiet scan thereafter. Alternate destinations.
2. At a shifted approach in 116–179, freeze the older slot only
   if both exist. Phases 10–12 give the initial source age.
   A negative state stores that age while frozen. Keep it through
   age 32. Check resets on raw contact, Home, a new quiet run and
   a correction change. Leave the original touch decision in place.
3. Seed the 576-byte block with `0xa5`. Save it after every
   post-calibration scan in QEMU. Check the state words, reserved
   sentinel and both packed grids, including unused and stale
   cells. Compare the last eight raw grids against the input.
4. Run synthetic cases and all 83 recorded starts. Check reports,
   status, pulse decisions and shifts against the margin model.
   Run the [fixed probe](../../firmware/snapshot_replay.s) with
   the eight banks from [155](#155-time-the-paused-lift-search).
   Use the new table address on the simulated controller. Repeat
   the last grid for 24 more scans to exercise slot reuse. Verify
   input readback, the final shifts and tracked verification slots.

See the [results](../../FINDINGS.md#162-can-the-controller-save-the-right-quiet-grids).

## 163. Time quiet snapshots on the Lite

Replay the two recordings and check the
[observer](../../lab/snapshot_timing.py). Only the final command
needs LLVM and QEMU.

```sh
python3 -m lab.held examples/snapshot-control-a4lite.log.gz
python3 -m lab.held examples/snapshot-replay-a4lite.log.gz
python3 -m unittest tests.test_snapshot_timing tests.test_rise_probe
python3 -m tools.distant_sim --snapshots
```

For a fresh run, follow the [reader setup](../reader.md) and keep
the display and bezel clear. Each command after the build loads
the bridge into RAM and reboots the reader when finished.

```sh
./build.sh
python run.py a4lite captures/snapshot-replay-a4lite.log --held-start snapshot-replay
python run.py a4lite captures/snapshot-control-a4lite.log --held-start margin-replay
```

1. Reuse the [eight margin banks](#155-time-the-paused-lift-search).
   The 4,436-byte [fixed probe](../../firmware/snapshot_replay.s)
   uses pages 0–34 and its inputs use pages 108–139. The control
   keeps its original table on pages 32–63.
2. Start each case with stale bytes (`0xa5`) in both grids and
   the phase log. Word `0x280c` sets the last observed scan.
   Record scans 17–54, repeating input 14 after scan 30. A ninth
   case ends at scan 32 so that the two copies still hold distinct
   data from scans 23 and 26. Check slot order and every signed cell.
3. Read each verification slot after the next scan completes its
   wait count. The fixed observer stops writing at the selected
   boundary while the controller keeps reporting. The bridge checks
   all 4,096 input bytes including padding before returning the
   state, grids and one phase word per scan starting at `0x2a40`.
   In QEMU run one extra scan to check that the observer stays put.
4. Check phases against Python. Compare waits on phases 7 and 10
   with the following quiet scan when its input is identical.
   Compare all shared reports and correction groups with the control.

See the [results](../../FINDINGS.md#163-do-quiet-snapshots-fit-between-scans-on-the-lite).

## 164. Check support from the older grid

Run offline. Only the final command needs LLVM and QEMU.

```sh
python3 -m lab.snapshot_support
python3 -m unittest tests.test_snapshot_support
python3 -m tools.distant_sim --snapshot-support
```

1. Start with [the snapshot observer](#162-check-quiet-snapshots-in-sparc).
   Keep the normal rise decision. When the corrected peak reaches
   180 with a frozen grid, give the current reference priority.
   On rejection, point the shared rise and median checks at the
   older slot using the scratch word at `0x3284`.
2. Record the decision at `0x280c`. Zero skips the test, 1 keeps
   a current success, 2 rejects both references and 3 means only
   the older grid passed. Leave the snapshot available through
   age 32 so every eligible scan can be checked independently.
3. Compare the decision, both grids, the active reference at
   `0x2c00` once initialized and its hold flag with the
   [Python model](../../lab/snapshot_support.py) after every scan.
   Verify the margin program's reports, shifts and interrupt
   decisions separately. Test both slots, a half-count median,
   an unshifted neighbor at 23 and 24, expiry, Home, a pending
   decision, ordinary contacts and two constructed false holds.
4. Check all 61 held starts and 22 idle starts. For each recorded
   return with additional support, compare the first point under
   Wait and confirmed retry with the untouched calibration. Check
   the 26 cued tap windows separately.

See the [results](../../FINDINGS.md#164-when-does-an-older-grid-support-a-missed-touch).

## 165. Check the eight-scan Wait rule

Run offline. Only the final command needs LLVM and QEMU.

```sh
python3 -m lab.approach_wait
python3 -m unittest tests.test_approach_wait
python3 -m tools.distant_sim --approach-wait
```

1. Apply [Wait](../../lab/slow_approach.py) to the 18-count margin
   probe. After an interrupted startup, keep the last clear grid
   for up to eight consecutive replacements while the strongest
   corrected cell has a shift and reaches 116. Continue testing
   each new scan for a report at 180.
2. For an abrupt crossing that failed the normal test, require
   rises of 64 at the peak, 32 at two neighbors and 24 at an
   unshifted neighbor to start waiting. Use the same median
   subtraction as the normal rise test. Check each boundary
   and a half-count median.
3. Verify the wait counter, clear grid, active or pending flag,
   shifts and [older-grid decisions](#164-check-support-from-the-older-grid)
   after every scan. A pending rise leaves the counter at zero.
   A reported screen point sets it to −1 so the release replaces
   the reference. Check changes of peak, Home, two-finger IDs and
   the final release pulse.
4. Compare the [probe model](../../lab/approach_wait.py) with
   the original Python Wait replay and the simulated controller.
   Score both the margin and Wait reports on 61 held starts,
   including 26 cued tap windows, and 22 idle starts.

See the [results](../../FINDINGS.md#165-does-waiting-preserve-a-slow-touch-on-the-controller).

## 166. Check confirmed retry and time it on the Lite

Compare reports with [Wait](#165-check-the-eight-scan-wait-rule)
and replay the [fixed inputs](../../lab/confirmed_retry.py).
Only the final command needs LLVM and QEMU.

```sh
python3 -m lab.confirmed_retry
python3 -m lab.held examples/retry-replay-a4lite.log.gz
python3 -m unittest tests.test_confirmed_retry tests.test_rise_probe
python3 -m tools.distant_sim --confirmed-retry
```

1. Check the [controller](../../firmware/confirmed_retry.s) against
   the [two-snapshot replay](../../lab/reference_cost.py). Compare
   the active grid, hold flag, wait age, frozen grids and attempt
   counter after each scan. Verify points, IDs, Home and pulses.
2. Force a replacement with nine approach scans. Check consecutive
   support, a single retry, exhaustion, ages 32 and 33, a new quiet
   run and interruption by Home or a raw point. The first older-only
   pass must leave the published report clear.
3. Score the 61 held starts, 26 cued tap windows and 22 idle starts.
   Inspect the marked A4 return and the Lite gentle and slow pair
   recordings for extra presses or missing releases.
4. For fresh timing data, follow the [reader setup](../reader.md).
   Leave the display and bezel clear. The [fixed program](../../firmware/retry_replay.s)
   expands each 14-grid bank at `0x3600` into 36 scans. Verify the
   recorded grids and report words on each scan before comparing
   the remaining wait polls. The reader reboots after the RAM run.

```sh
./build.sh
python run.py a4lite captures/retry-replay-a4lite.log --held-start retry-replay
```

See the [results](../../FINDINGS.md#166-can-a-retry-recover-a-gentle-hold-without-an-extra-press).

## 167. Check confirmed retry on live input

Replay the [idle check](../../examples/retry-idle-a4lite.log.gz)
and [gesture run](../../examples/retry-lifts-a4lite.log.gz).
The final command needs LLVM and QEMU.

```sh
python3 -m lab.held examples/retry-idle-a4lite.log.gz
python3 -m lab.held examples/retry-lifts-a4lite.log.gz
python3 -m lab.retry_live
python3 -m unittest tests.test_retry_live
python3 -m tools.distant_sim --retry-live examples/retry-idle-a4lite.log.gz examples/retry-lifts-a4lite.log.gz
```

For a fresh run, follow the [reader setup](../reader.md). Keep
the Lite flat with the screen and bezel clear for both idle trials.
Each run loads the bridge into RAM and reboots the reader afterward.

```sh
./build.sh
python run.py a4lite captures/retry-idle-a4lite.log --held-start retry-idle
python run.py a4lite captures/retry-lifts-a4lite.log --held-start retry-lifts
python -m lab.retry_live captures/retry-lifts-a4lite.log
```

1. Wait for **Hold center**. Keep that finger down through startup.
   At **Tap bottom**, tap once with the other hand about 1 cm above
   the bottom edge of the visible display. Leave the bezel clear.
2. Lift both hands at **Lift all**. Follow the next cue at the
   original center spot. The first round uses a gentle hold and
   slow lift. The second asks for one quick tap.
3. In rounds three and four, hold center gently. At **Add bottom**,
   hold the bottom spot too. Slowly lift the named finger, keeping
   the other down until **Lift all**. Keep clear between rounds.
4. Check each [live decision](../../firmware/retry_live.s), point,
   ID and pulse against Python. [Compare with Wait](../../lab/retry_live.py)
   on the same samples and score both against the untouched
   calibration. Count uses of the older grid separately from changes
   in the visible reports.

See the [results](../../FINDINGS.md#167-does-confirmed-retry-match-live-input-on-the-lite).

## 168. Separate the neighbor tests for new and continuing touches

Run the [offline comparison](../../lab/neighbor_gates.py) without a reader.

```sh
python3 -m lab.neighbor_gates
python3 -m lab.neighbor_gates --controls both
python3 -m lab.neighbor_gates --disturbances
python3 -m unittest tests.test_neighbor_gates
```

1. Start from [confirmed retry](#166-check-confirmed-retry-and-time-it-on-the-lite).
   Compare 24 and 20 counts at onset, crossed with 24 and 16 on
   continuation. Apply the limit to the strongest corrected peak
   against both the current and older grids. Leave the eight-scan
   approach rule and secondary peak checks unchanged.
2. Verify the 24 / 24 control against the original replay on both
   readers. Check the [four Lite returns](#167-check-confirmed-retry-on-live-input),
   then all 89 starts. Count split taps, new or lost reports,
   changes to IDs at unchanged positions, release pulses, and
   activity after the last reference crossing. Score the two
   lift orders separately, including missed pairs with only one
   raw peak.
3. Take 96 nonoverlapping 21-scan idle windows per reader. Inject
   Home on the first scan. Subtract 320, 280, 260 and 240 from
   cells 62, 67, 72 and 77 for eight scans. Verify that all four
   received corrections. At the end of the drop, add a zero-,
   one- or two-scan pulse on cell 52. Compare each window with
   its control for new presses and a later final point.
4. Repeat the [earlier disturbance controls](#151-check-the-baseline-when-a-finger-appears)
   at both drop depths on flat and recorded inputs. Keep
   constructed failures separate from untouched idle results.

See the [results](../../FINDINGS.md#168-should-the-neighbor-test-change-after-first-contact).

## 169. Compare missed touches with partial rebounds

Run the [offline replay](../../lab/rebound_shape.py) without a reader.
The first command prints the recorded losses and two flat controls.
The sweep adds the recorded backgrounds.

```sh
python3 -m lab.rebound_shape
python3 -m lab.rebound_shape --sweep
python3 -m unittest tests.test_rebound_shape
```

1. Replay the [Lite held starts](#167-check-confirmed-retry-on-live-input)
   with confirmed retry. Select the missing reference contacts in
   the gentle hold, the tap and the first early release at 574.
   Skip Home and ordinary touch reports. Save the reference before
   the current decision can replace it.
2. Record the corrected peak level, the raw readings and rises at
   the peak and its three fastest rising neighbors, and the best
   rise on any uncorrected neighbor. For comparison require a peak
   of at least 180 and rises of at least 64, 64, 64 and 32.
3. Repeat the two flat false holds with neighbor drops of 144 and
   220. Then use the [four corrected cells](#168-separate-the-neighbor-tests-for-new-and-continuing-touches)
   on 96 idle windows per reader. Try depths of 320/280/260/240,
   520/340/260/240 and 820/320/260/240. Check the corrections before
   measuring the 12 return scans.
4. For each depth, return fully, halfway, three quarters, peak
   first, peak last, unevenly or in two steps. Add 24 then 20 on
   cell 52. Repeat the two-step return with 0 then 24 instead.
   Add four full-return controls at the original depth with no pulse,
   20, 24 or two scans of 24. Count each trial once per outcome,
   including any false report with all four raw values below −64.
5. Compare scans with matching previous screen activity. Report
   the largest absolute difference across the ten measurements.
   Count matches within 64 separately for reported scans, rejected
   scans in the 20 to <24 onset or 16 to <24 continuation range,
   and other rejections. Replay each borderline match from the start
   with the relaxed rule to verify whether it actually reports.

See the [results](../../FINDINGS.md#169-can-a-single-scan-distinguish-a-tap-from-a-rebound).

## 170. Repeat the weak neighbor check

Run the [offline replay](../../lab/rebound_sequence.py) without a reader.

```sh
python3 -m lab.rebound_sequence
python3 -m lab.rebound_sequence --controls
python3 -m lab.rebound_sequence --disturbances
python3 -m unittest tests.test_rebound_sequence
```

1. Start from [confirmed retry](#166-check-confirmed-retry-and-time-it-on-the-lite).
   On a new corrected contact that passes the joint rise test but
   lacks a 24-count uncorrected neighbor, remember the leader and
   every uncorrected neighbor rising by at least 20. Use only the
   existing one-scan grace period. Allow a report if the same
   leader and at least one of those neighbors qualify again on
   the very next scan. Exclude Home and provisional retries. Keep
   ordinary contacts, continuation and secondary checks unchanged.
2. Compare the [Lite tap](#169-compare-missed-touches-with-partial-rebounds)
   on scans 552–555 with a flat two-step return on 26–29. Follow
   fixed electrodes and use each model's own reference from before
   each decision. Check the raw levels and median-adjusted rises.
3. Replay both readers' recorded starts. Compare points, IDs,
   interrupts, tap timing and final releases. Check the fourth Lite
   round separately for the release at 574 and the later pair.
4. Repeat the two original flat false holds and all 5,376 trials
   from Experiment 169. At each of the three drop depths, add four
   two-step variants. On cell 52 add 20 for one, two or six scans
   starting on the second step, then try two scans starting one
   scan later. Compare trials with any false point and count added
   active scans separately.

See the [results](../../FINDINGS.md#170-can-two-weak-scans-confirm-a-tap).

## 171. Wait one scan for full neighbor support

Run the [offline comparison](../../lab/weak_grace.py) without a reader.

```sh
python3 -m lab.weak_grace
python3 -m lab.weak_grace --controls
python3 -m lab.weak_grace --disturbances
python3 -m unittest tests.test_weak_grace
```

1. Use [the repeated weak rise](#170-repeat-the-weak-neighbor-check)
   to save the reference privately. Give the same peak and
   uncorrected neighbor one more scan to reach the normal 24-count
   limit with full joint support. Discard the saved reference on
   that scan whether it qualifies or fails. Give ordinary touches,
   Home, the current reference and existing snapshot retries priority.
2. Compare the Lite tap with flat two-step returns. Check saved
   and used flags, the four fixed electrodes, the uncorrected
   neighbor, reports and pulses. On the eligible scan the printed
   rises use the saved reference, even when the check fails.
3. Replay the 89 recorded starts against confirmed retry. Compare
   tap timing, points, IDs, pairs, interrupt decisions and releases.
4. Repeat both flat false holds and the Experiment 170 sweep. At
   each depth add three two-step returns. Starting at scan 26, add
   0, 20 and 20 counts on cell 52. Follow with 24 for one scan,
   24 for three scans, or 20 then 24. Check whether a late pulse
   can start a contact. Use the test for A4 window 22 to inspect
   the measured rise just before that pulse.

See the [results](../../FINDINGS.md#171-does-waiting-for-a-full-rise-recover-the-tap-safely).

## 172. Compare recovery on identical recordings

Run the [offline audit](../../lab/recovery_audit.py) without a reader.

```sh
python3 -m lab.recovery_audit
python3 -m lab.recovery_audit --device a4lite --detail
python3 -m unittest tests.test_recovery_audit
```

1. Replay the 89 full-grid starts from [Experiment 168](#168-separate-the-neighbor-tests-for-new-and-continuing-touches).
   Use the same signed samples for both models on scans 17–1,041.
   Start each with its own correction history, IDs and release state.
   Check the Five model against the combined fixture. Do not
   reconstruct the extra calibration samples used by v0.2.1.
2. Classify a held start as interrupted if a raw touch closes
   Five's search before correction or expiry. Score idle separately.
   Check every report and interrupt, including the final quiet scan.
   The detail output shows Five, Retry and their differences in order.
   Zero counts are omitted.
3. Use the original tap cues and the separate untouched calibration
   for reference crossings. Score the later hold separately when a
   tap precedes it. For single holds count contiguous report runs
   and reference-active scans missed between the first and last hit.
   Count late points after the last reference crossing separately.
4. On paired returns compare reported IDs with the nearest tracked
   reference peaks on adjacent scans. Count ID differences between
   models separately at unchanged coordinates. When one raw point
   survives alone, count peaks again using shifts from the end of
   the preceding scan. Keep those hypothetical pairs out of the
   reported totals.

See the [results](../../FINDINGS.md#172-what-does-confirmed-retry-improve-after-a-held-start).

## 173. Check a corrected point beside a raw point

Run the [offline comparison](../../lab/mixed_wide.py) without a reader.

```sh
python3 -m lab.mixed_wide
python3 -m lab.mixed_wide --noise
python3 -m lab.mixed_wide --stress
python3 -m unittest tests.test_mixed_wide
```

1. Start from [confirmed retry](#166-check-confirmed-retry-and-time-it-on-the-lite)
   with its own reference and correction history. After an interrupted
   start, preserve the raw coordinate when exactly one point is
   visible. Check for a unique, independently supported corrected
   peak outside its neighborhood.
2. Apply [Wide](#145-compare-spatial-support-for-a-second-finger)
   to new second points. Require a nearby candidate on the preceding
   scan and two supporting directions more than 90 degrees apart.
   Keep the existing continuity check for a previously reported
   position. Assign both IDs together and reject an ambiguous join.
3. Repeat the [89-start audit](#172-compare-recovery-on-identical-recordings).
   Within each uninterrupted reference pair, separate a missed
   join from delay to first detection, internal gaps and early lift.
   Check for reports after the lift. Verify existing coordinates,
   contact activity, Home, cancellation and interrupt decisions on
   every scan.
4. Diagnose remaining mixed misses after replay. Compare eligibility
   against the active reference and the last reading before the return
   cue. Locate the active reference by matching all 140 screen
   readings and score its source with the untouched calibration.
   Never feed the cue or reference labels into tracking.
5. Replay the [recorded controls](#146-replay-recorded-noise-beside-a-bottom-hold)
   with and without a bottom finger. Run all nine disturbance
   profiles from Experiment 145. Count false pairs, lingering
   contacts and ID changes separately.

See the [results](../../FINDINGS.md#173-can-wide-recover-the-missing-second-finger).

## 174. Hold a separate reference for the second point

Run the [comparison](../../lab/mixed_reference.py) offline.

```sh
python3 -m lab.mixed_reference
python3 -m lab.mixed_reference --noise
python3 -m lab.mixed_reference --stress
python3 -m unittest tests.test_mixed_reference
```

1. Repeat [Wide](#173-check-a-corrected-point-beside-a-raw-point)
   on the same 89 starts. Leave confirmed retry and its single-point
   reference alone. Use only the current and preceding samples to
   select a separate grid for measuring a second peak.
2. While a screen point is reported, keep that grid fixed. On blank
   scans try [Margin and Cluster](#133-compare-clear-readings-for-a-second-finger).
   Margin keeps the grid if the highest corrected screen peak is on
   a shifted cell and reaches 116. Cluster additionally requires rises
   of 64 at the peak and two neighbors, and 32 at a third neighbor.
   Otherwise take the ordinary reference. Reset both on a reported
   lift. For Quiet, apply Margin even on that first blank scan.
3. Clear the separate grid and prior confirmation evidence on Home,
   changed corrections or no correction. Verify reset behavior in
   the unit tests. A scan without a candidate breaks confirmation
   even if Quiet keeps its grid.
4. After replay, locate the 508 misses from Experiment 173. Match
   each selected grid to its source using all 140 screen readings.
   Use the untouched calibration to score that source, then check
   whether each missing point qualified for confirmation. Keep the
   pre-cue grid and reference labels out of the detector.
5. Compare joins, gaps, lifts, IDs and every existing position and
   interrupt. Run the recorded controls and all nine disturbance
   profiles. Check for false pairs and lingering reports.

See the [results](../../FINDINGS.md#174-can-a-separate-reference-recover-both-missed-joins).

## 175. Compare neighbor support before and during a join

Run the [arrival comparison](../../lab/mixed_arrival.py) offline.

```sh
python3 -m lab.mixed_arrival
python3 -m lab.mixed_arrival --noise
python3 -m lab.mixed_arrival --stress
python3 -m unittest tests.test_mixed_arrival
```

1. Use [Quiet](#174-hold-a-separate-reference-for-the-second-point).
   Save the drift-adjusted rises on the last scan without an ordinary
   screen point. Keep them through the visible contact. Discard old
   evidence on Home or a correction change.
2. For new points that pass Wide, Before requires a rise of at
   least 24 counts on the same unshifted neighbor before and now.
   Exclude the raw and corrected neighborhoods of the visible
   finger. Either also accepts three consecutive eligible scans
   with wide support at the same peak. Leave tracked points alone.
3. Replay the 89 starts and the 208 recorded controls. Verify
   existing positions and interrupts. Score joins, gaps, lifts and
   IDs. After replay, trace the 508 target scans from Experiment
   173 separately for new, continuing, eligible and unsupported
   points. Use the untouched calibration only for scoring.
4. Run all 2,160 original [disturbances](#145-compare-spatial-support-for-a-second-finger).
   Repeat Band and Local with cell 52 set to 23 or 24 one scan
   before the bottom finger. Separately repeat the last supported
   scan four extra times, with and without the 24-count signal.
   Start checking for lingering pairs after the added scans.
5. Count early interrupts separately from false pairs. Compare
   confirmed retry alone to all three rules. To count distinct
   early inputs, group trials with a premature report by all rows
   preceding the bottom finger, excluding the bottom touch itself.

See the [results](../../FINDINGS.md#175-does-earlier-neighbor-support-distinguish-a-hidden-finger-from-noise).

## 176. Check the shape of a first touch

Run the [comparison](../../lab/plateau.py) offline.

```sh
python3 -m lab.plateau
python3 -m lab.plateau --profiles
python3 -m lab.plateau --noise
python3 -m lab.plateau --disturbances
python3 -m lab.plateau --stress
python3 -m unittest tests.test_plateau
```

1. Start from confirmed retry alone. When a corrected screen
   contact would begin, rank the physical neighbors by corrected
   level. Use the shifts in effect before that scan. Also measure
   the largest rise on an unshifted neighbor against the accepted
   reference, removing the median change across the screen.
2. Compare ordinary publication with Spread. Withhold the first
   recovered report while the peak is less than 64 counts above
   its third-highest neighbor. Retry on each scan until visible.
   Leave ongoing contacts, raw points, Home and the internal
   recovery history alone.
3. Replay the 89 starts and 208 controls. Check reports and
   interrupts on every scan. Score taps, holds, IDs and releases
   against the separate reference after replay.
4. Group [early inputs](#175-compare-neighbor-support-before-and-during-a-join)
   by all readings before the bottom touch. On the final scan,
   lower cells 62, 67, 72 and 77 by zero, one third, two thirds
   and all of the chosen spread, rounding each reduction down.
   Try spreads of 0, 1, 16, 32, 63, 64, 65 and 96. Set cell 52
   to 23, 24 or 25 and add −16, 0 or 16 to every screen cell.
   Compare the two false holds on a flat background separately.
5. Repeat the [rebound trials](#171-wait-one-scan-for-full-neighbor-support)
   and all timing cases from 175. Count early reports separately
   from false pairs. Test a synthetic input matching the five
   measured values of a gentle Lite onset.

See the [results](../../FINDINGS.md#176-can-a-flat-peak-identify-a-false-first-touch).

## 177. Measure quiet readings after a lift

Run the [offline audit](../../lab/quiet_margin.py) on the original
recordings, transferred idle readings and constructed rebounds.

```sh
python3 -m lab.quiet_margin
python3 -m lab.quiet_margin --transfers
python3 -m lab.quiet_margin --synthetic
python3 -m unittest tests.test_quiet_margin
```

1. Replay [89 starts](#172-compare-recovery-on-identical-recordings)
   with confirmed retry. Save the correction and current reference
   before each scan. Label screen or Home activity at 180 using the
   untouched bank only for scoring. Separate clear scans within
   eight scans of contact, those 9–32 scans away and the remainder.
   Within the first group distinguish the final lift from other
   transitions. Count new contacts against the previous report
   across group boundaries.
2. Compute the immediate reporting gap in sensor counts. In
   uninterrupted recovery use the shortfall below 180 on the
   corrected peak. After interruption, compare the raw shortfall
   with the largest unmet requirement on the corrected path.
   The latter requires a peak of 180, drift-adjusted rises of
   64 at the peak and two neighbors, 32 at a third and 24 at
   an uncorrected neighbor. Use the smaller gap. An older grid
   can only arm a later report. Verify that zero gap agrees with
   each screen report. This measures failed checks on that scan,
   without predicting how a changed input would affect the peak
   location or future state.
3. Score [Lite round 1](../../examples/retry-lifts-a4lite.log.gz)
   separately from the return cue onward. Split reference contact
   scans into reported and missed groups.
4. After the final opportunity to add a correction, wait for
   eight consecutive clear scans with no output. Copy this state
   for each idle start on the same device. Restore the idle
   recording's untouched levels, align the first bank by skipping
   zero or one scan, then subtract the held start's offsets for
   each bank. Replay 256 consecutive scans. Verify the corrections
   stay fixed and repeat the summary excluding the first eight
   transferred samples.
5. Repeat the [9,408 rebound trials](#171-wait-one-scan-for-full-neighbor-support)
   with confirmed retry alone. Score false onsets after the
   simulated drop separately from rejected samples.

See the [results](../../FINDINGS.md#177-does-the-panel-report-a-new-touch-after-a-lift).

## 178. Repeat gentle and normal holds on the Lite

Use the same [confirmed retry probe](#167-check-confirmed-retry-on-live-input)
for all four rounds. The only bottom tap comes during startup.

```sh
python3 -m lab.held examples/retry-holds-idle-a4lite.log.gz
python3 -m lab.retry_holds
python3 -m unittest tests.test_retry_holds
python3 -m tools.distant_sim --retry-live examples/retry-holds-idle-a4lite.log.gz examples/retry-holds-a4lite.log.gz
```

For a fresh recording, follow the [reader setup](../reader.md).
Keep the display and bezel clear for both idle trials. Wait for
the reader to reboot before starting the gesture run.

```sh
./build.sh
python run.py a4lite captures/retry-holds-idle-a4lite.log --held-start retry-idle
python run.py a4lite captures/retry-holds-a4lite.log --held-start retry-holds
python -m lab.retry_holds captures/retry-holds-a4lite.log
```

1. At **Hold center**, hold normally through startup. Keep holding
   at **Tap bottom** and use the other hand to tap once about
   1 cm above the bottom of the visible display.
2. At **Lift all**, take both hands off. At **Hold gently** or
   **Hold normally**, return one finger to the same center spot.
   Keep still until **Slow lift center** and leave the reader clear
   until the next round. The order is gentle, normal, normal, gentle.
3. [Replay](../../lab/retry_holds.py) every report, ID, retry decision
   and interrupt. Compare with the first gentle hold in Experiment 167.
   Score from the return cue through the quiet tail. Count a gap
   only for reference-active misses between the first and last hits.
   Separate continuing reports from new contacts after the final
   reference crossing.
4. Compare median reference positions and peak levels before the
   bottom cue and between the return and lift cues, using only scans
   above the screen threshold. Replay the five-scan rule on the
   same 16-scan calibration as in [Experiment 172](#172-compare-recovery-on-identical-recordings).

See the [results](../../FINDINGS.md#178-does-a-gentle-hold-split-again-on-the-lite).

## 179. Test abrupt returns against the saved grid

Run this [offline comparison](../../lab/abrupt_retry.py) without a reader.

```sh
python3 -m lab.abrupt_retry
python3 -m lab.abrupt_retry --audit
python3 -m lab.abrupt_retry --stress
python3 -m unittest tests.test_abrupt_retry
```

1. Compare confirmed retry with one change. If a corrected peak
   jumps directly from below 116 to at least 180 on a shifted cell,
   allow the same older snapshot as for a gradual approach.
   Preserve raw and Home priority, the two-attempt limit, the
   32-scan source lifetime and confirmation before publication.
2. Print report intervals and the rises at the peak, second and
   third strongest neighbors and strongest uncorrected neighbor.
   Check against 64, 64, 32 and 24 counts respectively. Separately
   search all quiet scans within the age limit for two consecutive
   passes at onset. Never feed this diagnostic search into replay.
3. With `--audit`, replay the [89 earlier starts](#177-measure-quiet-readings-after-a-lift)
   and the [six new starts](#178-repeat-gentle-and-normal-holds-on-the-lite).
   Compare coordinates, IDs and interrupts. Check for activity
   without a reference contact and for missing releases.
4. With `--stress`, repeat the 49 rebound patterns per idle window.
   Then move the simulated Home pulse 12 scans earlier and extend
   the four-electrode drop by 12 scans. Keep the same 12 return
   samples. The first window of each of four idle recordings lacks
   an earlier prefix, leaving 188 of 192 windows for the long test.
   Count newly affected trials separately from additional reports.

See the [results](../../FINDINGS.md#179-can-the-saved-quiet-grid-recover-an-abrupt-hold).

## 180. Compare reader gestures after held starts

Run the [reader comparison](../../lab/reader_comparison.py) offline.

```sh
python3 -m lab.reader_comparison --detail
python3 -m lab.reader_comparison --stress
python3 -m unittest tests.test_reader_comparison
```

1. Replay the [same 95 starts](#179-test-abrupt-returns-against-the-saved-grid)
   with Five, Confirmed and Abrupt. Check every interrupt through
   release. Use the original cue boundaries, including separate
   tap and hold windows for the first two secondary-pairs trials.
2. Follow one screen ID from press to lift. Cancel on a second
   point, cancellation flag or ID change and wait for clear. A
   surviving finger cannot start a fresh gesture until then.
   This models the screen path of Biblionaut's `Gslx680::Read`
   with every report delivered. Exclude the startup interruption
   itself from the return counts.
3. Count a hit when a reader contact overlaps a scan above the
   untouched threshold. Count extra presses within a cue window
   even when the reference briefly falls below threshold. Check
   for continued contact and new presses after the last crossing
   separately. For the center and bottom cues, flag adjacent
   reports that cross y = 640 with the same ID.
4. Repeat the 20-scan drops from Experiment 179. Score each
   12-scan return without adding a release at the end. Report
   an unfinished contact separately from a press followed by a lift.

For an independent check, we passed the same reports through
Biblionaut's C++ driver at commit `0931127f` using a simulated
I²C port. Across 285 streams and 292,125 scans, all 581 screen
presses and their lift or cancellation indices matched. This
check excluded movement filtering, bus timing and UI actions.

See the [results](../../FINDINGS.md#180-which-recovery-rule-should-the-reader-try).

## 181. Run the packed reader candidate in QEMU

Use Python 3.10 or newer, `llvm-mc`, `llvm-objcopy` and `llvm-nm`
on PATH. The last two commands also need `qemu-system-sparc`.
Run from the repository root without a reader, ESP-IDF or OEM files.

```sh
python3 -m unittest tests.test_reader_candidate
python3 -m tools.reader_candidate
python3 -m tools.reader_sim
python3 -m tools.reader_sim --all
```

The [builder](../../tools/reader_candidate.py) writes
`build/candidate/confirmed_retry.bin`. This is the touch controller
program in numbered I²C pages. Keep it out of ESP flash. The
[release builder](../../tools/release.py) still uses `combined.s`.

1. Assemble [confirmed retry](../../firmware/confirmed_retry.s)
   in the checkout and again with only the candidate sources.
   Check page order, word byte order, padding, the window-zero
   entry and the absence of timing and fixed-input options.
2. The [simulator](../../tools/reader_sim.py) unpacks those exact
   pages. QEMU uses a sparse 4 GiB guest address space to reach
   the high device registers. It starts a LEON3 CPU without a
   board or network interface. The test uses execution breakpoints
   over private pipes and leaves the instructions intact.
3. Seed [register window 3](../../REVERSE_ENGINEERING.md#startup-register-window)
   and stale recovery state. Check window zero at the scan loop.
   Advance the index through two warm-up changes and 16 calibration
   scans. Vary the minimum and second-lowest positions by electrode.
   Check all 141 stored values per bank and require no early
   signature, heartbeat or interrupt.
4. Starting at scan 17, add signed inputs to each simulated bank's
   baseline. Check B0 and B4, decode the complete 24-byte report,
   and compare the GPIO assertion and return to low with the
   [Python model](../../lab/confirmed_retry.py) after each scan.
5. The quick run covers one protocol sequence and seven retry
   fixtures. The full run covers the protocol, all fixed controls
   and the [95 recorded starts](#180-compare-reader-gestures-after-held-starts).
   Replay the recorded differences after synthetic calibration.
   This does not reproduce the original analog calibration samples.

See the [results](../../FINDINGS.md#181-does-the-packed-reader-candidate-match-replay).

## 182. Run the reader candidate on the Lite

Follow the [reader setup](../reader.md) and rebuild the RAM bridge
with `./build.sh`. Keep the screen and bezel clear for each startup.
Run the second command only after the first passes. Each command
records about 28 seconds and reboots the reader.

```sh
python run.py a4lite captures/candidate-idle-a4lite.log --candidate idle
python run.py a4lite captures/candidate-touch-a4lite.log --candidate touch
```

Follow the printed prompts. Hold the center with your left hand.
Add a finger on the right, lift only that finger, then lift the
center finger. Finally hold and release the Home spot halfway
across and halfway down the unmarked bezel below the display.

1. Before loading the bridge, [check](../../lab/candidate_live.py)
   the [candidate digest](../../tools/reader_candidate.py) and
   require exactly one copy of those bytes in the ESP32 image.
   Use the regular program without fixed inputs or tracing.
2. Time the GPIO3 reset, preparation and upload at 100 kHz.
   Listen on GPIO9 during calibration. Require matching consecutive
   B0/B4 reads at scan 17 and again after the final slot is complete.
3. Check 1,512 consecutive 24-byte reports against their slots,
   including finger assignments, Home and the scan wait counter.
   Require no correction before the recovery window closes at 1,041.
   Reject any idle activity, cancellation, missing or extra pulse.
   Check one pulse per active scan and one on the first clear scan.
4. [Replay the logs](../replay.md#reader-candidate-on-the-lite)
   to check the contact order, cue intervals and timings.

See the [Lite results](../../FINDINGS.md#182-does-the-reader-candidate-work-on-the-a4-lite).

## 183. Repeat the reader check on the marked A4

Use the [same bridge and procedure](#182-run-the-reader-candidate-on-the-lite).
Keep the marked A4 clear for the entire idle run and until the
first prompt in the gesture run. Use the marked Home button for
the final hold.

```sh
python run.py a4 captures/candidate-idle-a4.log --candidate idle
python run.py a4 captures/candidate-touch-a4.log --candidate touch
```

[Replay both readers](../replay.md#reader-candidate-on-the-marked-a4)
and compare the first heartbeat, upload time, median report
interval and pulses on the first clear scan after each release.
The number of active scans depends on how long each hold lasted.

See the [marked A4 results](../../FINDINGS.md#183-does-the-marked-a4-match-the-lite).
