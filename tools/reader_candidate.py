"""Experiment 181. Build the unmodified confirmed-retry reader image without changing the release."""

import argparse
import hashlib
from pathlib import Path
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory

from lab.paths import ROOT
from tools import images


PROGRAM = "confirmed_retry"
PAGES = 37
SIGNATURE = 0x47534C60
BASELINE = 16
# Pin the bytes exercised in Experiment 181. Re-run the full simulation before updating.
PACKED_SHA256 = "d31ca8dff0c7886786df56df9c8ba045b9dc3e58abc03de8359f4329f2b3628a"
SOURCES = (
    "confirmed_retry.s", "approach_wait.s", "snapshot_support.s", "snapshot_probe.s",
    "margin.s", "secondary.s", "rise.s", "rise.inc", "single.inc", "second.inc",
    "combined.s", "dual.s", "live_peaks.s", "independent_coordinates.s",
    "independent_touch.s", "independent.s", "sequence.inc", "coordinates.inc",
    "recovery.inc", "drift.inc", "tracking.inc", "multi.inc",
)


def decode(packed):
    if len(packed) != 129 * PAGES or packed[::129] != bytes(range(PAGES)):
        raise ValueError("invalid reader candidate page count or order")
    return b"".join(struct.pack(">32I", *words) for words in struct.iter_unpack("<x32I", packed))


def verify(out, packed):
    """Rebuild from just the candidate sources. Also used by the public checkout check."""
    text = (out / f"{PROGRAM}.text").read_bytes()
    if decode(packed) != text.ljust(128 * PAGES, b"\0"):
        raise ValueError("candidate pages differ from assembled code")
    with TemporaryDirectory() as tmp:
        for name in SOURCES:
            shutil.copyfile(ROOT / "firmware" / name, Path(tmp) / name)
        subprocess.run(["llvm-mc", "-triple=sparc", "-filetype=obj", f"{PROGRAM}.s", "-o", "image.o"],
                       cwd=tmp, check=True)
        subprocess.run(["llvm-objcopy", "-O", "binary", "-j", ".text", "image.o", "image.text"],
                       cwd=tmp, check=True)
        if (Path(tmp) / "image.text").read_bytes() != text:
            raise ValueError("isolated reader build differs")
    # Require the window-zero entry, live baseline and report path, without any probe tables.
    symbols = {}
    listing = subprocess.check_output(["llvm-nm", "-a", out / f"{PROGRAM}.o"], text=True)
    for line in listing.splitlines():
        fields = line.split()
        if len(fields) == 3:
            symbols[fields[2]] = int(fields[0], 16)
    required = dict(BASELINE_SCANS=BASELINE, SECOND_BASELINE=1, LIFT_SIGNATURE=SIGNATURE - 0x47534C35,
                    CONFIRMED_RETRY=1, COMBINED=1, SEPARATE_BEZEL=1, IRQ=1)
    forbidden = {"FIXED_INPUT", "SECONDARY_TIMING", "RETRY_TRACE", "COMBINED_REPLAY", "OMIT_RELEASE_IRQ"}
    if (any(symbols.get(k) != v for k, v in required.items()) or forbidden.intersection(symbols)
            or not text.startswith(bytes.fromhex("01000000 01000000 01000000 85480000 8428a01f 8188a000 "
                                                 "01000000 033fc0c0 c0206004"))):
        raise ValueError("unexpected reader candidate configuration")
    if hashlib.sha256(packed).hexdigest() != PACKED_SHA256:
        raise ValueError("reader candidate differs from Experiment 181")
    return symbols


def build(out):
    packed = images.assemble(out, PROGRAM)
    symbols = verify(out, packed)
    (out / f"{PROGRAM}.bin").write_bytes(packed)
    print(f"{PROGRAM}  {PAGES} pages  {len(packed)} bytes  B0 {SIGNATURE:08x}  "
          f"{BASELINE} calibration scans  SHA-256 {PACKED_SHA256}")
    return packed, symbols


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "candidate")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    build(args.out)
