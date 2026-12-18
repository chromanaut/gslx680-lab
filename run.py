"""Load the A4 probe into ESP32-S3 RAM, check both programs and record alternating scan buffers."""

import argparse
from pathlib import Path
import subprocess
import sys
import time

from esptool.reset import HardReset
import serial
from serial.tools import list_ports

ROOT = Path(__file__).resolve().parent
BUILD = ROOT / "build"


def locate(name, config):
    # Resolve by USB serial each run. macOS can reuse the same port for a different reader.
    lines = config.read_text().splitlines()
    serials = [fields[1].lower() for line in lines
               if len(fields := line.partition("#")[0].split()) == 2 and fields[0] == name]
    if len(serials) != 1:
        raise SystemExit(f"Expected one entry for {name} in {config}")
    ports = [p.device for p in list_ports.comports()
             if p.vid == 0x303a and p.pid == 0x1001 and (p.serial_number or "").lower() == serials[0]]
    if len(ports) != 1:
        raise SystemExit(f"Expected one connected {name}, found {len(ports)}")
    return ports[0]


def command(port, op):
    port.write(op.encode())
    reply = port.readline().decode("ascii").strip()
    if not reply or reply.startswith(("ERROR", "NOT_A4")):
        raise RuntimeError(f"{op} failed with {reply or 'no reply'}")
    return reply


def check(port, op, expected):
    counts = []
    for i in range(3):
        if i:
            time.sleep(0.1)
        reply = command(port, op if not i else "S")
        print(reply)
        tag, chip, signature, count, state, fault, first = reply.split()
        if tag != "S" or signature != expected or first != "01000000":
            raise RuntimeError("Unexpected program signature or reset instruction")
        counts.append(int(count, 16))
    if not counts[0] < counts[1] < counts[2]:
        raise RuntimeError("Counter did not advance")


def capture(port, log, seconds):
    print("Keep the panel clear for five seconds.", flush=True)
    start = time.monotonic()
    index = 0
    announced = False
    while time.monotonic() - start < seconds:
        op = "AB"[index % 2]
        frame = command(port, op)
        elapsed = time.monotonic() - start
        if not frame.startswith("F 5f80 " if op == "A" else "F 60c0 "):
            raise RuntimeError("Unexpected scan buffer")
        print(f"{elapsed:.4f} {frame}", file=log, flush=True)
        if not announced and elapsed >= 5:
            print("Touch now. Hold for a few seconds, lift between targets, then swipe slowly.", flush=True)
            announced = True
        index += 1
        time.sleep(0.013)
    print(f"Recorded {index} buffer reads in {log.name}")


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("device", choices=["a4", "a4lite"])
    parser.add_argument("log", type=Path, nargs="?", help="omit for the independent counter only")
    parser.add_argument("--devices", type=Path, default=Path.home() / ".config/gslx680-lab/devices")
    parser.add_argument("--seconds", type=int, default=90)
    args = parser.parse_args()
    if args.seconds < 6:
        parser.error("allow at least six seconds")
    device = locate(args.device, args.devices)
    if args.log and args.log.exists():
        parser.error(f"{args.log} already exists")
    subprocess.run([sys.executable, "-m", "esptool", "--chip", "esp32s3", "-p", device,
                    "--no-stub", "load-ram", BUILD / "gsl_probe.bin"], check=True)
    time.sleep(0.8)
    with serial.Serial(device, 115200, timeout=5) as port:
        try:
            if command(port, "?") != "A4":
                raise RuntimeError("No A4 response")
            print("   ID       B0       B4       B8       BC       RAM[0]")
            check(port, "C", "47534c31")
            if args.log:
                check(port, "O", "5a5a5a5a")
                with args.log.open("x") as log:
                    capture(port, log, args.seconds)
        finally:
            HardReset(port, uses_usb=True)()


if __name__ == "__main__":
    run()
