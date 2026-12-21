"""Build the A4 source release from HEAD and check the program rebuilt from it."""

import argparse
import gzip
import hashlib
from pathlib import Path
import re
import struct
import subprocess
import tempfile

from tools import images


# Only the tested entry point, its includes and the license may ship.
PROGRAM = "combined"
PAGES = images.INDEPENDENT_PAGES[PROGRAM]
SOURCES = (
    "combined.s", "dual.s", "live_peaks.s", "independent_coordinates.s",
    "independent_touch.s", "independent.s", "sequence.inc", "coordinates.inc",
    "recovery.inc", "drift.inc", "tracking.inc", "multi.inc",
)


def version(text):
    if not re.fullmatch(r"v(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", text):
        raise ValueError("expected a release version like v0.2.0")
    return text


def archive(tag):
    tar = subprocess.check_output([
        "git", "archive", "--format=tar", f"--prefix=gslx680-a4-{version(tag)}/",
        "HEAD", "LICENSE", *(f"firmware/{name}" for name in SOURCES),
    ])
    return subprocess.check_output(["gzip", "-n", "-9"], input=tar)


def verify(source, tag):
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        subprocess.run(["tar", "-xf", "-", "-C", tmp], input=gzip.decompress(source), check=True)
        root = out / f"gslx680-a4-{tag}"
        # Assemble in isolation. Missing includes must not resolve from the checkout.
        subprocess.run(["llvm-mc", "-triple=sparc", "-filetype=obj", "-I", "firmware",
                        f"firmware/{PROGRAM}.s", "-o", "program.o"], cwd=root, check=True)
        subprocess.run(["llvm-objcopy", "-O", "binary", "-j", ".text", "program.o", "program.text"],
                       cwd=root, check=True)
        code = (root / "program.text").read_bytes()
        packed = images.assemble(out, PROGRAM)
        if len(packed) != PAGES * 129 or packed[::129] != bytes(range(PAGES)):
            raise ValueError("unexpected A4 program pages")
        decoded = b"".join(struct.pack(">32I", *page[1:]) for page in struct.iter_unpack("<B32I", packed))
        if code != (out / f"{PROGRAM}.text").read_bytes() or decoded != code.ljust(PAGES * 128, b"\0"):
            raise ValueError("release sources and tested program differ")
        return hashlib.sha256(packed).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", type=version)
    parser.add_argument("--out", type=Path, default=Path("build/release"))
    args = parser.parse_args()
    tag = args.version
    source = archive(tag)
    program_hash = verify(source, tag)
    source_hash = hashlib.sha256(source).hexdigest()
    name = f"gslx680-a4-{tag}.tar.gz"
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / name).write_bytes(source)
    root = f"https://github.com/chromanaut/gslx680-lab/blob/{tag}"
    notes = f"""Independent touch firmware for the Eegoread A4 and A4 Lite.
It tracks up to two screen fingers and reports the bottom-center Home sensor independently.

**Startup fix for v0.2.0 readers.** The program selects SPARC register
window zero before using the scan pointers. This fixes a startup failure
observed on the marked A4. The loader and report format are unchanged.

**Breaking change for v0.1.0 readers.** Keep the old release pinned until
the loader and report decoder are updated together.

- Assemble `firmware/{PROGRAM}.s` from `{name}` with LLVM's SPARC target.
  The archive includes the MIT license and needs no manufacturer firmware.
- Load {PAGES} numbered pages and check for signature `0x47534C47` at `0xB0`
  and an advancing scan counter at `0xB4`.
- Read [24 bytes from `0x80`]({root}/REVERSE_ENGINEERING.md#multi-touch-report)
  per report. Validate both headers and the scan number before acting.
  A cancellation must never complete a tap. Home can remain active independently.

| SHA-256 | Digest |
| --- | --- |
| Source asset | `{source_hash}` |
| Packed program ({PAGES * 129:,} bytes) | `{program_hash}` |

See [gesture tests]({root}/FINDINGS.md#51-do-finger-ids-survive-live-gestures),
[interrupt delivery]({root}/FINDINGS.md#52-can-interrupts-deliver-multi-touch-reports)
and [register window tests]({root}/REVERSE_ENGINEERING.md#startup-register-window).
The patched program passed six USB-powered starts on the marked A4.
Battery cold starts and A4 Lite validation remain open for this patch.
Finger identity can be ambiguous when peaks merge. Overnight stability remains unverified.
"""
    (args.out / "notes.md").write_text(notes)
    print(notes, end="")


if __name__ == "__main__":
    main()
