# Two-finger detection, noise and scan timing

[Experiment index](README.md#two-finger-detection-noise-and-scan-timing) · [Offline replay](../replay.md) · [Reader setup](../reader.md)

Each experiment starts with an offline replay. Use the counter build to collect new data.
Run commands from the repository root.

> Before a hardware run, [test the connection](../reader.md#1-test-the-connection-with-the-sparc-counter). Keep USB connected and skip the ESP-IDF flash commands.

## 38. Find two fingers on the screen

For a hardware-free replay, open `two-finger.html` from the [heatmap examples](../replay.md#heatmaps). Under **Closest pair**
select **57.64 s** and scrub through the pinch. Set **Markers** to **Signal strength**.
The green ring follows the controller's single point. The cyan ring shows the additional peak calculated offline. The colors can switch fingers.

To collect your own samples, use the counter build without a backup. Keep the Lite clear during
the idle recording. Wait for **Touch now** on the second run.

```sh
python run.py a4lite captures/two-finger-idle.log --coordinates 10
python run.py a4lite captures/two-finger-touch.log --coordinates 70
python3 view.py captures/two-finger-touch.log build/my-two-finger.html
```

Stay inside the visible display. Hold each position for a few seconds and lift between gestures.

1. Hold the left side, add a finger on the right at the same height, then lift the left finger first.
2. Hold near the top center, add a finger near the bottom center, then lift the bottom finger first.
3. Hold two fingers diagonally apart at upper left and lower right.
4. Start wide across the middle. Slowly pinch until your fingertips meet, then spread them apart
   again without lifting.

The viewer prints intervals with two peaks and how often those peaks share one connected region.
[The Lite results](../../FINDINGS.md#38-can-the-screen-resolve-two-fingers) explain the difference.

## 39. Measure the idle cycle

Play `common-idle.html` from the [heatmap examples](../replay.md#heatmaps). The dots show the screen median over four
cycles, with the latest sample on the right. Under **Screen cells**, choose **Subtract screen median**
to see what remains. This changes only the displayed grid. Channel 140, the markers and the
reported peak stay as recorded. The menu needs a single scan per sample (`--coordinates` or `--peaks`).

Compare applying the correction before detection with applying it only to the coordinate weights.

```sh
python3 -m lab.common_mode --idle examples/common-idle.log.gz examples/two-finger-idle.log.gz
python3 -m lab.common_mode --hold 6 12 examples/common-touch.log.gz
python3 -m lab.common_mode examples/two-finger-touch.log.gz examples/controller.log.gz
```

To repeat on the A4, leave the reader clear for the first run. On the second, wait for **Touch now**.

```sh
python run.py a4 captures/common-idle.log --coordinates 15
python run.py a4 captures/common-touch.log --coordinates 52
```

Hold the center lightly, lift, then tap it three times with pauses. Hold and release Home.
Slide from the center to Home, lift, then slide from Home to the center. For your own recording,
adjust `--hold` to cover just the first hold in seconds.
[The results](../../FINDINGS.md#39-should-we-subtract-the-screen-median) include two borderline touch starts.

## 40. Compare local noise correction

Run the offline comparison, then open the two replays. These commands need no device or backup.

```sh
python3 -m lab.local_noise
mkdir -p build
python3 view.py examples/local-idle.log.gz build/local-idle.html
python3 view.py examples/local-touch.log.gz build/local-touch.html
```

Under **Screen cells**, switch between the original readings, screen median and local background.
Watch the idle grid first. In the touch replay, select the last peak to see the two fingers.
The menu changes the cell values only. The terminal comparison also measures the effect on
coordinates and shows which detections would change if we filtered before finding peaks.

To repeat on a Lite, use the counter build and keep the panel clear through startup and the idle run.

```sh
python run.py a4lite captures/local-idle.log --coordinates 12
python run.py a4lite captures/local-touch.log --coordinates 45
```

After **Touch now**, hold the center lightly, then hold one finger width inside the left edge.
Finally hold two fingers side by side near the center with a finger-width gap. Hold each for
about eight seconds and lift between gestures. The [results](../../FINDINGS.md#40-can-local-correction-reduce-noise)
use the bundled recordings and fixed time windows.

## 41. Check moving touches against known positions

Run the comparison without hardware. Open the replay and scrub around 30 seconds to see the
left finger's peak switch between two adjacent columns. The markers use the original estimates.

```sh
python3 -m lab.motion
mkdir -p build
python3 view.py examples/motion-touch.log.gz build/motion-touch.html
```

The first table compares estimates from the same real gestures. The simulation then adds
recorded noise to moving contacts with known centers. The [results](../../FINDINGS.md#41-does-noise-reduction-improve-position-accuracy)
explain why steadiness and accuracy can disagree.

To repeat on a Lite with the counter build, keep the display clear during idle and startup.

```sh
python run.py a4lite captures/motion-idle.log --coordinates 10
python run.py a4lite captures/motion-touch.log --coordinates 45
```

1. After **Touch now**, slide from the center to the right edge and back without lifting. Lift.
2. Plant a finger on the left side halfway down the display. Place a second finger on the right.
3. Keep the left finger still. Slide the right finger toward it, leaving a finger-width gap.
   Pause, move it back to the right, then lift both. Keep both fingers on the display during the slide.

## 42. Measure the scan budget

Check the recorded output and compare timing without hardware.

```sh
python3 -m lab.budget examples/budget-*.log.gz
```

For a fresh measurement, rebuild the counter test with `./build.sh` in the ESP-IDF environment.
Use the command for your reader and leave the panel and bezel clear until the summary appears.
The probe supplies two synthetic contacts internally.

```sh
python run.py a4lite captures/budget-lite.log --budget
python run.py a4 captures/budget-a4.log --budget
```

Each run checks 144 intervals. A larger poll count means more time spent waiting for the
next scan. Compare `blend` with `clear` to isolate the added calculations and with `empty`
to estimate the remaining fraction of a scan. The [results](../../FINDINGS.md#42-do-the-two-contact-calculations-fit-in-one-scan)
describe which parts of live touch handling remain unmeasured.

## 43. Find screen peaks on the controller

Replay the Lite recordings with Python alone. Each command verifies the peak counts and channel
numbers against the saved readings before creating a new HTML file.

```sh
mkdir -p build
python3 view.py examples/peaks-idle.log.gz build/peaks-idle.html
python3 view.py examples/peaks-touch.log.gz build/peaks-touch.html
```

Open the touch replay at **24.08 s**. The white outlines show the two channels selected by the
controller inside one connected patch. Green is the controller's reported point. Python calculates
the cyan point. Scrub toward **30.69 s** to see the peaks tie and their ordering change.

To repeat with the counter build, run `./build.sh` first. Keep the panel and bezel clear throughout
the idle test and until **Touch now** in the second test.

```sh
python run.py a4lite captures/peaks-idle.log --peaks 12
python run.py a4lite captures/peaks-touch.log --peaks 50
```

1. Swipe slowly across the center from left to right and lift.
2. Place a finger on the left, add a second on the right and hold both.
3. Slowly pinch until the fingertips meet, then spread them apart without lifting.
4. Lift just the right finger. Wait a few seconds before lifting the left.

The [results](../../FINDINGS.md#43-can-the-controller-find-two-peaks-in-a-live-scan) include the
pinch, release sequence and time left for more work.

## 44. Check the heartbeat at a byte rollover

The [overnight recordings](../../FINDINGS.md#44-can-one-heartbeat-read-combine-two-scans) stopped
with the counter 255 scans ahead. Replay the controlled test on either reader.

```sh
python3 -m lab.rollover examples/rollover-a4.log.gz
python3 -m lab.rollover examples/rollover-a4lite.log.gz
```

To repeat it, use the independent RAM build without a backup. The first command alternates two
counter values with scanning disabled. The second checks normal scanning. Leave the reader
untouched during that recording. Substitute `a4` for `a4lite` in both the device and filenames
for the marked reader.

```sh
python run.py a4lite captures/rollover-a4lite.log --rollover
python run.py a4lite captures/checked-a4lite.log --bezel 120
python3 -m lab.drift captures/checked-a4lite.log
```

The number of mixed first reads depends on timing. Both programmed values must appear and
every confirmed read must match one of them. Check for zero screen and bezel reports in the
second run. Allow the reader to reboot between commands.
