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
