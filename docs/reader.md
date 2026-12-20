# Run on a reader

[Lab overview](../README.md) · [Experiment index](experiments/README.md) · [Offline replay](replay.md)

Start with the counter test. It runs a small SPARC program on the touch controller
without a firmware backup. The same build can record raw scans and run the independent touch programs.

> **Keep USB connected and skip the flash commands printed by ESP-IDF.**
> `run.py` pauses normal operation, runs the experiment in RAM and resets the reader when it finishes.
> If loading fails, reset the reader to return to its installed firmware.

## Set up the tools

1. Install [ESP-IDF 6.1 for the ESP32-S3](https://docs.espressif.com/projects/esp-idf/en/v6.1/esp32s3/get-started/index.html) and open a shell with its Python environment active.
2. Install LLVM with the SPARC backend.
   The build needs `llvm-mc` and `llvm-objcopy` on your `PATH` or in the directory named by `LLVM_BIN`.
3. Run the commands below from the repository root.

On macOS with [Homebrew](https://formulae.brew.sh/formula/llvm), you can set up LLVM with these commands.

```sh
brew install llvm
export LLVM_BIN="$(brew --prefix llvm)/bin"
```

## Register your reader once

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

## 1. Test the connection with the SPARC counter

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

Compare with the [recorded counter values](../FINDINGS.md#1-independent-execution).

## Choose a capture

Wait for the reader to reboot between runs. Use a fresh filename for each log and HTML replay.
The build creates the ignored `captures/` and `build/` directories.

- [Record a 90-second touch session](experiments/coordinates.md#18-record-touches-without-an-oem-backup) with the counter build, then open the heatmap.
- [Follow two fingers and Home](experiments/multi-touch.md#51-follow-live-fingers-and-home) with the same build.
- [Browse all experiments](experiments/README.md) to choose another test.

## When you need an OEM backup

Experiments 2–5, 7–15 and the optional OEM comparison in 22 use the original
touch program from an A4 or A4 Lite V1.1.7 backup. Keep the backup outside
the repository and follow the [OEM build instructions](experiments/startup.md#2-record-and-replay-a-touch-session).
Run `./build.sh` without a backup to return to the counter build.
