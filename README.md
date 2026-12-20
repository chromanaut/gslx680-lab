# GSLX680 lab

Experiments with the Silead touch controller on the Eegoread A4 and A4 Lite.
Replay recorded scans, run SPARC programs on the controller, or trace how raw
sensor readings become screen coordinates, finger IDs and Home presses.

## Replay without hardware

With Python 3.10 or newer, run this from the repository root.

```sh
python3 view.py examples/two-finger-touch.log.gz two-finger.html
```

Open `two-finger.html` locally. Under **Closest pair**, select **57.64 s**
and scrub through the pinch. Set **Markers** to **Signal strength** to compare
the controller’s position (green) with the second peak detected offline (cyan).

[More offline examples](docs/replay.md) cover raw scans, OEM comparisons, timing and startup recovery.

## Run on a reader

Follow the [setup and SPARC counter test](docs/reader.md) to check the USB
connection. Then [record a touch session](docs/experiments/coordinates.md#18-record-touches-without-an-oem-backup)
with the same build. Neither step needs an OEM firmware backup.

> **Keep USB connected and skip the flash commands printed by ESP-IDF.**
> `run.py` runs the experiment in RAM and resets the reader when it finishes.
> If loading fails, reset the reader to return to its installed firmware.

## Explore the lab

| Guide | What you’ll find |
|---|---|
| [Experiment index](docs/experiments/README.md) | Procedures by topic with links to the measurements. |
| [Findings](FINDINGS.md) | Measurements, recordings and limits of the tests on both readers. |
| [Reverse engineering](REVERSE_ENGINEERING.md) | Processor, firmware layout, scan engine and host interface. |
| [Development and releases](docs/development.md) | Adding an experiment, running CI locally and releasing the A4 touch program. |

The [MIT license](LICENSE) covers the project code. Keep OEM backups outside
the repository. The license does not grant rights to distribute the OEM program.
