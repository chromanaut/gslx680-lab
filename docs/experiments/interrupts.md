# Report timing, interrupts and wake

[Experiment index](README.md#report-timing-interrupts-and-wake) · [Offline replay](../replay.md) · [Reader setup](../reader.md)

Use the counter build except for the optional OEM comparison in experiment 22.
Run commands from the repository root.

> Before a hardware run, [test the connection](../reader.md#1-test-the-connection-with-the-sparc-counter). Keep USB connected and skip the ESP-IDF flash commands.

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
