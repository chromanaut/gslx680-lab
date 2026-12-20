# Home and the bottom bezel

[Experiment index](README.md#home-and-the-bottom-bezel) · [Offline replay](../replay.md) · [Reader setup](../reader.md)

All runs use the counter build without an OEM backup.
Run commands from the repository root.

> Before a hardware run, [test the connection](../reader.md#1-test-the-connection-with-the-sparc-counter). Keep USB connected and skip the ESP-IDF flash commands.

## 33. Separate the A4 Home sensor from the bottom row

Use the counter build without a backup. The fixed-baseline diagnostic records the strongest screen
signal and the difference on channel 140 on every scan, including when the other signal wins.
Start with the non-Lite A4 and leave it untouched for the first recording.

```sh
python run.py a4 captures/a4-bezel-idle.log --drift 10
python run.py a4 captures/a4-bezel-touch.log --drift 64
python3 -m lab.drift captures/a4-bezel-touch.log --contacts
```

Wait for **Recording** before touching the reader. Leave a clear gap between gestures.

1. Tap Home three times, then hold Home and lift.
2. Tap the bottom screen row just above Home three times.
3. Slide from the center down to Home and lift. Slide from Home up to the center and lift.
4. Hold Home. Add a second finger at screen center. Lift the screen finger first, then release Home.

Each contact line covers consecutive non-clear scans. A switch is a change of reported region within
that interval. The overlap count includes scans where both signals reached 180, even if a single
finger caused both. Use `--around SCAN` to inspect individual channels. [Our results](../../FINDINGS.md#33-does-home-use-the-same-channel-on-the-a4-and-lite)
compare both models and show why a switch does not establish a second touch.

## 34. Report Home and the screen independently

Use the counter build without a backup on the non-Lite A4. Keep the reader untouched for the
idle run. Start the second command with both regions clear and wait for **Recording**.

```sh
python run.py a4 captures/a4-independent-bezel-idle.log --bezel 15
python run.py a4 captures/a4-independent-bezel-touch.log --bezel 64
python3 -m lab.drift captures/a4-independent-bezel-touch.log --contacts
```

1. Tap Home twice, then tap the glass just above Home twice. Leave gaps between taps.
2. Slide from center down to Home and lift. Slide from Home up to center and lift.
3. Hold Home, add a finger at screen center, then lift the screen finger first. Release Home.
4. Hold the center, add a finger on Home, then lift Home first. Release the center.

Look for zero idle reports and one region per tap. During each combined hold, the first region
should stay active throughout. The second should appear once and disappear once. Both counts
include simultaneous scans. Use `--around SCAN` to see the point and bezel flag together.

For contacts with overlap, **winner changes** counts how often the stronger region changed
(bezel wins ties). **Region changes** counts changes to the set of regions at or above 180.
Both exclude the initial press and final release. You can compare these counts on the recordings
from experiments 33 and 34. Only the [new format](../../REVERSE_ENGINEERING.md#independent-bezel-report)
preserves a screen point when the bezel wins.
[The A4 results](../../FINDINGS.md#34-can-the-controller-report-home-and-a-screen-point-together)
include both orders of contact and both slide directions.

## 35. Distinguish Home presses from slides

Use the same counter build as [experiment 34](#34-report-home-and-the-screen-independently). On the Lite, touch the unmarked bezel below the
middle of the screen where the A4 has its Home symbol. Leave the reader clear for the idle run.

```sh
python run.py a4lite captures/lite-home-idle.log --bezel 12
python run.py a4lite captures/lite-home-touch.log --bezel 69
python3 -m lab.drift captures/lite-home-touch.log --contacts
python3 -m lab.home captures/lite-home-touch.log
```

Wait for **Recording** on the second run. Lift fully between gestures.

1. Tap the bezel twice, then tap the glass just above it twice.
2. Slide slowly from the center onto the bezel. Lift, then slide back up from the bezel.
3. Repeat both slides quickly.
4. Hold the bezel and add a finger at screen center. Lift the screen finger first, then the bezel finger.
5. Hold the center and add a finger on the bezel. Lift the bezel finger first, then the screen finger.

[Replay](../../lab/home.py) shows each bezel interval and the decision on release. Expect four Home actions
(two taps and two combined holds), four cancelled slides and no actions from the screen taps.
The [recorded results](../../FINDINGS.md#35-can-a-reader-distinguish-home-presses-from-slides) also cover
the A4 and simulated missed reports. Run `python3 -m unittest tests.test_home` to repeat those checks.

## 36. Recover the bezel and screen after a held start

Use the counter build without a backup. Leave the A4 clear throughout the idle test and until
the first hold prompt in the second test. The idle check takes about two minutes.

```sh
python run.py a4 captures/combined-idle.log --held-start combined-idle
python run.py a4 captures/combined-touch.log --held-start combined-touch
python3 -m lab.held captures/combined-touch.log
```

Follow the terminal prompts. Hold Home through the first restart and lift when prompted.
Hold the center with one finger. Add a finger on Home, release Home first, then lift both.
The second trial reverses the roles. Keep each position until the next prompt.

Look for 30 clean idle starts and two clean gesture trials. Each needs a correction in the
held region, no reports before the new press and one continuous report from the other finger
as the recovered contact appears and disappears.

[The A4 results](../../FINDINGS.md#36-does-lift-recovery-work-with-independent-home-reports)
show the signals before and after correction.

## 37. Check the same recovery program on the Lite

Use the [experiment 36](#36-recover-the-bezel-and-screen-after-a-held-start) build. Hold the Lite upright and aim along its vertical centerline.
The bottom edge of the visible e-ink rectangle separates the display from the bezel.

```text
│          Display          │  Just inside the visible area
├───────── Boundary ────────┤  On the line itself
│        Home button        │  Halfway down the bottom bezel
└───────────────────────────┘  Bottom of the reader
```

**Home button** means the spot where the A4 has its mark. The Lite has no mark.
**Screen center** in the startup prompts means the middle of the whole screen.

```sh
python run.py a4lite captures/lite-combined-idle.log --held-start combined-idle
python run.py a4lite captures/lite-combined-touch.log --held-start combined-touch
python run.py a4lite captures/lite-combined-boundary.log --held-start combined-edge
python run.py a4lite captures/lite-combined-center.log --held-start combined-center
```

1. Keep the Lite clear throughout the idle run. Expect 30 clean starts.
2. Wait for the prompts and follow the two holds in [experiment 36](#36-recover-the-bezel-and-screen-after-a-held-start). Each trial should produce
   one Home action on release. The replay prints the returning finger's peak before and after correction.
3. For the placement test, wait for **Recording**. Hold Home button, boundary and display in that order.
   Hold each for roughly five seconds and lift for three seconds between holds. Repeat the sequence
   once, then leave the reader clear for the rest of the minute.
4. The last command repeats just the screen-center startup. Aim for the center of the Home button
   area when prompted to hold Home.

Run `python3 -m lab.held captures/lite-combined-touch.log --compare` to compare the recorded Home
decision with an offline filter. The final score always uses the original reports.
[The Lite results](../../FINDINGS.md#37-does-the-lite-recover-both-regions) include the cancelled press and the retry.
