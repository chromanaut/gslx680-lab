# GSLX680 lab

Experiments with the Silead touch controller on the Eegoread A4 and A4 Lite.
[Reverse engineering](REVERSE_ENGINEERING.md) explains the processor, firmware layout and host interface.
[Findings](FINDINGS.md) records what we measured on one A4 Lite.

## Replay without hardware

Use Python 3.10 or newer.
Each command creates a new offline HTML file.
Open it locally and select a peak or scrub through the recording.

```sh
python3 -m unittest
python3 view.py examples/sweeps.log.gz sweeps.html
python3 view.py examples/bezel.log.gz bezel.html
```

## Continuous integration

[CI](.github/workflows/ci.yml) runs on pull requests to `main` and pushes to `main`.
To repeat the checks from the repository root, put LLVM's `llvm-mc` and `llvm-objcopy` on PATH and run these commands.

```sh
python3 -m unittest -v
python3 ci.py
```

The checks replay the sensor and handoff recordings and verify both packed SPARC programs in a temporary directory.
They need no hardware, ESP-IDF or OEM backup.
Run them before pushing to catch tracked `.bin`, `.elf`, `.o` and `images.h` files or the known uncompressed V1.1.7 table under another name.
CI runs after publication, so keep backups outside the repository.

## Run on a reader

Use an ESP-IDF 6.1 shell with its Python environment active, plus LLVM with the SPARC backend.
Set `LLVM_BIN` to the directory containing `llvm-mc` and `llvm-objcopy` if necessary.
Run `python -m serial.tools.list_ports -v` and identify the reader by its USB serial.
Put a line like `a4lite 02:00:00:00:00:01` with its real serial in `~/.config/gslx680-lab/devices`, or pass `--devices FILE` to use another list.
Use `a4` for the full model.

The runner interrupts the reader, loads a temporary ESP32-S3 bridge over USB and resets the board on exit.
Keep USB connected.
If loading fails, reset the reader.
**Use only the runner. Ignore the flash instructions printed by ESP-IDF.**
The bridge and controller programs run entirely in RAM.

### 1. Execute our SPARC counter

```sh
./build.sh
python run.py a4lite
```

This build needs no OEM image.
It checks the startup instruction, program signature and three increasing counts.

### 2. Record raw scans with the OEM program

```sh
./build.sh /path/to/local-v1.1.7-backup.bin
python run.py a4lite captures/session.log --seconds 90
python3 view.py captures/session.log captures/session.html
```

This repeats the counter test, then loads the verified digitizer program from a local A4 or Lite backup.
Keep the screen clear for the first five seconds.
Hold the center and each corner, lift between touches and sweep slowly along each axis.
Test the bezel separately, including the bottom center.
Use a new output name for each run.

The packed OEM table and bridge image stay in the ignored build directory.
Keep the backup outside this project and do not distribute the generated bridge image.
The MIT license covers project code.
It does not grant rights to the OEM program.

### 3. Observe the scan engine after a software restart

Use the build with the local backup from experiment 2.

```sh
python run.py a4lite captures/handoff.txt --handoff
```

After checking the counter and OEM startup, the bridge keeps GPIO3 high, replaces pages zero and one with the [monitor](firmware/monitor.s) and performs the software restart.
The monitor reads the acquisition registers without changing them.
Each of the 24 records starts with elapsed seconds and the letter `M`.
The next three words hold the signature (`47534C32`), heartbeat and index change count.
The remaining words hold four address slots, the current index and the first word at each original buffer address.
The monitor reads the slots once at startup, then polls the index and both sample words.
The bridge reads the samples and counters in separate I²C transactions.
Numbers after M are hexadecimal.
The runner requires an advancing heartbeat even when the scan index stays still.
See [the two recorded runs](FINDINGS.md#3-can-the-scan-engine-keep-running-after-software-restart) for how to interpret the result.
