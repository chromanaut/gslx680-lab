# Report timing, interrupts and wake

[Experiment index](README.md#report-timing-interrupts-and-wake) · [Offline replay](../replay.md) · [Reader setup](../reader.md)

Use the counter build for experiments 21–24 except for the optional OEM comparison in experiment 22.
[Experiment 196](#196-check-reader-wake-on-battery) uses a temporary reader app.
Run commands from the repository root.

> Before a bridge run, [test the connection](../reader.md#1-test-the-connection-with-the-sparc-counter). Keep USB connected and skip the ESP-IDF flash commands.

## 21. Measure compact report delivery

Use the counter build without an OEM backup. Keep the screen clear through startup.

```sh
python run.py a4lite captures/compact.log --compact 60
```

When the terminal prints **Touch now**, hold the center, swipe slowly across the screen and hold the bottom-center bezel.
Lift between gestures. The terminal shows changes and saves every poll, including repeats.

**Distinct reports/s** counts new scan numbers. **Missed** counts gaps between them.
**Reader time per poll** includes retries to obtain two matching reads.
To see the [timing summary](../../FINDINGS.md#21-how-fast-can-the-reader-receive-coordinates) again, run the following command.

```sh
python3 -m lab.compact captures/compact.log
```

For an idle comparison, run both commands with the screen clear throughout, waiting for the reader to reboot between them.

```sh
python run.py a4lite captures/compact-idle.log --compact 10
python run.py a4lite captures/diagnostic-idle.log --coordinates 10
```

## 22. Test the touch interrupt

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

To [compare with the OEM touch program](../../FINDINGS.md#22-can-the-controller-signal-a-new-report), rebuild with a local backup as in [experiment 2](startup.md#2-record-and-replay-a-touch-session).
Repeat the same gestures when prompted.

```sh
python run.py a4lite captures/irq-oem.log --irq oem --seconds 60
```

## 23. Read on interrupt and recover a missed release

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
[Our results](../../FINDINGS.md#23-can-the-reader-stop-polling-while-idle) include the timing of the recovery check.

## 24. Wake the reader from light sleep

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
Look for one GPIO wake and a position near the center. [Our results](../../FINDINGS.md#24-can-touch-wake-the-reader-from-light-sleep) cover one A4 Lite.

## 196. Check reader wake on battery

Replay the marked A4 recordings offline. The first recorder filled up.
Only use `--partial` to inspect the retained prefix of an incomplete run.

```sh
python3 -m lab.reader_wake --partial examples/reader-wake-partial-a4.log.gz
python3 -m lab.reader_wake examples/reader-wake-a4.log.gz
python3 -m unittest tests.test_reader_wake
```

**This diagnostic temporarily replaces the reader app.** It records
actual touches but keeps them out of the UI. Use the app backup and
restoration procedure in [Experiment 194](multi-touch.md#194-check-release-timing-in-the-reader).
Use a separate [Biblionaut ffd752fa](https://github.com/chromanaut/biblionaut/tree/ffd752faca84c08f430a1d916eb97b449539298d)
checkout with its ESP-IDF environment and LLVM tools, and set `READER`
to its absolute path. Apply only the [wake patch](reader-wake.patch).

```sh
git -C "$READER" apply "$PWD/docs/experiments/reader-wake.patch"
python3 -m tools.reader_candidate --out "$READER/build"
(cd "$READER" && tools/idf --board eegoreada4 -DBN_BOOK_VIEWER=ON build)
```

1. Verify the diagnostic boot and leave the glass and Home untouched
   on USB for the first minute. Check that the last field in each
   `WAKE USB` line stays zero. The normal reader prevents light sleep
   throughout this minute and whenever it detects external power.
2. Unplug, set the reader flat and wait five seconds. Tap the center
   six times, four seconds apart. At the next two four-second marks,
   hold the same spot for about a second each time. Stay clear of
   the bottom edge. No page turns are expected.
3. Leave it unplugged until 46 seconds after disconnect. After 45 seconds
   on battery the diagnostic keeps the CPU awake for USB. Reconnect
   and capture with `bn-trace --no-reset --seconds 17 PORT` to a private
   log. Resetting the device erases the in-memory recording. Copy one
   full block from `WAKE B` to `WAKE E`, dropping all text through
   `WAKE ` on each line. Save only these numeric records in a gzip file.
   Restore and verify the original app before interpreting the run.

The 512-record buffer replaces the first run's 200 slots in retained
memory. The controller program, interrupt handling and timer are the
same. `B` contains start and end times, sleep count, microseconds asleep,
read count, lost reads and timer expirations. Each `D` records the read
index, signal time, read start and end, scan, cumulative sleeps and flags.
Times use microseconds. `E` repeats the read count.

Bits 0–2 mark a rising edge, a GPIO wake after positive sleep time and
the fallback wake path, respectively. More than one source may be
present. A wake timestamp takes precedence over the edge time. Bits 3
and 4 mean a timer was armed and stopped. Bits 8–15 count successful
bursts. The upper bits hold the input event (0 none, 3 down, 4 move,
5 lift). Compare scan numbers as well as events. A repeated scan must
never emit a second event.

Group successive presses separated by less than two seconds from the
preceding lift (half the cue spacing). Inspect all eight groups for a
GPIO wake at the first down, an uninterrupted run of active scans and
a lift with the timer cancelled. Report extra contacts even when no
samples were lost. [Results](../../FINDINGS.md#196-does-touch-wake-the-marked-a4-on-battery).
