# Coordinates and finger IDs

[Experiment index](README.md#coordinates-and-finger-ids) · [Offline replay](../replay.md) · [Reader setup](../reader.md)

Experiments 45 and 46 run offline. Use the counter build to repeat 47 and 48 on a reader.
Run commands from the repository root.

> Before a hardware run, [test the connection](../reader.md#1-test-the-connection-with-the-sparc-counter). Keep USB connected and skip the ESP-IDF flash commands.

## 45. Follow two fingers through a change of strength

Use the saved Lite gestures. This experiment needs only Python and a browser.

```sh
python3 view.py examples/peaks-touch.log.gz fingers.html
python3 -m unittest tests.test_tracking
```

Open `fingers.html` and press **Play**. Under **Markers**, switch between **Finger IDs**
and **Signal strength**. The controller's reported point can jump to the stronger finger
while the numbered rings follow their previous positions. At 39.94 seconds the right finger
lifts and the left keeps ID 1. Select **Grid only** to read the numbers under the markers.

[Results](../../FINDINGS.md#45-can-we-keep-finger-ids-when-the-stronger-contact-changes)
cover seven intervals in four recordings. The IDs are calculated offline.

## 46. Test crossings, merges and ambiguous lifts

Run the simulation from the lab root with Python 3.10 or newer. No reader is required.

```sh
python3 -m lab.crossings --html crossing-replay.html
python3 -m unittest tests.test_crossings
```

Open `crossing-replay.html` locally. Switch between **Pass through** and **Reverse**
at sample 13. The simulated fingers end on opposite sides in the two cases, yet the
tracker saw exactly the same input. Compare **Two rows** with **Half-row shift**
to see how grid alignment changes the result.

The terminal summarizes 144 trials per gesture. The replay offers a clean signal and
one illustrative Lite background. [Results and assumptions](../../FINDINGS.md#46-when-do-finger-ids-become-ambiguous)
explain the difference between a match at the end and continuous tracking.

## 47. Verify both coordinates on the controller

Check a saved A4 or Lite run with Python alone. Each command verifies the ordinary
report, peak order and both screen coordinates against the signed channel readings.

```sh
python3 -m lab.dual examples/dual-fixed-a4.log.gz
python3 -m lab.dual examples/dual-idle-a4lite.log.gz
python3 -m unittest tests.test_dual
```

To repeat on a reader, run `./build.sh` from the lab root. Keep the panel and bezel
clear and let the reader reboot between commands. Substitute `a4` for `a4lite` on the A4.

```sh
python run.py a4lite captures/dual-fixed-a4lite.log --dual-replay 15
python run.py a4lite captures/dual-idle-a4lite.log --dual 12
```

The first run cycles through 16 fixed grids on the chip. All 16 must appear in
the log. The second uses live readings. Expect only **0 points** for an untouched
screen. [Results](../../FINDINGS.md#47-can-the-controller-calculate-both-screen-coordinates)
include the saved runs from both readers.

## 48. Track finger IDs on the controller

Check the saved replay with Python alone. The verifier compares the input points
and each assignment with the offline tracker in time order.

```sh
python3 -m lab.ids examples/ids.log.gz
python3 -m unittest tests.test_ids
```

To repeat on an A4 or A4 Lite, run `./build.sh` and use the matching device name.
The controller reads fixed coordinates from RAM. No gestures are needed.

```sh
python run.py a4lite captures/ids-a4lite.log --ids
```

Expect **2,144 matches**, including seven cases where both trackers declined to
assign IDs. [Results](../../FINDINGS.md#48-can-the-controller-keep-finger-ids) explain
why the tracker can still swap fingers when samples are missing.

## 184. Measure swipe continuity on the Lite

Follow the [reader setup](../reader.md) with the same candidate
as [Experiment 182](startup.md#182-run-the-reader-candidate-on-the-lite).
Keep the Lite flat and clear during the idle run and between cues.

```sh
python run.py a4lite captures/candidate-swipe-idle-a4lite.log --candidate idle
python run.py a4lite captures/candidate-swipes-a4lite.log --candidate swipes
python run.py a4lite captures/candidate-flicks-a4lite.log --candidate flicks
```

Each gesture command starts the controller three times for normal,
quick and light strokes. Follow the four printed cues each time.
Start just inside the named edge, aligned with the middle of the
screen. Swipe across the display or, for a flick, move about 2–3 cm
and lift while moving. Use one finger and lift before the next cue.

[Replay the logs](../replay.md#swipe-continuity-on-the-lite) and
look for one continuous screen contact per cue and one release.
Check even single-scan clear gaps, extra IDs, cancellations and
Home overlaps separately. A Home overlap can occur without a gap.

See the [swipe results](../../FINDINGS.md#184-do-swipes-split-on-the-a4-lite).

## 185. Record downward swipes across the full grid

Use the [reader setup](../reader.md) and build the RAM bridge.
Place the marked A4 flat and leave the screen and Home clear for
the first command. Wait for both quiet windows and a reboot.

```sh
python run.py a4 captures/swipe-grid-idle-a4.log --held-start retry-idle
python run.py a4 captures/swipe-grid-a4.log --held-start retry-swipes
python -m lab.swipe_grid captures/swipe-grid-a4.log
```

Follow four cues per start, three starts total. **Every stroke begins
just inside the top edge.** Center is directly above Home. Start left
or right about a fingertip width to that side of center. Swipe straight
down at normal menu speed to just past halfway and lift. Wait for
the next cue. The screen stays still.

The instrumented retry program records all 140 screen differences,
Home, tracked positions and the interrupt decision. Each block has
a 32-scan clear reference and 1,025 scans after a fresh calibration.
[Replay](../replay.md#full-grid-swipes-on-the-marked-a4) checks scan
order, tracked reports and pulses. Use one finger with no Home
contact or baseline corrections. Count every clear run between the
first and last screen reports in each cue window, including single
scans. Compare the peak to the strongest of its eight neighbors.

Project contact with separate start and continuation cutoffs.
After a clear scan the start cutoff applies again. Compare final
scan numbers with the original reports and count new runs starting
after the original last report. Do not infer actual lift time from
the last threshold crossing.

See the [results](../../FINDINGS.md#185-why-do-downward-swipes-split-on-the-marked-a4).

## 186. Replay swipe continuation against lifts and retaps

[Replay the recordings](../replay.md#swipe-continuation-and-release)
with Confirmed recovery and ID assignment unchanged. Only fill a
clear report following a single ID 1. Block continuation after Home,
cancellation, a pair or ID 2 until clear. Recompute the interrupt on
every active scan and the first clear scan. Added points feed only
the continuation rule, never the recovery model or ID assignment.

- **Peak** accepts the strongest screen electrode at 100–179 and
  uses its ordinary centroid. A new contact still needs 180.
- **Near** also requires one of the eight neighbors to reach 64
  and a step of at most one electrode pitch (64 units).
- **Motion** adds at least 32 units from the landing and at least
  16 units in the current or preceding step. Measure each distance
  by the larger absolute axis change. After a recovered report,
  wait for clear before using uncorrected samples again.

For the 12 marked A4 swipes, check the original active scans
against the recording. Count gaps separately from later endpoints.
Compare reports and interrupts on 26 idle and 69 held starts across
both readers. Replay the same 69 trials again relative to the paired
untouched calibration. These are controls on the same samples.

For the older `second-retaps` logs, count scans from the first peak
below 100 during the original clear interval to the next touch.
Only 20 channels are available, so this checks the cutoff alone.

See the [results](../../FINDINGS.md#186-can-motion-keep-swipes-continuous-without-joining-taps).

## 187. Test continuation on new swipes and immediate taps

Use the [reader setup](../reader.md) and build the RAM bridge.
Leave the Lite flat with the screen and bezel clear for both idle
starts. Allow the reader to reboot between commands.

```sh
python run.py a4lite captures/swipe-holdout-idle-a4lite.log --held-start retry-idle
python run.py a4lite captures/swipe-paced-a4lite.log --held-start retry-paced
python -m lab.swipe_holdout captures/swipe-paced-a4lite.log
python run.py a4lite captures/swipe-right-a4lite.log --held-start retry-right
```

Use one finger. Start just inside the midpoint of the named edge.
The order is top, left, bottom, right for each set. Lift after
each movement and wait for the next cue.

1. Swipe to the center.
2. Flick about an inch toward the center.
3. Swipe to the center, lift and immediately tap there once.

For the final command repeat only the flick from the left four times.
The paced run gives two cues per 1,025-scan start, 480 scans apart.
Verify recorded positions, IDs and interrupts and replay the frozen
[Motion rule](tracking.md#186-replay-swipe-continuation-against-lifts-and-retaps)
from calibration. Count runs and clear scans in each gap before and
after projection. Compare the final report index and count consecutive
steps over one pitch on either axis. Fast motion alone can exceed a
pitch. Check the path before inferring a change of finger.

Keep the four-cue pilot separate. Some gestures crossed cue boundaries,
so [replay](../replay.md#swipes-followed-by-taps) scores whole blocks.
An unrecorded gesture gives no evidence about detection.

For a controlled stress test, take each marked A4 stroke from Experiment
185 through its final original report and retain one to seven subsequent
scans. Replace the rest with a four-scan tap at 300 on one electrode
and two clear scans. Use the electrode nearest the last projected point
and, separately, the upper left corner. Require an isolated tap under
the original rule. Score a merge if projection removes every intervening
clear report. These constructed inputs test boundaries, not human timing.

See the [results](../../FINDINGS.md#187-can-a-swipe-swallow-the-next-tap).

## 188. Check the return from weak to strong contact

[Run the offline comparison](../replay.md#strong-returns-after-weak-contact)
on the existing marked A4 strokes, paced Lite gestures, rightward
repeats and pilot blocks. Keep the pilot grouped by block and the
possible bounce separate from the marked A4 continuity score.
Reuse the [168 constructed taps](#187-test-continuation-on-new-swipes-and-immediate-taps)
at exactly the same scans and positions for all rules.

Start with Motion and vary only its maximum number of consecutive
weak points. In a separate comparison leave Motion uncapped and
hold each output for one scan. Compare the next ordinary ID 1
with the pending weak point. Allow a step up to 64 on each axis.
Try the distance check alone and with a maximum increase in peak
strength of 64, 90, 128 or 180. These span the noise floor, half
the onset level, twice the floor and the onset level.

On rejection, emit a release pulse in place of the unpublished
weak point. Start new motion history at the strong point and keep
it for the next output, even for a one-scan tap. Keep pair, Home,
cancellation and recovery handling intact. Require a quiet tail,
clock out the last report and remove the initial silent slot for
scoring. Test the actual delayed sequence separately.

Count each lost tap boundary and check that separated taps have
a release pulse. For nearby merges under Motion, vary just the
return peak using the four first-tap readings from the paced Lite
run. This tests the predicate at fixed geometry, without splicing
raw grids from different panels.

See the [results](../../FINDINGS.md#188-can-a-strong-return-distinguish-a-tap-from-a-swipe).

## 189. Test release delivery between a swipe and a tap

Run `retry-idle` then `retry-delivery` on the Lite in RAM. Discard
an incomplete idle capture if the recorder flags a stale scan.
For every cue start just inside the left edge at mid-height and
swipe right to center. For Glide, ease pressure as you approach
center, keep contact until you stop, then lift once. For Retap,
lift at center and immediately tap there once. Alternate the
order in successive blocks. Check the reports, IDs and pulses
against the recorded grids before applying either rule offline.

Cross each glide with each retap from this Lite. Keep the original
stroke through one to seven clear scans. Replace the rest with the
tap's active grids at their recorded positions and two empty grids.
These are baseline-relative samples from separate windows. No
addition, relocation or pressure matching. Repeat with the
[marked A4 inputs](#187-test-continuation-on-new-swipes-and-immediate-taps).

Compare Motion with the [one-scan buffer](#188-check-the-return-from-weak-to-strong-contact)
at a rise limit of 90. Align reports to input scans for scoring.
Deliver every active report. Read either the first clear or the
following scan, which may already contain the next touch. As a
control, alternate IDs on successive published contacts before
dropping the first clear. Count a tap only if the reader starts
a new contact on its first scan and sees a lift. Score joined
contacts and cancellations separately. Check the scan numbers
from the older suppressed-interrupt runs independently.

See the [results](../../FINDINGS.md#189-can-a-release-get-lost-between-a-swipe-and-a-tap).

## 197. Replay weak taps after downward swipes

Run the [offline comparison](../replay.md#weak-taps-after-downward-swipes)
first. To repeat on the marked A4, use the [RAM bridge](../reader.md)
with the counter build. Leave the screen and Home clear for both idle
windows and wait for the reboot before recording gestures.

```sh
python run.py a4 captures/idle.log --held-start retry-idle
python -m lab.held captures/idle.log
python run.py a4 captures/weak.log --held-start retry-weak
python -m lab.swipe_weak captures/weak.log
```

Start each of eight strokes just inside the top edge. Middle is
directly above Home. Left and right are about a fingertip width
either side of that line. Swipe straight down to mid-screen,
lift and immediately tap the endpoint gently. Keep clear between
cues. If the recorder flags a stale scan, repeat the capture.

Check the recorded reports and pulses before changing any timing.
Compare the [buffered rise limit of 90](#188-check-the-return-from-weak-to-strong-contact)
with an additional limit of 128 on the rise in local weight. Sum
the excess above 64 at the strongest screen electrode and its
neighbors, centering each scan independently. Both rules delay
all reports by one scan. Align by input scan and deliver every
pulse, including the first clear.

For each of the 18 weak extensions after the last ordinary point
in Experiment 185, keep the stroke through that scan. Append
each tap's active grids followed by two empty scans. Repeat
after shifting the entire tap by whole electrode pitches so its
first point lands within half a pitch of the weak point on each
axis. Fill uncovered cells with zero and reject clipping above
64. Keep Home unchanged. Finally try just the first scan of each
new **swipe** in place of an aligned tap to probe weaker onsets.

See the [results](../../FINDINGS.md#197-can-neighboring-electrodes-distinguish-a-weak-tap).

## 198. Compare tap onsets with swipe returns

Start with the [offline replay](../replay.md#tap-onsets-and-swipe-returns).
To collect fresh taps, use the [counter build in RAM](../reader.md)
on the marked A4. Leave the screen and Home clear for both idle
windows and wait for the reboot.

```sh
python run.py a4 captures/tap-idle.log --held-start retry-idle
python -m lab.held captures/tap-idle.log
python run.py a4 captures/tap-onsets.log --held-start retry-taps
python -m lab.swipe_tap_onsets captures/tap-onsets.log
```

Tap the center once per prompt and lift fully. Alternate groups
of six gentle and six normal taps, twice. Keep each group intact
because a touch can cross a cue boundary. Check the reports, IDs
and pulses against the recorded grids. List consecutive signals
at or above 100 for inspection, including those that never reach
the ordinary onset of 180. Only use complete reported contacts
for the new replay inputs.

Compare with the four paced and four delivery retaps on the Lite.
Separately reconstruct the six gentle taps per device from the
[marked A4](../../examples/grid-onsets-a4.log.gz) and
[Lite](../../examples/grid-onsets-a4lite.log.gz) held starts.
Use each bank's untouched reference to find one contiguous contact
after the tap cue. Check both lift-only controls per reader.

Repeat the [18 swipe endings](#197-replay-weak-taps-after-downward-swipes)
at recorded positions and after alignment. Hold the distance, peak
rise and local weight rise limits fixed at 64, 90 and 128. Compare
each joined tap with the ten returns inside interrupted swipes.
Check whether any one continuation equals or exceeds that tap on
all three measures. If another ordinary point immediately follows,
measure its weight relative to the same last weak scan.

See the [results](../../FINDINGS.md#198-can-tighter-limits-preserve-both-taps-and-swipes).

## 199. Test movement direction on weak returns

Use the [offline replay](../replay.md#direction-at-a-weak-return).
No device or firmware build is needed. Keep the
[Experiment 198 inputs](#198-compare-tap-onsets-with-swipe-returns),
one-scan buffer and limits of 64 for movement, 90 for peak rise
and 128 for local weight rise. Change only the decision to accept
an ordinary point after a weak one.

Measure two consecutive steps. The first ends at the pending
weak point and the second ends at the ordinary point. Use the
last step even if several weak points have already been added.
Compare three checks with the existing weight rule.

- **Forward** requires a turn of less than 90°.
- **Cone** allows a turn of at most 45°. The dot product must
  equal or exceed the absolute cross product.
- **Guarded** applies Cone only when each step covers at least
  16 units along one axis, the quarter-pitch movement threshold
  already used by Motion.

A zero-length step supplies no direction. Fall back to the weight
rule in that case. On rejection, publish a lift in the pending
slot and start a new contact on the ordinary point. Check the
reader receives that lift and preserves the tap onset.

Require the same aligned reports and pulses as Motion across
12 marked A4 strokes and 27 Lite windows. Separately test angle
sensitivity on the ten actual returns. Move only the pending
coordinate to each of its eight immediate neighbors, one unit
in either or both axes. Keep the signal and distance decisions
fixed. Count how often the direction check alone changes.

See the [results](../../FINDINGS.md#199-can-direction-separate-a-tap-from-a-continuing-swipe).
