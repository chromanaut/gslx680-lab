# Multi-touch reports and gestures

[Experiment index](README.md#multi-touch-reports-and-gestures) · [Offline replay](../replay.md) · [Reader setup](../reader.md)

Each experiment starts with an offline replay. Use the counter build for bridge captures. [Experiments 194](#194-check-release-timing-in-the-reader) and [195](#195-repeat-the-reader-test-on-the-marked-a4) use a separate reader app.
Run commands from the repository root.

> Before a bridge run, [test the connection](../reader.md#1-test-the-connection-with-the-sparc-counter). Keep USB connected and skip the ESP-IDF flash commands.

## 49. Read two fingers and Home in one burst

Check the [24-byte report](../../REVERSE_ENGINEERING.md#multi-touch-report) offline
with either saved run. [Results](../../FINDINGS.md#49-can-one-read-carry-two-fingers-and-home)
include a mixed coordinate caught during a lift.

```sh
python3 -m lab.multi examples/multi-a4.log.gz
python3 -m lab.multi examples/multi-a4lite.log.gz
python3 -m unittest tests.test_multi
```

To test the bus, run `./build.sh` and choose the command for the connected reader.
The controller cycles through fixed points in RAM. No gestures are needed.

```sh
python run.py a4 captures/multi-a4.log --multi
python run.py a4lite captures/multi-a4lite.log --multi
```

Look for **2,048 verified** on each reader. Retries are expected when the controller
updates a report during a read. Run `python3 -m lab.multi captures/multi-a4.log` to
check a saved capture again. The verifier checks every accepted report against
the expected contacts and confirms that every discarded burst needed a retry.

## 50. Time the combined touch program

Verify the saved reports, scan numbers and GPIO9 pulses with Python alone.

```sh
python3 -m lab.combined examples/combined-idle-a4.log.gz
python3 -m lab.combined examples/combined-replay-a4lite.log.gz
python3 -m unittest tests.test_combined_scans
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
[Results](../../FINDINGS.md#50-does-the-combined-touch-program-fit-in-one-scan)
include both readers and the most demanding inputs tested.

## 51. Follow live fingers and Home

Create an offline replay from either reader's recording.

```sh
mkdir -p build
python3 -m lab.gestures examples/gestures-touch-a4.log.gz --html build/a4-replay.html
python3 -m lab.gestures examples/gestures-touch-a4lite.log.gz --html build/lite-replay.html
python3 -m unittest tests.test_gestures
```

Open a replay and jump to **Contact 2**. Watch the outer ring change sides as
the stronger signal changes. The numbered fingers should stay on their own
sides. Use **Contact 4** to see Home stay down as a screen finger comes and goes.
[Results](../../FINDINGS.md#51-do-finger-ids-survive-live-gestures) include both readers.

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

## 52. Read multi-touch reports on interrupt

Replay the [missed releases](../../FINDINGS.md#52-can-interrupts-deliver-multi-touch-reports)
without hardware. The checker compares every contact, ID, Home flag,
cancellation and clear report with the scripted inputs.

```sh
python3 -m lab.delivery examples/delivery-normal-a4.log.gz
python3 -m lab.delivery examples/delivery-missing-a4lite.log.gz
python3 -m unittest tests.test_delivery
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

## 53. Reset with a clear panel or a finger held down

[Replay the results](../../FINDINGS.md#53-does-multi-touch-survive-a-controller-reset)
from either reader without hardware. The [reset protocol](../../REVERSE_ENGINEERING.md#multi-touch-reset-trials)
explains the timing and heartbeat checks.

```sh
python3 -m lab.starts examples/starts-idle-a4.log.gz
python3 -m lab.starts examples/starts-home-a4lite.log.gz
python3 -m lab.starts examples/starts-center-a4lite.log.gz
python3 -m unittest tests.test_starts
```

To repeat, run `./build.sh`. Use `a4lite` for the Lite. Let the reader
reboot between commands.

```sh
python run.py a4 captures/starts-idle-a4.log --multi-start idle
python run.py a4 captures/starts-home-a4.log --multi-start home
python run.py a4 captures/starts-center-a4.log --multi-start center
```

Leave the screen and bezel clear for the first run (about four minutes).
After 30 resets and a full recovery window, the bridge watches GPIO9 and
checks the scan counter for 120 seconds. Use `--seconds 1800` to extend
just that last interval to 30 minutes. Keep the host awake and USB connected.

Look for 30 clean starts, the recovery window closing at scan 1,089 and
a full idle interval without GPIO9 activity.

Follow the terminal prompts for the two remaining runs. Hold each position
until prompted to lift.

- **Home** — Hold Home through reset, lift, then hold Home again. Add a
  finger at screen center. Lift Home first, then the screen finger. On
  the Lite use the unmarked spot halfway down the bottom bezel, centered
  left to right.
- **Center** — Hold screen center through reset, lift, then hold center
  again. Add a second finger near the right edge at the same height.
  Lift the center finger first, then the right finger.

In both held trials, expect no contact during startup, a correction after
lifting and one continuous overlap when the second finger joins. The
second contact should remain active until you lift it.

### Compare a shorter calibration

The experimental [combined8.s](../../firmware/combined8.s) averages eight
scans per bank, down from 32. Replay the [reset measurements](../../FINDINGS.md#shorter-calibration)
on either device without hardware.

```sh
python3 -m lab.starts examples/starts-short-idle-a4.log.gz
python3 -m lab.starts examples/starts-short-idle-a4lite.log.gz
python3 -m lab.starts examples/starts-short-home-a4.log.gz
python3 -m lab.starts examples/starts-short-center-a4lite.log.gz
```

Build the current RAM bridge with `./build.sh`. Follow the same instructions
as above, replacing `--multi-start` with `--short-start` and using fresh logs.

```sh
python run.py a4 captures/short-idle-a4.log --short-start idle
python run.py a4 captures/short-home-a4.log --short-start home
python run.py a4 captures/short-center-a4.log --short-start center
```

Expect the first complete report at scan 17, all 30 clean resets, and
the untouched recovery window closing at scan 1,041. Check for no spurious
touches, corrections or interrupts and a two-minute idle watch. For held
starts, put the first finger in place before reset. Both held recordings
now cover 1,512 scans to allow enough time for the last release. Require
the same lift, overlap and release sequence as before.

## 77. Compare one-scan and three-scan taps

Use the [interrupt recorder](../../REVERSE_ENGINEERING.md#interrupt-driven-multi-touch-reads)
from experiment 52. The two taps alternate on electrode 52. One reaches
254 for a single scan. The other reaches 254, 277 and 307 on consecutive
scans. Each tap ends with two clear scans. These levels come from
[trial 4](../../FINDINGS.md#75-what-did-the-a4-report-on-real-short-retaps).
Holding the location fixed isolates duration from finger motion.

Build with `./build.sh`. Leave the screen and bezel clear, and let the
reader reboot between runs. The bridge supplies the inputs in RAM.

```sh
python run.py a4 captures/delivery-taps-a4.log --delivery taps
python run.py a4 captures/delivery-taps-missing-a4.log --delivery taps-missing
python run.py a4 captures/delivery-taps-skip-a4.log --delivery taps-skip
```

Each run has 64 pairs. Check every scan number, contact ID and position.
Count a tap only when a press is followed by a clear. Consecutive active
reports belong to the same press.

- `taps` reads every interrupt.
- `taps-missing` suppresses release pulses on the controller. Expect the
  30 ms active timeout to read each clear before the next tap.
- `taps-skip` discards the first press interrupt of every tap on the
  ESP32. A clear without a preceding press counts as a miss.

Run the offline check without a reader.

```sh
python3 -m unittest tests.test_delivery
```

The test builds synthetic reports from the Python controller model.
Its timestamps are illustrative. To check a recording from the bridge,
run `python3 -m lab.delivery` with the corresponding log path.

See the [results](../../FINDINGS.md#77-does-one-scan-deliver-a-complete-tap).

## 78. Check tap delivery on the marked A4

Replay the three hardware recordings and compare them with the
[experiment 77](#77-compare-one-scan-and-three-scan-taps) model.

```sh
python3 -m lab.delivery examples/delivery-taps-a4.log.gz
python3 -m lab.delivery examples/delivery-taps-missing-a4.log.gz
python3 -m lab.delivery examples/delivery-taps-skip-a4.log.gz
python3 -m unittest tests.test_delivery
```

The test compares scan numbers, contact IDs, positions and interrupt
or timeout status. The normal run also measures the time from the first
read's completion to the clear interrupt for each tap length. The
controller publishes the clear before the interrupt, so this interval
is only an estimate of the time available to read a press.

To repeat on hardware, use the three commands in experiment 77 with
the marked A4. Compare the [counts and timings](../../FINDINGS.md#78-does-the-marked-a4-deliver-one-scan-taps).

## 190. Measure delivery across one clear scan

[Experiment 189](../../FINDINGS.md#189-can-a-release-get-lost-between-a-swipe-and-a-tap)
modeled losing the only clear report. Test whether a 30 ms timeout
can still read it when the release interrupt is suppressed.

Use the [reader candidate](startup.md#181-run-the-packed-reader-candidate-in-qemu)
with fixed sensor deltas after its 16 calibration scans. Wait eight
quiet scans. Starting on scan 25, repeat the following eight scans
64 times at electrode 52, peak 254 and ID 1.

| Scans in pair | 1–3 | 4 | 5 | 6–8 |
|---|---|---|---|---|
| Report | Press | Clear | Tap | Clear |

The normal probe pulses on every active scan and the first clear
after each contact. The second probe suppresses both release pulses.
In QEMU, compare both probes and the unchanged candidate against the
same Python predictions. Give the probes quiet sensor buffers so
the fixed input code must produce the contacts itself.

```sh
python3 -m tools.reader_sim --single-clear
python3 -m unittest tests.test_single_clear
```

For [hardware setup](../reader.md), build with `./build.sh`. Keep
the panel and bezel clear and let the Lite reboot between runs.

```sh
python run.py a4lite captures/delivery-single-clear-a4lite.log --delivery single-clear
python run.py a4lite captures/delivery-single-clear-missing-a4lite.log --delivery single-clear-missing
```

Require the first heartbeat at scan 17. An earlier bridge build
waited 800 ms and started at scan 42. Discard that run. Arm the
listener after 150 ms, during calibration. Stop on the last
pair's release so a missing intervening clear cannot pull in
another pair. Check all active scans, positions, IDs, timestamps
and read sources. Count a skipped intervening clear as a join
and score late final clears separately.

See the [Lite results](../../FINDINGS.md#190-can-a-timeout-catch-a-single-clear-scan).

## 191. Delay the release read

Use the [single-clear probe](#190-measure-delivery-across-one-clear-scan)
with release interrupts disabled. Leave the panel and bezel clear.
Follow the [hardware setup](../reader.md), build with `./build.sh`,
then let the Lite reboot between runs.

```sh
python run.py a4lite captures/delivery-delay-up-a4lite.log --delivery delay-up
python run.py a4lite captures/delivery-delay-down-a4lite.log --delivery delay-down
```

After the third active scan the bridge waits 30 ms for the missing
release interrupt. Before reading the report it waits an extra
0, 1, 2, 2.5, 3, 3.5, 4 or 5 ms. Repeat this sequence eight times
then reverse the order in the second run. Keep the final release
timeout unchanged. The `W` line follows the delayed read and records
the timeout timestamp and requested delay in microseconds. Check
the actual delay against the request within 100 µs.

Allow the next tap edge to arrive while the timeout read is pending.
Count the pair as separate only if the timeout reads the clear.
If it reads the same tap scan and point as the queued edge, count
one join. Retain both reads in the log. Verify the contact sequence
after removing only that duplicate. Reject missing active reports,
unexpected IDs, cancellations and incomplete final lifts.

Replay the [two runs](../../FINDINGS.md#191-how-much-delay-hides-a-one-scan-release)
and check the transition on the microsecond scale. The three
values at the end of each timing row give the minimum, median and maximum time
from read start to tap interrupt. Negative values mean the edge
arrived before the read began.

## 192. Compare a 24 ms release timeout

Use the [normal single-clear control](#190-measure-delivery-across-one-clear-scan)
and [both delay sweeps](#191-delay-the-release-read). Change only
the bridge's active wait from 30 to 24 ms, including the wait for
the final lift. The 6 ms reduction exceeds the largest injected
delay by 1 ms. Check whether the bridge now reads too early.

After [setup](../reader.md) and `./build.sh`, leave the Lite clear
and let it reboot between runs.

```sh
python run.py a4lite captures/delivery-single-clear-24-a4lite.log --delivery single-clear-24
python run.py a4lite captures/delivery-delay-up-24-a4lite.log --delivery delay-up-24
python run.py a4lite captures/delivery-delay-down-24-a4lite.log --delivery delay-down-24
```

Check for `24` on both heartbeat markers. The 1 ms FreeRTOS tick
can start the countdown immediately, so allow a minimum wait of
23 ms. Measure from the end of the preceding active read to timeout,
before the extra delay. Require all 64 pairs per run to match the
normal control by scan, ID, position and both releases. Check for
early timeouts with normal interrupts and retries or duplicate scans
in either sweep. Compare the [Lite results](../../FINDINGS.md#192-does-a-24-ms-timeout-preserve-the-release).

## 193. Compare both release timeouts on the marked A4

Repeat [Experiment 192](#192-compare-a-24-ms-release-timeout)
on the marked A4. Use one bridge build for both timeout settings.
Run both normal controls first, then alternate which timeout runs
first for the ascending and descending sweeps. Keep the display
and Home clear. Let the reader restart between commands.

```sh
python run.py a4 captures/delivery-single-clear-a4.log --delivery single-clear
python run.py a4 captures/delivery-single-clear-24-a4.log --delivery single-clear-24
python run.py a4 captures/delivery-delay-up-a4.log --delivery delay-up
python run.py a4 captures/delivery-delay-up-24-a4.log --delivery delay-up-24
python run.py a4 captures/delivery-delay-down-24-a4.log --delivery delay-down-24
python run.py a4 captures/delivery-delay-down-a4.log --delivery delay-down
```

For each normal control require 384 interrupt reads and no timeouts.
For the sweeps, suppress both release interrupts and impose 0–5 ms
of additional delay only before the intervening read. Compare
joins at each delay and check that the shorter wait preserves
both lifts at the original scan numbers. Replay the
[results](../../FINDINGS.md#193-does-the-shorter-wait-also-work-on-the-marked-a4)
with `python3 -m unittest tests.test_release_timeout`.

## 194. Check release timing in the reader

Replay the [Lite run](../../examples/reader-load-24-a4lite.log.gz)
and compare the [results](../../FINDINGS.md#194-can-the-lite-still-read-both-releases-during-page-turns).

```sh
python3 -m lab.reader_load examples/reader-load-24-a4lite.log.gz
python3 -m unittest tests.test_reader_load
```

The [diagnostic patch](reader-load.patch) applies to
[Biblionaut ffd752fa](https://github.com/chromanaut/biblionaut/tree/ffd752faca84c08f430a1d916eb97b449539298d).
Use a separate checkout of that revision with its ESP-IDF environment
and LLVM tools available. From the lab root, set `READER` to that checkout.

```sh
git -C "$READER" apply "$PWD/docs/experiments/reader-load.patch"
python3 - "$READER" <<'ASSEMBLE'
from pathlib import Path
import sys
from tools.images import assemble

out = Path(sys.argv[1]).resolve() / "build"
out.mkdir(exist_ok=True)
(out / "gslx680.bin").write_bytes(assemble(out, "single_clear_missing"))
ASSEMBLE
(cd "$READER" && tools/idf --board eegoreada4 -DBN_BOOK_VIEWER=ON build)
```

**This build replaces the reader app if flashed.** It ignores real
touches and navigates automatically at every boot. The offline replay
needs no reader. For a hardware repeat, use a test reader with a book
open before its last page. The viewer may update reading history.
Verify the device and partition layout, save and verify the installed
app, and use only the matching app partition for the diagnostic.
Keep USB connected and leave the keys and panel alone. Capture about
43 seconds from reboot with Biblionaut's `bn-trace --seconds 43 PORT`.
Restore the original app even on failure and check its boot identity
and touch status. Keep the raw log private. Extract only numeric records
from the decoded trace for replay.

```sh
sed -nE 's/^.* log  LAB ([DBE] [0-9 ]+)$/\1/p' reader.log | gzip -n > reader-load.log.gz
python3 -m lab.reader_load reader-load.log.gz
```

The [fixed program](../../firmware/single_clear_missing.s) starts on
scan 25 and repeats every eight scans. Require a down, two unchanged
reads, a lift, another down and a lift at offsets 0–5. Only active
scans raise interrupts. Require the two timeout reads to start at
least 24,000 µs after the preceding read ends. Reject stale scans,
retries, gaps, or an interrupt arriving before the previous read ends.

- `D` records the sequence, IRQ time (zero on timeout), read start,
  read end, scan number, burst count and event kind (3 down, 0 unchanged,
  5 lift). All times use the same microsecond clock.
- `B` and `E` record the action index, time, menu visibility and
  whether the page differs from the starting page. The reader issues
  Down, Up, Confirm and Back three times through the viewer's input
  handler. Each action must reach its expected page or menu state
  with the panel idle before the next. Require at least one entire
  lift read inside each interval. Match by timestamps because the
  reader drains touch records asynchronously.

## 195. Repeat the reader test on the marked A4

Compare the [marked A4](../../examples/reader-load-24-a4.log.gz)
and [Lite](../../examples/reader-load-24-a4lite.log.gz) recordings offline.

```sh
python3 -m lab.reader_load examples/reader-load-24-a4.log.gz
python3 -m lab.reader_load examples/reader-load-24-a4lite.log.gz
python3 -m unittest tests.test_reader_load
```

For hardware, follow the [temporary app procedure](#194-check-release-timing-in-the-reader)
with the same binary. Verify the marked A4 by USB identity and save
its own app before starting. Keep Home and the panel clear. Restore
that app afterward and verify the boot identity, reading position
and touch status.

Require all 12 transitions, every active scan, both first-clear lifts
per complete pair and no retries or early timeouts. Compare the
[shortest margins](../../FINDINGS.md#195-does-the-marked-a4-catch-both-releases-under-reader-load)
for pages and menus separately. Count a lift if the read falls wholly
inside the action. For the margin, also require the next tap interrupt
within that same action. Exclude final lifts and any unfinished pair
without a tap from the margin calculation.
