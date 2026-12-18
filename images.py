"""Assemble the SPARC probes and isolate the A4 scan program locally."""

import hashlib
from pathlib import Path
import struct
import subprocess
import sys

TABLE_SHA = "076ac8cb283d055660f79f7ea0e10a33533563065d6866c095ad3e74537f3051"


def pages(image):
    # Only the known A4/A4 Lite V1.1.7 register table may enter the RAM build.
    start = struct.pack("<III", 0xf0, 2, 0)
    offset = image.find(start)
    while offset >= 0:
        table = image[offset:offset + 4587 * 8]
        if hashlib.sha256(table).hexdigest() == TABLE_SHA:
            return b"".join(struct.pack("<B32I", *row[1::2])
                            for row in struct.iter_unpack("<66I", table))
        offset = image.find(start, offset + 1)
    raise ValueError("no verified A4 V1.1.7 digitizer table")


def assemble(out, name):
    obj = out / f"{name}.o"
    binary = out / f"{name}.text"
    src = Path(__file__).with_name("firmware") / f"{name}.s"
    subprocess.run(["llvm-mc", "-triple=sparc", "-filetype=obj", src, "-o", obj], check=True)
    subprocess.run(["llvm-objcopy", "-O", "binary", "-j", ".text", obj, binary], check=True)
    code = binary.read_bytes()
    if not 0 < len(code) <= 256 or len(code) % 4:
        raise ValueError("code must contain whole words in pages 0 and 1")
    # SPARC executes big-endian words. The I2C port transfers each word low byte first.
    return b"".join(struct.pack("<B32I", i // 128, *struct.unpack(">32I", code[i:i+128].ljust(128, b"\0")))
                    for i in range(0, len(code), 128))


def build(out, image):
    programs = {"counter": assemble(out, "counter")}
    for name, data in programs.items():
        (out / f"{name}.bin").write_bytes(data)
    if image:
        programs["monitor"] = assemble(out, "monitor")
        programs["scan"] = pages(image.read_bytes())
    with (out / "images.h").open("w") as f:
        print(f"#define HAVE_SCAN {int(bool(image))}", file=f)
        for name, data in programs.items():
            print(f"static const unsigned char {name}[] = {{", file=f)
            for pos in range(0, len(data), 16):
                print(",".join(map(str, data[pos:pos + 16])) + ",", file=f)
            print("};", file=f)


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else None)
