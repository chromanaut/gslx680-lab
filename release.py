"""Build the A4 source release from HEAD and check the program rebuilt from it."""

import argparse
import gzip
import hashlib
from pathlib import Path
import re
import struct
import subprocess
import tempfile

import images


# Only the tested entry point, its includes and the license may ship.
PROGRAM = "recovery5"
SOURCES = (
    "recovery5.s", "irq_touch.s", "independent_coordinates.s", "independent_touch.s",
    "independent.s", "coordinates.inc", "sequence.inc", "recovery.inc", "drift.inc",
)


def version(text):
    if not re.fullmatch(r"v(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", text):
        raise ValueError("expected a release version like v0.1.1")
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
        if len(packed) != 12 * 129 or packed[::129] != bytes(range(12)):
            raise ValueError("unexpected A4 program pages")
        decoded = b"".join(struct.pack(">32I", *page[1:]) for page in struct.iter_unpack("<B32I", packed))
        if code != (out / f"{PROGRAM}.text").read_bytes() or decoded != code.ljust(1536, b"\0"):
            raise ValueError("release sources and tested program differ")
        return hashlib.sha256(packed).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", type=version)
    parser.add_argument("--out", type=Path, default=Path("build/release"))
    parser.add_argument("--outputs", type=Path, help="GitHub Actions output file")
    args = parser.parse_args()
    tag = args.version
    source = archive(tag)
    program_hash = verify(source, tag)
    source_hash = hashlib.sha256(source).hexdigest()
    name = f"gslx680-a4-{tag}.tar.gz"
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / name).write_bytes(source)
    notes = f"""Independent single-finger touch firmware for the Eegoread A4 and A4 Lite.

Download `{name}` for the assembly sources and MIT license.
Assemble `firmware/{PROGRAM}.s` with LLVM's SPARC target.
The reader loads twelve numbered pages into controller RAM at startup.
No manufacturer firmware image is needed.

| SHA-256 | Digest |
| --- | --- |
| Source asset | `{source_hash}` |
| Packed program (1,548 bytes) | `{program_hash}` |

See [hardware results](https://github.com/chromanaut/gslx680-lab/blob/{tag}/FINDINGS.md) for the scope of the device tests.
"""
    (args.out / "notes.md").write_text(notes)
    if args.outputs:
        with args.outputs.open("a") as stream:
            print(f"source={source_hash}", file=stream)
            print(f"program={program_hash}", file=stream)
    print(notes)


if __name__ == "__main__":
    main()
