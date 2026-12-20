# Independent scans and single-touch coordinates

[Experiment index](README.md#independent-scans-and-single-touch-coordinates) · [Offline replay](../replay.md) · [Reader setup](../reader.md)

Use the counter build for independent scans. You can compare the saved coordinates in experiment 19 with Python alone.
Run commands from the repository root.

> Before a hardware run, [test the connection](../reader.md#1-test-the-connection-with-the-sparc-counter). Keep USB connected and skip the ESP-IDF flash commands.

## 16. Capture raw scans without an OEM backup

Run the [counter test](../reader.md#1-test-the-connection-with-the-sparc-counter) first.
Build without a backup and leave the screen clear.
This test takes five snapshots and resets the reader.

```sh
./build.sh
python run.py a4lite captures/independent-start.txt --independent start
```

Look for **Varying channels** at the end.
Each position represents one 16-bit channel, numbered 0–149 from left to right.
A `#` means that channel changed at least once in either buffer.
[On our Lite](../../FINDINGS.md#16-can-we-acquire-scans-without-the-oem-program), positions 40–109 varied.
This test measures variation with the screen clear. [Experiment 18](#18-record-touches-without-an-oem-backup) checks touch response with the full register sequence.

To isolate the effect of each register write, run the three controls with the same build.

```sh
python run.py a4lite captures/independent-idle.txt --independent idle
python run.py a4lite captures/independent-basic.txt --independent basic
python run.py a4lite captures/independent-mask.txt --independent mask
```

Expect five timeouts with `idle`, which skips the start command.
Compare the scan index and the counts beside **words different from fill** for `basic` and `mask`.
The index can advance and both buffers can fill even when every channel stays constant.

## 17. Check scan coverage

After the counter test, leave the screen clear and run the full sequence.
Use the build from [experiment 16](#16-capture-raw-scans-without-an-oem-backup) or run `./build.sh` without a backup.

```sh
python run.py a4lite captures/seq16.txt --independent seq16
```

Look for **Varying positions** near the end.
[Our Lite](../../FINDINGS.md#17-which-registers-extend-scan-coverage) showed `140/140` for positions 0–139 and `1/1` for position 140 across the five snapshots.
The last nine positions have no known mapping, so the overall count can exceed 141.

To see how coverage grows, run the shorter sequences with the same build.
Wait for the reader to reboot between commands.

```sh
python run.py a4lite captures/seq0.txt --independent seq0
python run.py a4lite captures/seq7.txt --independent seq7
python run.py a4lite captures/seq14.txt --independent seq14
python run.py a4lite captures/seq15.txt --independent seq15
```

The number after `seq` counts register writes. All five probes run the same loops and start the scan engine.

## 18. Record touches without an OEM backup

Use the build from the counter test. Keep the reader upright with USB connected.
The display stays unchanged during capture.

```sh
python run.py a4lite captures/touch.log --touch 90
```

1. Leave the panel clear until the terminal prints `Touch now`. The first five seconds set the baseline.
2. Hold the center, then the top left, top right, bottom right and bottom left for about two seconds each. Lift between targets.
3. Swipe slowly from left to right across the middle. Lift, then swipe from top to bottom down the middle.
4. Hold the bottom-center bezel. Leave the panel clear until the 90 seconds finish and the reader resets.

Generate the offline replay and open `captures/touch.html` in a browser.

```sh
python3 view.py captures/touch.log captures/touch.html
```

Select a peak to jump to a hold or drag the slider to follow a swipe.
[On our Lite](../../FINDINGS.md#18-do-independent-scans-follow-a-finger), the bright cells followed the finger and the bottom-center hold lit up channel 140 in the separate strip.
The viewer estimates coordinates on your computer. The program in this experiment supplies raw scans only.

## 19. Compare single-touch coordinates

Use the [offline replay](../replay.md#heatmaps). No reader or backup is needed.

1. Open `paired.html` and select the peak at 14.5 seconds. The green ring marks the estimate from the sensor readings. The white cross marks the OEM report.
2. Drag through 30–35 seconds to follow the horizontal swipe. Watch the gap near either end.
3. Select the last peak to see the bottom-center sensor light up separately from the screen.

**Across** increases to the right and **down** increases toward the bottom. Each grid cell spans 64 sensor units.
The viewer also prints the [median distance between paired screen positions](../../FINDINGS.md#19-how-close-are-the-estimates-to-oem-reports) in the terminal.
For your own comparison, record with [experiment 2](startup.md#2-record-and-replay-a-touch-session). A recording from [experiment 18](#18-record-touches-without-an-oem-backup) shows the estimate alone.

## 20. Read coordinates from the controller

Use the counter build without a backup. Put the Lite down with its screen clear before starting.
The controller uses the first 32 scans from each buffer to learn the idle signal.

```sh
./build.sh
python run.py a4lite captures/controller.log --coordinates 90
```

Wait for **Touch now**. Hold the center and each corner, lifting between targets.
Swipe slowly across the middle, then down the middle. Finish with a hold on the bottom-center bezel.

The terminal prints changes as `(across, down)`, `bezel` or `clear`.
Coordinates start at the top left and use 64 sensor units per cell.
Each sample includes the differences used by the controller so Python can check the calculation.
Look for **Verified** at the end.

```sh
python3 view.py captures/controller.log captures/controller.html
```

Open `captures/controller.html` and select a peak. The ring shows the controller’s report for that scan.
[Our results](../../FINDINGS.md#20-can-the-controller-calculate-touch-coordinates) cover one finger on one A4 Lite.
