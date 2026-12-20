# Baseline drift, startup and lift recovery

[Experiment index](README.md#baseline-drift-startup-and-lift-recovery) · [Offline replay](../replay.md) · [Reader setup](../reader.md)

All runs use the counter build without an OEM backup.
Run commands from the repository root.

> Before a hardware run, [test the connection](../reader.md#1-test-the-connection-with-the-sparc-counter). Keep USB connected and skip the ESP-IDF flash commands.

## 25. Check the fixed baseline

Use the counter build without an OEM backup. For both tests, keep the panel and bezel clear from startup through reset.
Keep the host awake and connected over USB.

**Does the reader see a false touch?** Run the normal interrupt reader for 30 minutes.

```sh
python run.py a4lite captures/idle-30m.log --reader idle --seconds 1800
python3 -m lab.reader captures/idle-30m.log
```

Look for zero rising edges and zero report reads. The runner also checks the controller heartbeat before and after the recording.

**How close does the sensor get to a false touch?** Wait for the reader to reboot, then try a one-minute recording.

```sh
python run.py a4lite captures/drift.log --drift 60
python3 -m lab.drift captures/drift.log --channels
```

Compare the screen and bezel peaks in each buffer with the threshold of 180.
If there is a crossing, use `--around` with the first scan number in the summary to see the neighboring scans.
For example, `python3 -m lab.drift captures/drift.log --around 128` shows scans 124–132.

For a longer test, change the filename and the duration in seconds. Allow about 160 MB for eight hours.
The diagnostic keeps the same baseline throughout. Use `--blocks FIRST LAST` to summarize just the untouched
part of a run with gestures at either end. Blocks start at 1 and cover 64 scans each.
Check the elapsed time in the summary. A missing block or final heartbeat invalidates the recording.
[Our results](../../FINDINGS.md#25-does-the-fixed-baseline-stay-clear-at-idle) distinguish the two tests.

### Check the recorder before a long run

Rebuild the RAM bridge and use the matching runner. Choose `--short-bezel`
to test the 16-scan baseline with separate screen and Home reports. The
original `--drift` and `--bezel` modes still use 64 baseline scans.

```sh
python run.py a4 captures/short-bezel.log --short-bezel 60
python3 -m lab.drift captures/short-bezel.log
python3 -m lab.drift examples/short-bezel-stress-a4.log.gz --around 80
```

Check that the first block spans scans 17–80. Use `--contacts` to locate
the evening and morning gestures. For the untouched interval, use
`--blocks FIRST LAST` with only complete clear blocks between those sets.
Require at least 28,800 seconds between the first and last observations
for an eight-hour test. Allow extra time for the gestures and block boundaries.

Starting with the first block request, the ESP32 copies and checks each completed block
independently of USB. It can hold 16 blocks, about 19 seconds at 54 scans per second.
The log records the reader time when the block became available to copy, the heartbeat,
`q` for the number of other blocks waiting at send time and `t` for copy time in microseconds.
Replay also accepts older logs without these fields.

For a short stress check, start a 60-second capture. After several blocks arrive, suspend
only the host recorder for ten seconds, then resume it. In a POSIX shell use Ctrl+Z,
then `sleep 10 && fg`. Repeat once after the queue drains. Replay the complete log.
Expect a nonzero maximum pending count, continuous scans and a final heartbeat.
A full queue that cannot accept the next block invalidates the run. Start a fresh capture
after any error. Keep the computer awake for the entire experiment.

## 26. Time controller startup

Use the counter build without an OEM backup. Leave the screen and bezel untouched for about two minutes.

```sh
python run.py a4lite captures/boot.log --boot
python3 -m lab.boot captures/boot.log
```

The bridge resets the touch controller 120 times over USB power. Each group of four uses 32, 16, 8 and 4 baseline
samples per buffer, in that order. The reader itself stays on.

Look for **30/30** clean starts in each group. The total runs from reset assertion to two matching reads of
the first usable report. The next scan must also be clear. Compare the median and 95th percentile in milliseconds.
[Our results](../../FINDINGS.md#26-how-long-does-controller-startup-take) cover untouched startup only.

## 27. Start with a finger on the screen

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
[Our recording](../../FINDINGS.md#27-what-happens-with-a-finger-down-at-startup) includes three misses.

## 28. Recover after lifting a finger held through startup

Use the counter build without a backup. These modes select a separate controller program.
Keep the screen clear for the reference at the start of each command.

```sh
python run.py a4lite captures/recovery-idle.log --held-start recover-idle
python run.py a4lite captures/recovery-touch.log --held-start recover-touch
```

Wait for the reader to restart between commands. For the first run leave the screen untouched.
For the second, follow the [same ten hold, lift and tap cues](#27-start-with-a-finger-on-the-screen).
Look for 10/10 clean trials in each run. For each tap compare the uncorrected peak with the second value
in the tap peak pair, the corrected peak. [Our results](../../FINDINGS.md#28-can-the-controller-recover-when-the-finger-lifts)
include three idle runs.

Compare the original recording with the two-row model, then check the new controller recording.

```sh
python3 -m lab.held examples/held-touch.log.gz
python3 -m lab.held examples/held-touch.log.gz --model
python3 -m lab.held examples/recovery-touch.log.gz
```

## 29. Test quick retaps and long holds

Use the counter build without a backup. Start with the screen clear. This uses the unchanged
[recovery program](#28-recover-after-lifting-a-finger-held-through-startup).

```sh
python run.py a4lite captures/window.log --held-start recover-window
python3 -m lab.held captures/window.log --compare
```

- **Six quick retaps.** Hold the center until **Again**. Lift and immediately tap the same spot once.
- **Three long holds.** Hold the center until **Lift**, about 13 seconds. Lift fully and wait for **Tap** before tapping once.

Leave the screen clear between rounds. The gap is the number of clear scans between contacts.
If no distinct tap is visible in the reference, replay marks the attempt unresolved.
The first summary scores the controller. The extra lines from `--compare` estimate the effects of changing
one or both timing limits using only the middle two rows. [Our results](../../FINDINGS.md#29-when-does-lift-recovery-miss-a-tap)
include both kinds of miss.

## 30. Test six-scan lift recovery

Use the counter build without a backup. Keep the screen and bezel clear for about two minutes.

```sh
python run.py a4lite captures/six-idle.log --held-start six-idle
```

Look for a clear reference through scan 1,089 and 30/30 clean starts. Wait for the reader to reboot.
Start the next run with the panel clear and follow the [same nine gestures](#29-test-quick-retaps-and-long-holds).

```sh
python run.py a4lite captures/six-window.log --held-start six-window
python3 -m lab.held captures/six-window.log --compare
```

For the ten trials with a pause between lift and tap, use `--held-start six-touch` with a fresh log path.
[Our results](../../FINDINGS.md#30-do-six-stable-scans-and-a-longer-search-prevent-missed-taps) cover the idle and nine-gesture runs.

## 31. Test channels that settle one scan later

Use the counter build without a backup. Start with the screen and bezel clear.

```sh
python run.py a4lite captures/join-idle.log --held-start join-idle
```

Wait for the clear reference through scan 1,089, 30/30 clean starts and the reader reboot.
Run the [six quick retaps and three long holds](#29-test-quick-retaps-and-long-holds) with the new program.

```sh
python run.py a4lite captures/join-window.log --held-start join-window
python3 -m lab.held captures/join-window.log --compare
```

Each correction line lists the channel numbers and amounts added, first at the lift decision and again one scan
later. An empty second group means no additions. For either six-scan recording, `--compare` flags any change in
the two-row tap peak when allowing one extra scan at the recorded decision. The timing summaries below it
simulate independent searches using just those rows. [Our results](../../FINDINGS.md#31-can-a-channel-join-the-correction-one-scan-later)
include a replay of the earlier missed tap.

## 32. Test five-scan lift recovery

Use the counter build without a backup. Keep the screen and bezel clear until the reference reaches
scan 1,089 and all 30 untouched starts finish. Allow about two minutes.

```sh
python run.py a4lite captures/five-idle.log --held-start five-idle
```

After the reader reboots, start with the panel clear. Follow the [same nine gestures](#29-test-quick-retaps-and-long-holds).

```sh
python run.py a4lite captures/five-window.log --held-start five-window
python3 -m lab.held captures/five-window.log --compare
```

The first summary scores the controller. The last two lines compare six and five stable scans with a
one-scan follow-up in both cases. Use the same `--compare` option on the earlier window logs to check
whether a shorter wait would have helped on the same gestures. The models see only two sensor rows.
[Our results](../../FINDINGS.md#32-does-five-scan-recovery-catch-quick-retaps) compare the earlier misses with two new taps.
