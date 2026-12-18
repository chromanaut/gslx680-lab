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


def live_pages(scan, probe, *, first):
    """Extra pages for a live run, applied before the first start with the core halted."""
    if len(probe) != 129 or probe[0] != 0 or probe[-4:] != bytes(4):
        raise ValueError("the live probe must leave room for its byte count")
    numbers = scan[::129]
    if not scan or len(scan) % 129 or max(numbers) != 154 or numbers.count(30) != 1:
        raise ValueError("unexpected OEM memory layout")
    offset = 129 * numbers.index(30)
    table = bytearray(scan[offset:offset + 129])
    # The first byte selects page 30. Its first word is a marker, followed by
    # 24 function addresses. Leave their order and the zero terminator intact.
    calls = list(struct.unpack_from("<27I", table, 5))
    if not all(calls[:24]) or calls[22:] != [0x4a4c, 0x4bcc, 0, 0, 0]:
        raise ValueError("unexpected end of the OEM frame dispatch table")
    calls.insert(0 if first else 24, 0x4d80)
    # Balance the added address in the unused word after the new terminator.
    # The OEM self-check still runs over its original address ranges.
    struct.pack_into("<26Ii", table, 5, *calls[:26], -0x4d80)
    return bytes(table) + bytes([155]) + probe[1:]


def build(out, image):
    programs = {name: assemble(out, name) for name in ("counter", "setup")}
    for name, data in programs.items():
        (out / f"{name}.bin").write_bytes(data)
    if image:
        programs["monitor"] = assemble(out, "monitor")
        programs["scan"] = pages(image.read_bytes())
        probe = assemble(out, "live")
        programs["live_first"] = live_pages(programs["scan"], probe, first=True)
        programs["live_last"] = live_pages(programs["scan"], probe, first=False)
        programs["settings"] = live_pages(programs["scan"], assemble(out, "registers"), first=True)
        programs["restart_probe"] = assemble(out, "restart")
    with (out / "images.h").open("w") as f:
        print(f"#define HAVE_SCAN {int(bool(image))}", file=f)
        for name, data in programs.items():
            print(f"static const unsigned char {name}[] = {{", file=f)
            for pos in range(0, len(data), 16):
                print(",".join(map(str, data[pos:pos + 16])) + ",", file=f)
            print("};", file=f)


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else None)
