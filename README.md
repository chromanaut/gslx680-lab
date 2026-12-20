# GSLX680 lab

Experiments with the Silead touch controller on the Eegoread A4 and A4 Lite.
[Reverse engineering](REVERSE_ENGINEERING.md) explains the processor, firmware layout and host interface.
[Findings](FINDINGS.md) records what we measured on the A4 Lite and A4.

## Replay without hardware

Use Python 3.10 or newer.
Each `view.py` command creates a new offline HTML file.
Open it locally and select a peak or scrub through the recording.

```sh
python3 -m unittest
python3 view.py examples/controller.log.gz controller.html
python3 view.py examples/common-idle.log.gz common-idle.html
python3 view.py examples/two-finger-touch.log.gz two-finger.html
python3 view.py examples/independent-touch.log.gz independent-touch.html
python3 view.py examples/paired.log.gz paired.html
python3 view.py examples/sweeps.log.gz sweeps.html
python3 view.py examples/bezel.log.gz bezel.html
```

Open `common-idle.html` to [watch the idle cycle](#39-measure-the-idle-cycle).
Open `two-finger.html` to [compare the live report with two offline estimates](#38-find-two-fingers-on-the-screen).
Open `controller.html` to see [positions calculated by the controller](#20-read-coordinates-from-the-controller).
Open `independent-touch.html` to follow the estimate from raw scans alone.
Open `paired.html` to [compare it with OEM reports](#19-compare-single-touch-coordinates) from a separate recording.

Replay the following measurements in the terminal. These logs contain no heatmap data.

```sh
python3 compact.py examples/compact.log.gz
python3 compact.py examples/compact-idle.log.gz
python3 irq.py examples/irq-touch.log.gz
python3 irq.py examples/irq-oem.log.gz
python3 reader.py examples/reader-idle.log.gz
python3 reader.py examples/reader-touch.log.gz
python3 reader.py examples/reader-missing.log.gz
python3 wake.py examples/wake-control.log.gz
python3 wake.py examples/wake-periodic.log.gz
python3 wake.py examples/wake-contact.log.gz
python3 wake.py examples/wake-touch.log.gz
python3 reader.py examples/reader-idle-30m.log.gz
python3 drift.py examples/drift-idle.log.gz
python3 drift.py examples/drift-touch.log.gz --around 554
python3 drift.py examples/a4-bezel-idle.log.gz
python3 drift.py examples/a4-bezel-touch.log.gz --contacts
python3 drift.py examples/a4-independent-bezel-idle.log.gz
python3 drift.py examples/a4-independent-bezel-touch.log.gz --contacts
python3 home.py examples/a4-independent-bezel-touch.log.gz
python3 home.py examples/lite-home-idle.log.gz
python3 home.py examples/lite-home-touch.log.gz
python3 boot.py examples/boot.log.gz
python3 held.py examples/held-idle.log.gz
python3 held.py examples/held-touch.log.gz
python3 held.py examples/recovery-idle.log.gz
python3 held.py examples/recovery-touch.log.gz
python3 held.py examples/recovery-window.log.gz --compare
python3 held.py examples/six-idle.log.gz
python3 held.py examples/six-window.log.gz --compare
python3 held.py examples/join-idle.log.gz
python3 held.py examples/join-window.log.gz --compare
python3 held.py examples/five-idle.log.gz
python3 held.py examples/five-window.log.gz --compare
python3 held.py examples/combined-idle.log.gz
python3 held.py examples/combined-touch.log.gz
python3 held.py examples/lite-combined-idle.log.gz
python3 held.py examples/lite-combined-touch.log.gz --compare
python3 held.py examples/lite-combined-boundary.log.gz --compare
python3 held.py examples/lite-combined-center.log.gz --compare
```

## Continuous integration

[CI](.github/workflows/ci.yml) runs on pull requests to `main` and pushes to `main`.
To repeat the checks from the repository root, put LLVM's `llvm-mc` and `llvm-objcopy` on PATH and run these commands.

```sh
python3 -m unittest -v
python3 ci.py
```

The checks replay the example recordings and verify the packed SPARC programs in a temporary directory.
They need no hardware, ESP-IDF or OEM backup.
Run them before pushing to catch tracked `.bin`, `.elf`, `.o` and `images.h` files or the known uncompressed V1.1.7 table under another name.
CI runs after publication, so keep backups outside the repository.

## Release the A4 touch program

Run [Release A4 touch firmware](.github/workflows/release.yml) from `main` after testing the program on a reader.
Use a new version of the form `vX.Y.Z`.
Start with a preview and check the two SHA-256 hashes in the run summary against your local build of the same commit.

```sh
gh workflow run release.yml --ref main -f version=v0.1.1
```

The workflow runs CI, builds a source archive from the selected commit and assembles it in an empty directory.
It checks that the program matches the lab build, including the wire byte order and padding of all twelve pages.
The source asset contains the MIT license, `firmware/recovery5.s` and its includes.
To reproduce the package locally, run `python3 release.py v0.1.1` at that commit with LLVM on PATH.
The archive and release notes appear under `build/release/`.

To publish, check that `main` still points to the commit you tested and run again with publication enabled.

```sh
gh workflow run release.yml --ref main -f version=v0.1.1 -f publish=true
```

The workflow repeats the checks, refuses an existing tag and publishes the source archive with the hashes and GitHub’s generated change list.
Each run targets the commit selected when the run started.
When adopting a different program, update the entry point and file list in `release.py` and check the reader’s assembly command and report format before releasing.

The release notes give the SHA-256 hashes of the source archive and the packed program.
Biblionaut checks for new releases separately. A maintainer updates its version and both hashes by hand.

## Run on a reader

Start with the counter test.
It runs a tiny program on the touch controller without a firmware backup.
After the counter test, choose the data you want.

- [Find screen peaks on the controller](#43-find-screen-peaks-on-the-controller)
- [Time the two-contact calculations](#42-measure-the-scan-budget)
- [A4 Home and the bottom screen row](#33-separate-the-a4-home-sensor-from-the-bottom-row)
- [Five-scan lift recovery](#32-test-five-scan-lift-recovery)
- [Channels that settle one scan later](#31-test-channels-that-settle-one-scan-later)
- [Six-scan lift recovery](#30-test-six-scan-lift-recovery)
- [Quick retaps and long holds](#29-test-quick-retaps-and-long-holds)
- [Recovery after lifting a finger](#28-recover-after-lifting-a-finger-held-through-startup)
- [Startup with a finger down](#27-start-with-a-finger-on-the-screen)
- [Controller startup time](#26-time-controller-startup)
- [Fixed baseline and false touches](#25-check-the-fixed-baseline)
- [Touch wake from light sleep](#24-wake-the-reader-from-light-sleep)
- [Interrupt-driven reads and release recovery](#23-read-on-interrupt-and-recover-a-missed-release)
- [Touch interrupts](#22-test-the-touch-interrupt)
- [Compact coordinates and timing](#21-measure-compact-report-delivery)
- [Coordinates checked against raw differences](#20-read-coordinates-from-the-controller)
- [Raw scans](#18-record-touches-without-an-oem-backup)

The same build also supports [register setup](#6-set-and-restore-scan-registers), [scan startup](#16-capture-raw-scans-without-an-oem-backup) and [coverage checks](#17-check-scan-coverage).
Experiments 2–5 and 7–15 need a local backup of the original A4 or A4 Lite firmware (V1.1.7).

> **Keep USB connected and skip the flash commands printed by ESP-IDF.**
> `run.py` pauses normal operation, runs the experiment in RAM and resets the reader when it finishes.
> If loading fails, reset the reader to return to its installed firmware.

### Set up the tools

1. Install [ESP-IDF 6.1 for the ESP32-S3](https://docs.espressif.com/projects/esp-idf/en/v6.1/esp32s3/get-started/index.html) and open a shell with its Python environment active.
2. Install LLVM with the SPARC backend.
   The build needs `llvm-mc` and `llvm-objcopy` on your `PATH` or in the directory named by `LLVM_BIN`.
3. Run the commands below from the repository root.

On macOS with [Homebrew](https://formulae.brew.sh/formula/llvm), you can set up LLVM with these commands.

```sh
brew install llvm
export LLVM_BIN="$(brew --prefix llvm)/bin"
```

### Register your reader once

Connect the reader with a USB data cable and list the serial ports.

```sh
python -m serial.tools.list_ports -v
```

Find the entry with `VID:PID=303A:1001` and copy the value after `SER=`.
If several devices match, unplug the reader and run the command again to see which entry disappears, then reconnect it.

Create the configuration directory and open the device list in a text editor.

```sh
mkdir -p ~/.config/gslx680-lab
nano ~/.config/gslx680-lab/devices
```

Add one line for your reader, replacing the example serial with yours.

| Reader | Example line |
|---|---|
| A4 Lite | `a4lite 02:00:00:00:00:01` |
| A4 | `a4 02:00:00:00:00:02` |

In nano, press **Ctrl+O**, **Enter**, then **Ctrl+X** to save and exit.
If you already have a device list in this format, pass `--devices FILE` to `run.py` to use it instead.

### 1. Test the connection with the SPARC counter

The examples use `a4lite`.
For the A4, substitute `a4`.

```sh
./build.sh
python run.py a4lite
```

**Watch the terminal** for results.
The e-ink display stays unchanged during the test.
Look for three lines starting with `S`.
The `B0` column should show `47534c31` on all three, and the hexadecimal count under `B4` should increase each time.
The runner also checks the first instruction and exits with an error if any check fails.

### 2. Record and replay a touch session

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

### 3. Observe the scan engine after a software restart

Reuse the build from experiment 2.
No touches are needed for this test.

```sh
python run.py a4lite captures/handoff.txt --handoff
```

Look for 24 records with the signature `47534c32` and an increasing heartbeat.
The scan index can stay still while the monitor runs.
Compare your results with [the two recorded runs](FINDINGS.md#3-can-the-scan-engine-keep-running-after-software-restart).

<details>
<summary>How to read the monitor log</summary>

After checking the counter and OEM startup, the bridge keeps GPIO3 high, replaces pages zero and one with the [monitor](firmware/monitor.s) and performs the software restart.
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

### 4. Watch the scan buffers during OEM processing

Use the build from experiment 2 or rebuild with your local backup.
No touches are needed.
Run each command with a fresh log filename.

```sh
python run.py a4lite captures/first.txt --live first
python run.py a4lite captures/last.txt --live last
```

The first run samples at the start of the processing loop.
The second samples only when the loop reaches the end.
Each run adds a [small routine](firmware/live.s) to the copy in RAM and saves 16 lines starting with `L`.
The runner checks that the OEM counter keeps advancing after it reads the samples.

Read the first two hexadecimal values after `L` as the frame number and scan index.
The next four are buffer addresses, followed by the first word at `5F80` and the first word at `60C0`.
Compare the frame numbers before interpreting the index.
[On our Lite](FINDINGS.md#4-which-buffer-changes-during-live-acquisition), the second run sampled every fourth frame and always saw the same index.

### 5. Compare scan registers before and after restart

Use the build from experiment 2 with your local backup.
No touches are needed.

```sh
python run.py a4lite captures/registers.txt --registers
```

Look for the seven-register comparison at the end of the terminal output.
Each line shows the distinct values seen before OEM startup, during scanning and after software restart.
On our Lite the scan index cycled only in the middle column.

The log saves 16 samples per phase in that order.
After the phase letter comes a heartbeat for `I` and `P` or a frame number for `G`.
The next seven values follow [the register table](FINDINGS.md#5-which-scan-settings-change-after-restart) from top to bottom.

### 6. Set and restore scan registers

Use the build from experiment 1 or rebuild without a backup.
No touches are needed.

```sh
./build.sh
python run.py a4lite captures/setup.txt --setup
```

Look for `Verified 14 readbacks` in the terminal.
The [probe](firmware/setup.s) saves the two dimension registers and four buffer addresses, applies the settings from experiments 4 and 5, then restores the original values.
It does not request a scan.

The first and last `U` lines should match apart from the heartbeat.
In between, look for alternating addresses `5F80` and `60C0`.
Compare your log with [the A4 Lite results](FINDINGS.md#6-can-we-set-the-scan-registers-without-the-oem-program).

### 7. Separate the last two startup writes

Rebuild with your local backup if you just ran experiment 6.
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
[On our Lite](FINDINGS.md#7-which-write-advances-the-scan-index), the scan index advanced only in the control-first pause.
The frame counter stayed still in both pauses.

### 8. Check what the CPU can see before the frame handler runs

Use the build from experiment 7.
No touches are needed.
Run both commands with fresh log filenames.

```sh
python run.py a4lite captures/nop.txt --visibility nop
python run.py a4lite captures/asi2.txt --visibility asi2
```

Both runs count the words in each buffer that differ from the startup fill.
The first run executes a no-op between counts.
The second executes the ASI 2 write from the start of the OEM frame handler.
Both immediately repeat the count with interrupts still masked.

Compare the **Before** and **After** lines in each run.
Check that the scan index and change count stayed the same and the frame counter stayed at zero.
[On our Lite](FINDINGS.md#8-what-does-the-asi-2-write-change), only the second run reached 75 words in each buffer during that comparison.

### 9. Check whether the buffers keep updating

Use the build from experiment 8 or rebuild with your local backup.
Leave the reader still and the screen clear to reduce variation between runs.

```sh
python run.py a4lite captures/once.txt --freshness once
python run.py a4lite captures/each.txt --freshness each
```

Both runs write through ASI 2 before the first recorded read.
Only the second repeats the write before every subsequent read.
Look for **Changes in 15 transitions** at the end of each run.
The first column counts changes in the buffer selected by the new scan index.
The second counts changes in the other buffer.

[On our Lite](FINDINGS.md#9-is-one-asi-2-write-enough), the first word stayed fixed in both buffers with `once`.
With `each`, the selected buffer’s first word and sum changed at every step.
Individual sample values can vary between runs.

### 10. See which words change

Use the build from experiment 9 or rebuild with your local backup.
Keep the screen clear for both runs.

```sh
python run.py a4lite captures/map-once.txt --word-map once
python run.py a4lite captures/map-each.txt --word-map each
```

Each run captures five scans, then shows four comparisons.
The index line tells you which buffer the scan selected.
The number beside A or B counts how many words changed since the preceding scan.
Read the map left to right from word 0 to 74.
A `#` marks a change and a `.` marks an equal value.

With `once`, [our Lite](FINDINGS.md#10-which-words-change) showed a block of eight changes in B.
With `each`, changes span nearly the whole selected buffer.

### 11. Test whether reading the counter changes the result

Use the build from experiment 10 or rebuild with your local backup.
Leave the screen clear for all three runs.

```sh
python run.py a4lite captures/counter-frame.txt --counter-read frame
python run.py a4lite captures/counter-skip.txt --counter-read skip
python run.py a4lite captures/counter-shift.txt --counter-read shift
```

All three runs write through ASI 2 once.
Before each pass through the buffers, `frame` reads the frame counter at `0x0500`.
The `skip` run omits that read and `shift` reads `0x0520` instead.

Compare the two **B** lines where the index selects B in each run.
[On our Lite](FINDINGS.md#11-does-reading-the-counter-change-the-result), the eight `#` marks disappeared with `skip` and moved eight places to the right with `shift`.

### 12. Find the boundaries of the changing block

Build with your local backup as in experiment 2.
Keep the screen clear.
Each command starts the touch controller ten times and takes about 40 seconds on our Lite.

```sh
python run.py a4lite captures/lines-forward.txt --line-sweep forward
python run.py a4lite captures/lines-reverse.txt --line-sweep reverse
```

The first run tests every aligned word from `0x04FC` through `0x0520`.
The second visits the same addresses in reverse order.
In the final table, **Read** gives the hexadecimal address and the A and B columns list the decimal word positions that changed.
A dash means no changes.

Compare the **3 → 0** and **1 → 2** rows for each address.
[On our Lite](FINDINGS.md#12-where-does-the-changing-block-move), B showed the same eight positions throughout `0x0500–0x051C`.
Look one word beyond either end to see the block move.

### 13. Check how often the same block changes

Use the build from experiment 12 or rebuild with your local backup.
Keep the screen clear for about a minute per run.

```sh
python run.py a4lite captures/period-forward.txt --period-sweep forward
python run.py a4lite captures/period-reverse.txt --period-sweep reverse
```

Each run tests 16 addresses from `0x0000` through `0x0F00` in steps of 256 bytes.
The controller restarts at each address.
In the final table, compare the **A changed words** and **B changed words** columns across addresses.
A dash means the buffer stayed fixed for that transition.

Start with `0000` and `0100`, then look for the same word positions four addresses later at `0400` and `0500`.
[On our Lite](FINDINGS.md#13-how-often-do-the-same-words-change), that pattern repeated every 1 KiB in both directions.

### 14. Test whether ordinary reads can replace repeated ASI 2 writes

Build with your local backup as in experiment 2.
Keep the screen clear for all three runs.

```sh
python run.py a4lite captures/eviction-control.txt --eviction control
python run.py a4lite captures/eviction-lines.txt --eviction lines
python run.py a4lite captures/eviction-repeat.txt --eviction repeat
```

All three runs issue one ASI 2 write before the first recorded scan.
Before each buffer read, `control` reads the same address 20 times and `lines` reads 20 addresses chosen to displace older samples.
The `repeat` run uses the same address as `control` and repeats the ASI 2 write on every scan.

Check **Changed channels (0-140)** for the buffer named on the **Index** line.
[On our Lite](FINDINGS.md#14-can-ordinary-reads-replace-repeated-asi-2-writes), the count was zero with `control` and 141 with both `lines` and `repeat`.
The last cache line contains only channels beyond that range, so you may see 141 changed channels even when only nine lines show changes.

### 15. Test whether the first ASI 2 write is needed

Build with your local backup as in experiment 2.
Keep the screen clear for each run.

```sh
python run.py a4lite captures/initial-fixed-only.txt --eviction fixed-only
python run.py a4lite captures/initial-lines-only.txt --eviction lines-only
python run.py a4lite captures/initial-lines.txt --eviction lines
python run.py a4lite captures/initial-control.txt --eviction control
```

The two `-only` probes skip the initial ASI 2 write.
Compare `lines-only` with `lines` for the 20 predicted conflicts, then `fixed-only` with `control` for 20 reads of the same address.

**First record** counts words that differ from the startup fill in each buffer.
**Changed channels (0-140)** shows whether the mapped channels keep updating.
[On our Lite](FINDINGS.md#15-does-the-probe-need-the-first-asi-2-write), all four probes saw 75 words per buffer on the first check.
Only the two probes reading predicted conflicts saw subsequent changes.

### 16. Capture raw scans without an OEM backup

Run the counter test first.
Build without a backup and leave the screen clear.
This test takes five snapshots and resets the reader.

```sh
./build.sh
python run.py a4lite captures/independent-start.txt --independent start
```

Look for **Varying channels** at the end.
Each position represents one 16-bit channel, numbered 0–149 from left to right.
A `#` means that channel changed at least once in either buffer.
[On our Lite](FINDINGS.md#16-can-we-acquire-scans-without-the-oem-program), positions 40–109 varied.
We have yet to verify their response to touch.

To isolate the effect of each register write, run the three controls with the same build.

```sh
python run.py a4lite captures/independent-idle.txt --independent idle
python run.py a4lite captures/independent-basic.txt --independent basic
python run.py a4lite captures/independent-mask.txt --independent mask
```

Expect five timeouts with `idle`, which skips the start command.
Compare the scan index and the counts beside **words different from fill** for `basic` and `mask`.
The index can advance and both buffers can fill even when every channel stays constant.

### 17. Check scan coverage

After the counter test, leave the screen clear and run the full sequence.
Use the build from experiment 16 or run `./build.sh` without a backup.

```sh
python run.py a4lite captures/seq16.txt --independent seq16
```

Look for **Varying positions** near the end.
[Our Lite](FINDINGS.md#17-which-registers-extend-scan-coverage) showed `140/140` for positions 0–139 and `1/1` for position 140 across the five snapshots.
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

### 18. Record touches without an OEM backup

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
[On our Lite](FINDINGS.md#18-do-independent-scans-follow-a-finger), the bright cells followed the finger and the bottom-center hold lit up channel 140 in the separate strip.
The viewer estimates coordinates on your computer. The program in this experiment supplies raw scans only.

### 19. Compare single-touch coordinates

Use the [offline replay](#replay-without-hardware). No reader or backup is needed.

1. Open `paired.html` and select the peak at 14.5 seconds. The green ring marks the estimate from the sensor readings. The white cross marks the OEM report.
2. Drag through 30–35 seconds to follow the horizontal swipe. Watch the gap near either end.
3. Select the last peak to see the bottom-center sensor light up separately from the screen.

**Across** increases to the right and **down** increases toward the bottom. Each grid cell spans 64 sensor units.
The viewer also prints the [median distance between paired screen positions](FINDINGS.md#19-how-close-are-the-estimates-to-oem-reports) in the terminal.
For your own comparison, record with [experiment 2](#2-record-and-replay-a-touch-session). A recording from [experiment 18](#18-record-touches-without-an-oem-backup) shows the estimate alone.

### 20. Read coordinates from the controller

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
[Our results](FINDINGS.md#20-can-the-controller-calculate-touch-coordinates) cover one finger on one A4 Lite.

### 21. Measure compact report delivery

Use the counter build without an OEM backup. Keep the screen clear through startup.

```sh
python run.py a4lite captures/compact.log --compact 60
```

When the terminal prints **Touch now**, hold the center, swipe slowly across the screen and hold the bottom-center bezel.
Lift between gestures. The terminal shows changes and saves every poll, including repeats.

**Distinct reports/s** counts new scan numbers. **Missed** counts gaps between them.
**Reader time per poll** includes retries to obtain two matching reads.
To see the [timing summary](FINDINGS.md#21-how-fast-can-the-reader-receive-coordinates) again, run the following command.

```sh
python3 compact.py captures/compact.log
```

For an idle comparison, run both commands with the screen clear throughout, waiting for the reader to reboot between them.

```sh
python run.py a4lite captures/compact-idle.log --compact 10
python run.py a4lite captures/diagnostic-idle.log --coordinates 10
```

### 22. Test the touch interrupt

Use the counter build without an OEM backup. Keep the panel clear for both checks and wait for the reader to reboot between runs.

```sh
python run.py a4lite captures/irq-control.log --irq control --seconds 8
python run.py a4lite captures/irq-periodic.log --irq periodic --seconds 8
```

Expect no edges in the control. In the periodic run, the controller pulses GPIO9 every eighth scan.
Check that the number of scans divisible by eight matches the number of pulses.

```sh
python run.py a4lite captures/irq-touch.log --irq touch --seconds 60
```

Wait for **Touch now**. Hold the center for two seconds, swipe slowly left to right and hold the bottom-center bezel for two seconds.
Lift between gestures. Look for screen and bezel reports and one clear pulse after each lift.

To [compare with the OEM touch program](FINDINGS.md#22-can-the-controller-signal-a-new-report), rebuild with a local backup as in [experiment 2](#2-record-and-replay-a-touch-session).
Repeat the same gestures when prompted.

```sh
python run.py a4lite captures/irq-oem.log --irq oem --seconds 60
```

### 23. Read on interrupt and recover a missed release

Use the counter build without an OEM backup. Keep the panel clear for these two checks.
Wait for the reader to reboot between runs.

```sh
python run.py a4lite captures/reader-idle.log --reader idle --seconds 10
python run.py a4lite captures/reader-missing.log --reader missing --seconds 20
```

- **Idle** should show zero report reads.
- **Missing** simulates four contact scans at a time and omits the release pulse. Expect one timeout read per release.

Now use the regular touch program.

```sh
python run.py a4lite captures/reader-touch.log --reader touch --seconds 60
```

Wait for **Touch now**. Hold the center for two seconds, swipe slowly left to right across the middle and hold the bottom-center bezel for two seconds.
Lift and pause between gestures. Look for three releases and zero timeout reads.
[Our results](FINDINGS.md#23-can-the-reader-stop-polling-while-idle) include the timing of the recovery check.

### 24. Wake the reader from light sleep

Use the counter build without an OEM backup. Keep USB connected even if the serial port disappears.
The reader saves the results in RAM and the runner reconnects automatically.

Keep the screen clear for these three runs. Wait for the reader to reboot between them.

```sh
python run.py a4lite captures/wake-control.log --wake control
python run.py a4lite captures/wake-periodic.log --wake periodic
python run.py a4lite captures/wake-contact.log --wake contact
```

Expect 12 timer wakes in the silent control. For periodic pulses and synthetic contacts,
look for 12 GPIO wakes and **12/12** matching scans.

For a real touch, run the following command and wait for **Touch now**.

```sh
python run.py a4lite captures/wake-touch.log --wake touch
```

Hold the center briefly and lift. The runner waits one minute before fetching the result even if you touch immediately.
Look for one GPIO wake and a position near the center. [Our results](FINDINGS.md#24-can-touch-wake-the-reader-from-light-sleep) cover one A4 Lite.

### 25. Check the fixed baseline

Use the counter build without an OEM backup. For both tests, keep the panel and bezel clear from startup through reset.
Keep the host awake and connected over USB.

**Does the reader see a false touch?** Run the normal interrupt reader for 30 minutes.

```sh
python run.py a4lite captures/idle-30m.log --reader idle --seconds 1800
python3 reader.py captures/idle-30m.log
```

Look for zero rising edges and zero report reads. The runner also checks the controller heartbeat before and after the recording.

**How close does the sensor get to a false touch?** Wait for the reader to reboot, then try a one-minute recording.

```sh
python run.py a4lite captures/drift.log --drift 60
python3 drift.py captures/drift.log --channels
```

Compare the screen and bezel peaks in each buffer with the threshold of 180.
If there is a crossing, use `--around` with the first scan number in the summary to see the neighboring scans.
For example, `python3 drift.py captures/drift.log --around 128` shows scans 124–132.

For a longer test, change the filename and the duration in seconds. Allow about 160 MB for eight hours.
The diagnostic keeps the same baseline throughout. Use `--blocks FIRST LAST` to summarize just the untouched
part of a run with gestures at either end. Blocks start at 1 and cover 64 scans each.
Check the elapsed time in the summary. A missing block or final heartbeat invalidates the recording.
[Our results](FINDINGS.md#25-does-the-fixed-baseline-stay-clear-at-idle) distinguish the two tests.

### 26. Time controller startup

Use the counter build without an OEM backup. Leave the screen and bezel untouched for about two minutes.

```sh
python run.py a4lite captures/boot.log --boot
python3 boot.py captures/boot.log
```

The bridge resets the touch controller 120 times over USB power. Each group of four uses 32, 16, 8 and 4 baseline
samples per buffer, in that order. The reader itself stays on.

Look for **30/30** clean starts in each group. The total runs from reset assertion to two matching reads of
the first usable report. The next scan must also be clear. Compare the median and 95th percentile in milliseconds.
[Our results](FINDINGS.md#26-how-long-does-controller-startup-take) cover untouched startup only.

### 27. Start with a finger on the screen

Use the counter build without a backup. Start with the screen and bezel clear for each command.
Wait for the reader to reboot between runs.

```sh
python run.py a4lite captures/held-idle.log --held-start idle
python run.py a4lite captures/held-touch.log --held-start touch
```

For **idle**, leave the screen untouched. Look for ten clean trials.

For **touch**, follow the terminal cues ten times.

1. **Hold** one finger steady near the center while the controller resets.
2. **Lift** when prompted and wait with the screen clear.
3. **Tap** the same spot once, then lift. Wait for the next hold cue.

Keep each gesture in the middle two sensor rows. The runner uses an untouched reference to detect the gestures even
when the controller misses a tap. A trial needs zero early reports and one screen contact during the tap.
[Our recording](FINDINGS.md#27-what-happens-with-a-finger-down-at-startup) includes three misses.

### 28. Recover after lifting a finger held through startup

Use the counter build without a backup. These modes select a separate controller program.
Keep the screen clear for the reference at the start of each command.

```sh
python run.py a4lite captures/recovery-idle.log --held-start recover-idle
python run.py a4lite captures/recovery-touch.log --held-start recover-touch
```

Wait for the reader to restart between commands. For the first run leave the screen untouched.
For the second, follow the [same ten hold, lift and tap cues](#27-start-with-a-finger-on-the-screen).
Look for 10/10 clean trials in each run. For each tap compare the uncorrected peak with the second value
in the tap peak pair, the corrected peak. [Our results](FINDINGS.md#28-can-the-controller-recover-when-the-finger-lifts)
include three idle runs.

Compare the original recording with the two-row model, then check the new controller recording.

```sh
python3 held.py examples/held-touch.log.gz
python3 held.py examples/held-touch.log.gz --model
python3 held.py examples/recovery-touch.log.gz
```

### 29. Test quick retaps and long holds

Use the counter build without a backup. Start with the screen clear. This uses the unchanged
[recovery program](#28-recover-after-lifting-a-finger-held-through-startup).

```sh
python run.py a4lite captures/window.log --held-start recover-window
python3 held.py captures/window.log --compare
```

- **Six quick retaps.** Hold the center until **Again**. Lift and immediately tap the same spot once.
- **Three long holds.** Hold the center until **Lift**, about 13 seconds. Lift fully and wait for **Tap** before tapping once.

Leave the screen clear between rounds. The gap is the number of clear scans between contacts.
If no distinct tap is visible in the reference, replay marks the attempt unresolved.
The first summary scores the controller. The extra lines from `--compare` estimate the effects of changing
one or both timing limits using only the middle two rows. [Our results](FINDINGS.md#29-when-does-lift-recovery-miss-a-tap)
include both kinds of miss.

### 30. Test six-scan lift recovery

Use the counter build without a backup. Keep the screen and bezel clear for about two minutes.

```sh
python run.py a4lite captures/six-idle.log --held-start six-idle
```

Look for a clear reference through scan 1,089 and 30/30 clean starts. Wait for the reader to reboot.
Start the next run with the panel clear and follow the [same nine gestures](#29-test-quick-retaps-and-long-holds).

```sh
python run.py a4lite captures/six-window.log --held-start six-window
python3 held.py captures/six-window.log --compare
```

For the ten trials with a pause between lift and tap, use `--held-start six-touch` with a fresh log path.
[Our results](FINDINGS.md#30-do-six-stable-scans-and-a-longer-search-prevent-missed-taps) cover the idle and nine-gesture runs.

### 31. Test channels that settle one scan later

Use the counter build without a backup. Start with the screen and bezel clear.

```sh
python run.py a4lite captures/join-idle.log --held-start join-idle
```

Wait for the clear reference through scan 1,089, 30/30 clean starts and the reader reboot.
Run the [six quick retaps and three long holds](#29-test-quick-retaps-and-long-holds) with the new program.

```sh
python run.py a4lite captures/join-window.log --held-start join-window
python3 held.py captures/join-window.log --compare
```

Each correction line lists the channel numbers and amounts added, first at the lift decision and again one scan
later. An empty second group means no additions. For either six-scan recording, `--compare` flags any change in
the two-row tap peak when allowing one extra scan at the recorded decision. The timing summaries below it
simulate independent searches using just those rows. [Our results](FINDINGS.md#31-can-a-channel-join-the-correction-one-scan-later)
include a replay of the earlier missed tap.

### 32. Test five-scan lift recovery

Use the counter build without a backup. Keep the screen and bezel clear until the reference reaches
scan 1,089 and all 30 untouched starts finish. Allow about two minutes.

```sh
python run.py a4lite captures/five-idle.log --held-start five-idle
```

After the reader reboots, start with the panel clear. Follow the [same nine gestures](#29-test-quick-retaps-and-long-holds).

```sh
python run.py a4lite captures/five-window.log --held-start five-window
python3 held.py captures/five-window.log --compare
```

The first summary scores the controller. The last two lines compare six and five stable scans with a
one-scan follow-up in both cases. Use the same `--compare` option on the earlier window logs to check
whether a shorter wait would have helped on the same gestures. The models see only two sensor rows.
[Our results](FINDINGS.md#32-does-five-scan-recovery-catch-quick-retaps) compare the earlier misses with two new taps.

### 33. Separate the A4 Home sensor from the bottom row

Use the counter build without a backup. The fixed-baseline diagnostic records the strongest screen
signal and the difference on channel 140 on every scan, including when the other signal wins.
Start with the non-Lite A4 and leave it untouched for the first recording.

```sh
python run.py a4 captures/a4-bezel-idle.log --drift 10
python run.py a4 captures/a4-bezel-touch.log --drift 64
python3 drift.py captures/a4-bezel-touch.log --contacts
```

Wait for **Recording** before touching the reader. Leave a clear gap between gestures.

1. Tap Home three times, then hold Home and lift.
2. Tap the bottom screen row just above Home three times.
3. Slide from the center down to Home and lift. Slide from Home up to the center and lift.
4. Hold Home. Add a second finger at screen center. Lift the screen finger first, then release Home.

Each contact line covers consecutive non-clear scans. A switch is a change of reported region within
that interval. The overlap count includes scans where both signals reached 180, even if a single
finger caused both. Use `--around SCAN` to inspect individual channels. [Our results](FINDINGS.md#33-does-home-use-the-same-channel-on-the-a4-and-lite)
compare both models and show why a switch does not establish a second touch.

### 34. Report Home and the screen independently

Use the counter build without a backup on the non-Lite A4. Keep the reader untouched for the
idle run. Start the second command with both regions clear and wait for **Recording**.

```sh
python run.py a4 captures/a4-independent-bezel-idle.log --bezel 15
python run.py a4 captures/a4-independent-bezel-touch.log --bezel 64
python3 drift.py captures/a4-independent-bezel-touch.log --contacts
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
from experiments 33 and 34. Only the [new format](REVERSE_ENGINEERING.md#independent-bezel-report)
preserves a screen point when the bezel wins.
[The A4 results](FINDINGS.md#34-can-the-controller-report-home-and-a-screen-point-together)
include both orders of contact and both slide directions.

### 35. Distinguish Home presses from slides

Use the same counter build as experiment 34. On the Lite, touch the unmarked bezel below the
middle of the screen where the A4 has its Home symbol. Leave the reader clear for the idle run.

```sh
python run.py a4lite captures/lite-home-idle.log --bezel 12
python run.py a4lite captures/lite-home-touch.log --bezel 69
python3 drift.py captures/lite-home-touch.log --contacts
python3 home.py captures/lite-home-touch.log
```

Wait for **Recording** on the second run. Lift fully between gestures.

1. Tap the bezel twice, then tap the glass just above it twice.
2. Slide slowly from the center onto the bezel. Lift, then slide back up from the bezel.
3. Repeat both slides quickly.
4. Hold the bezel and add a finger at screen center. Lift the screen finger first, then the bezel finger.
5. Hold the center and add a finger on the bezel. Lift the bezel finger first, then the screen finger.

[Replay](home.py) shows each bezel interval and the decision on release. Expect four Home actions
(two taps and two combined holds), four cancelled slides and no actions from the screen taps.
The [recorded results](FINDINGS.md#35-can-a-reader-distinguish-home-presses-from-slides) also cover
the A4 and simulated missed reports. Run `python3 -m unittest test_home` to repeat those checks.

### 36. Recover the bezel and screen after a held start

Use the counter build without a backup. Leave the A4 clear throughout the idle test and until
the first hold prompt in the second test. The idle check takes about two minutes.

```sh
python run.py a4 captures/combined-idle.log --held-start combined-idle
python run.py a4 captures/combined-touch.log --held-start combined-touch
python3 held.py captures/combined-touch.log
```

Follow the terminal prompts. Hold Home through the first restart and lift when prompted.
Hold the center with one finger. Add a finger on Home, release Home first, then lift both.
The second trial reverses the roles. Keep each position until the next prompt.

Look for 30 clean idle starts and two clean gesture trials. Each needs a correction in the
held region, no reports before the new press and one continuous report from the other finger
as the recovered contact appears and disappears.

[The A4 results](FINDINGS.md#36-does-lift-recovery-work-with-independent-home-reports)
show the signals before and after correction.

### 37. Check the same recovery program on the Lite

Use the experiment 36 build. Hold the Lite upright and aim along its vertical centerline.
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
2. Wait for the prompts and follow the two holds in experiment 36. Each trial should produce
   one Home action on release. The replay prints the returning finger's peak before and after correction.
3. For the placement test, wait for **Recording**. Hold Home button, boundary and display in that order.
   Hold each for roughly five seconds and lift for three seconds between holds. Repeat the sequence
   once, then leave the reader clear for the rest of the minute.
4. The last command repeats just the screen-center startup. Aim for the center of the Home button
   area when prompted to hold Home.

Run `python3 held.py captures/lite-combined-touch.log --compare` to compare the recorded Home
decision with an offline filter. The final score always uses the original reports.
[The Lite results](FINDINGS.md#37-does-the-lite-recover-both-regions) include the cancelled press and the retry.

### 38. Find two fingers on the screen

For a hardware-free replay, open `two-finger.html` from the commands above. Under **Closest pair**
select **57.64 s** and scrub through the pinch. The green ring follows the controller's single
point. The cyan ring shows the additional peak calculated offline. The colors can switch fingers.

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
[The Lite results](FINDINGS.md#38-can-the-screen-resolve-two-fingers) explain the difference.

### 39. Measure the idle cycle

Play `common-idle.html` from the commands above. The dots show the screen median over four
cycles, with the latest sample on the right. Under **Screen cells**, choose **Subtract screen median**
to see what remains. This changes only the displayed grid. Channel 140, the markers and the
reported peak stay as recorded. The menu needs a single scan per sample (`--coordinates` or `--peaks`).

Compare applying the correction before detection with applying it only to the coordinate weights.

```sh
python3 common_mode.py --idle examples/common-idle.log.gz examples/two-finger-idle.log.gz
python3 common_mode.py --hold 6 12 examples/common-touch.log.gz
python3 common_mode.py examples/two-finger-touch.log.gz examples/controller.log.gz
```

To repeat on the A4, leave the reader clear for the first run. On the second, wait for **Touch now**.

```sh
python run.py a4 captures/common-idle.log --coordinates 15
python run.py a4 captures/common-touch.log --coordinates 52
```

Hold the center lightly, lift, then tap it three times with pauses. Hold and release Home.
Slide from the center to Home, lift, then slide from Home to the center. For your own recording,
adjust `--hold` to cover just the first hold in seconds.
[The results](FINDINGS.md#39-should-we-subtract-the-screen-median) include two borderline touch starts.

### 40. Compare local noise correction

Run the offline comparison, then open the two replays. These commands need no device or backup.

```sh
python3 local_noise.py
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
about eight seconds and lift between gestures. The [results](FINDINGS.md#40-can-local-correction-reduce-noise)
use the bundled recordings and fixed time windows.

### 41. Check moving touches against known positions

Run the comparison without hardware. Open the replay and scrub around 30 seconds to see the
left finger's peak switch between two adjacent columns. The markers use the original estimates.

```sh
python3 motion.py
mkdir -p build
python3 view.py examples/motion-touch.log.gz build/motion-touch.html
```

The first table compares estimates from the same real gestures. The simulation then adds
recorded noise to moving contacts with known centers. The [results](FINDINGS.md#41-does-noise-reduction-improve-position-accuracy)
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

### 42. Measure the scan budget

Check the recorded output and compare timing without hardware.

```sh
python3 budget.py examples/budget-*.log.gz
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
to estimate the remaining fraction of a scan. The [results](FINDINGS.md#42-do-the-two-contact-calculations-fit-in-one-scan)
describe which parts of live touch handling remain unmeasured.

### 43. Find screen peaks on the controller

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

The [results](FINDINGS.md#43-can-the-controller-find-two-peaks-in-a-live-scan) include the
pinch, release sequence and time left for more work.

### 44. Check the heartbeat at a byte rollover

The [overnight recordings](FINDINGS.md#44-can-one-heartbeat-read-combine-two-scans) stopped
with the counter 255 scans ahead. Replay the controlled test on either reader.

```sh
python3 rollover.py examples/rollover-a4.log.gz
python3 rollover.py examples/rollover-a4lite.log.gz
```

To repeat it, use the independent RAM build without a backup. The first command alternates two
counter values with scanning disabled. The second checks normal scanning. Leave the reader
untouched during that recording. Substitute `a4` for `a4lite` in both the device and filenames
for the marked reader.

```sh
python run.py a4lite captures/rollover-a4lite.log --rollover
python run.py a4lite captures/checked-a4lite.log --bezel 120
python3 drift.py captures/checked-a4lite.log
```

The number of mixed first reads depends on timing. Both programmed values must appear and
every confirmed read must match one of them. Check for zero screen and bezel reports in the
second run. Allow the reader to reboot between commands.

### 45. Follow two fingers through a change of strength

Use the saved Lite gestures. This experiment needs only Python and a browser.

```sh
python3 view.py examples/peaks-touch.log.gz fingers.html
python3 -m unittest test_tracking
```

Open `fingers.html` and press **Play**. Under **Markers**, switch between **Finger IDs**
and **Signal strength**. The controller's reported point can jump to the stronger finger
while the numbered rings follow their previous positions. At 39.94 seconds the right finger
lifts and the left keeps ID 1. Select **Grid only** to read the numbers under the markers.

[Results](FINDINGS.md#45-can-we-keep-finger-ids-when-the-stronger-contact-changes)
cover seven intervals in four recordings. The IDs are calculated offline.

### 46. Test crossings, merges and ambiguous lifts

Run the simulation from the lab root with Python 3.10 or newer. No reader is required.

```sh
python3 crossings.py --html crossing-replay.html
python3 -m unittest test_crossings
```

Open `crossing-replay.html` locally. Switch between **Pass through** and **Reverse**
at sample 13. The simulated fingers end on opposite sides in the two cases, yet the
tracker saw exactly the same input. Compare **Two rows** with **Half-row shift**
to see how grid alignment changes the result.

The terminal summarizes 144 trials per gesture. The replay offers a clean signal and
one illustrative Lite background. [Results and assumptions](FINDINGS.md#46-when-do-finger-ids-become-ambiguous)
explain the difference between a match at the end and continuous tracking.

### 47. Verify both coordinates on the controller

Check a saved A4 or Lite run with Python alone. Each command verifies the ordinary
report, peak order and both screen coordinates against the signed channel readings.

```sh
python3 dual.py examples/dual-fixed-a4.log.gz
python3 dual.py examples/dual-idle-a4lite.log.gz
python3 -m unittest test_dual
```

To repeat on a reader, run `./build.sh` from the lab root. Keep the panel and bezel
clear and let the reader reboot between commands. Substitute `a4` for `a4lite` on the A4.

```sh
python run.py a4lite captures/dual-fixed-a4lite.log --dual-replay 15
python run.py a4lite captures/dual-idle-a4lite.log --dual 12
```

The first run cycles through 16 fixed grids on the chip. All 16 must appear in
the log. The second uses live readings. Expect only **0 points** for an untouched
screen. [Results](FINDINGS.md#47-can-the-controller-calculate-both-screen-coordinates)
include the saved runs from both readers.

### 48. Track finger IDs on the controller

Check the saved replay with Python alone. The verifier compares the input points
and each assignment with the offline tracker in time order.

```sh
python3 ids.py examples/ids.log.gz
python3 -m unittest test_ids
```

To repeat on an A4 or A4 Lite, run `./build.sh` and use the matching device name.
The controller reads fixed coordinates from RAM. No gestures are needed.

```sh
python run.py a4lite captures/ids-a4lite.log --ids
```

Expect **2,144 matches**, including seven cases where both trackers declined to
assign IDs. [Results](FINDINGS.md#48-can-the-controller-keep-finger-ids) explain
why the tracker can still swap fingers when samples are missing.

### 49. Read two fingers and Home in one burst

Check the [24-byte report](REVERSE_ENGINEERING.md#multi-touch-report) offline
with either saved run. [Results](FINDINGS.md#49-can-one-read-carry-two-fingers-and-home)
include a mixed coordinate caught during a lift.

```sh
python3 multi.py examples/multi-a4.log.gz
python3 multi.py examples/multi-a4lite.log.gz
python3 -m unittest test_multi
```

To test the bus, run `./build.sh` and choose the command for the connected reader.
The controller cycles through fixed points in RAM. No gestures are needed.

```sh
python run.py a4 captures/multi-a4.log --multi
python run.py a4lite captures/multi-a4lite.log --multi
```

Look for **2,048 verified** on each reader. Retries are expected when the controller
updates a report during a read. Run `python3 multi.py captures/multi-a4.log` to
check a saved capture again. The verifier checks every accepted report against
the expected contacts and confirms that every discarded burst needed a retry.

### 50. Time the combined touch program

Verify the saved reports, scan numbers and GPIO9 pulses with Python alone.

```sh
python3 combined.py examples/combined-idle-a4.log.gz
python3 combined.py examples/combined-replay-a4lite.log.gz
python3 -m unittest test_combined_scans
```

To repeat on a reader, run `./build.sh`. Keep the screen and bezel clear.
Allow the reader to reboot between commands. Substitute `a4` for `a4lite` on the A4.

```sh
python run.py a4lite captures/combined-idle-a4lite.log --combined idle
python run.py a4lite captures/combined-replay-a4lite.log --combined replay
```

Both runs capture 134 consecutive scans. Expect zero pulses at idle and 112 in
replay. The second run substitutes fixed inputs after baseline collection.
Higher wait counts mean more time left until the next scan.
[Results](FINDINGS.md#50-does-the-combined-touch-program-fit-in-one-scan)
include both readers and the most demanding inputs tested.

### 51. Follow live fingers and Home

Create an offline replay from either reader's recording.

```sh
mkdir -p build
python3 gestures.py examples/gestures-touch-a4.log.gz --html build/a4-replay.html
python3 gestures.py examples/gestures-touch-a4lite.log.gz --html build/lite-replay.html
python3 -m unittest test_gestures
```

Open a replay and jump to **Contact 2**. Watch the outer ring change sides as
the stronger signal changes. The numbered fingers should stay on their own
sides. Use **Contact 4** to see Home stay down as a screen finger comes and goes.
[Results](FINDINGS.md#51-do-finger-ids-survive-live-gestures) include both readers.

To repeat on hardware, run `./build.sh`. Substitute `a4lite` for `a4` on the Lite.
Leave the reader clear for the first run and let it reboot before the second.

```sh
python run.py a4 captures/gestures-idle-a4.log --gestures idle
python run.py a4 captures/gestures-touch-a4.log --gestures touch
```

Wait for **Touch now**. Allow a short clear interval between gestures.
These times are approximate seconds after the prompt.

| Seconds | Gesture |
|---|---|
| 0–7 | Swipe slowly left to right, then lift. |
| 7–28 | Hold near the left edge halfway down. Add a second finger near the right edge. Shift pressure between fingers without lifting. |
| 28–46 | Pinch slowly, leaving a finger-width gap. Spread again. Lift the left finger, wait, then lift the right. |
| 47–61 | Hold on the right, add the left, then lift the right. Hold the left a few seconds before lifting. |
| 62–82 | Hold Home, add a finger at screen center, lift the screen finger, then release Home. |

On the Lite use the unmarked spot where the A4's Home mark would be, centered
horizontally and halfway down the bezel below the display. Finish with both
hands clear and wait for the summary.

### 52. Read multi-touch reports on interrupt

Replay the [missed releases](FINDINGS.md#52-can-interrupts-deliver-multi-touch-reports)
without hardware. The checker compares every contact, ID, Home flag,
cancellation and clear report with the scripted inputs.

```sh
python3 delivery.py examples/delivery-normal-a4.log.gz
python3 delivery.py examples/delivery-missing-a4lite.log.gz
python3 -m unittest test_delivery
```

To repeat on hardware, run `./build.sh` and substitute `a4lite` for `a4`
on the Lite. Let the reader reboot between commands. Leave the screen
and bezel clear for the first three runs.

```sh
python run.py a4 captures/delivery-idle-a4.log --delivery idle
python run.py a4 captures/delivery-normal-a4.log --delivery normal
python run.py a4 captures/delivery-missing-a4.log --delivery missing
python run.py a4 captures/delivery-touch-a4.log --delivery touch
```

Expect no reads during idle, 384 interrupts in the normal replay and
256 interrupts plus 128 timeouts with release pulses disabled.

For the last run, wait for **Touch now**. You have 45 seconds.

1. Tap the center and lift.
2. Hold a finger on the left, add a second on the right, then lift the
   left finger. Wait a few seconds and lift the right.
3. Hold Home, add a finger at screen center, lift the screen finger and
   then release Home. On the Lite, aim halfway down the bottom bezel at
   its horizontal center.

Pause briefly between gestures. Finish with both hands clear.
