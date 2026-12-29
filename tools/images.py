"""Assemble the SPARC probes and isolate the A4 scan program locally."""

import hashlib
from pathlib import Path
import struct
import subprocess
import sys

from lab.paths import ROOT

INDEPENDENT_PAGES = {
    "boundary": 22, "boundary8": 22, "boundary_pair": 22, "boundary_second": 22,
    "combined": 22, "combined8": 22, "combined_second": 22, "combined_replay": 22, "combined_missing": 22,
    "distant": 24, "distant_replay": 24, "single_replay": 24, "rise": 28, "rise_replay": 28,
    "secondary": 30, "secondary_replay": 31, "secondary_live": 31, "margin": 32, "margin_replay": 32, "margin_live": 32,
    "snapshot_probe": 34, "snapshot_replay": 35, "snapshot_support": 35,
    "approach_wait": 37, "confirmed_retry": 37, "retry_replay": 38, "retry_live": 38,
    "single_clear": 43, "single_clear_missing": 43,
    "budget": 29, "live_peaks": 11, "rollover": 1, "dual": 12, "dual_replay": 12, "ids": 4, "multi": 6,
    "independent_idle": 3, "independent_basic": 3, "independent_mask": 3, "independent": 3,
    "independent_touch": 3, "independent_coordinates": 8,
    "irq_periodic": 8, "irq_touch": 8, "irq_missing": 8, "drift": 10, "bezel": 11, "bezel8": 11,
    "recovery": 11, "recovery6": 11, "recovery_join": 12, "recovery5": 12, "bezel5": 12,
    **{f"boot{n}": 8 for n in (4, 8, 16, 32)},
    **{f"independent_seq{n}": 4 for n in (0, 7, 14, 15, 16)},
}

# The bridge indexes the packed probes by tag, in alphabetical order.
LINE_READS = dict(zip("abcdefghij", range(0x4fc, 0x524, 4), strict=True))
PERIOD_READS = dict(zip("klmnopqrstuvwxyz", range(0, 0x1000, 0x100), strict=True))
SWEEP_READS = LINE_READS | PERIOD_READS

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


def assemble(out, name, *, read_address=None):
    obj = out / f"{name}.o"
    binary = out / f"{name}.text"
    source = name if read_address is None else "counter_read"
    src = ROOT / "firmware" / f"{source}.s"
    flags = [] if read_address is None else [f"--defsym=READ_ADDRESS={read_address}"]
    subprocess.run(["llvm-mc", "-triple=sparc", "-filetype=obj", *flags, "-I", src.parent, src, "-o", obj],
                   check=True)
    subprocess.run(["llvm-objcopy", "-O", "binary", "-j", ".text", obj, binary], check=True)
    code = binary.read_bytes()
    limit = 128 * INDEPENDENT_PAGES.get(name, 2)
    if not 0 < len(code) <= limit or len(code) % 4:
        raise ValueError("code must contain whole words within the probe page limit")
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


def startup_pages(scan, probe, *, entry=0x4d80):
    """Redirect the last two writes in the verified V1.1.7 startup routine."""
    if len(probe) != 258 or probe[::129] != bytes([0, 1]) or probe[-4:] != bytes(4):
        raise ValueError("expected two startup probe pages with a final byte count")
    site = 0x1bcc
    page, offset = divmod(site, 128)
    numbers = scan[::129]
    if len(scan) % 129 or numbers.count(page) != 1 or max(numbers) != 154:
        raise ValueError("unexpected startup memory layout")
    start = numbers.index(page) * 129
    patch = bytearray(scan[start:start + 129])
    # ba,a annuls its delay slot. Use that skipped word to preserve the OEM sum.
    # The probe performs both stores and returns in the original register window.
    a, b = struct.unpack_from("<II", patch, offset + 1)
    if entry not in (0x4d80, 0x4d88):
        raise ValueError("unexpected startup entry point")
    branch = 0x30800000 | ((entry - site) // 4)
    struct.pack_into("<II", patch, offset + 1, branch, (a + b - branch) & 0xffffffff)
    code = bytearray(probe)
    code[0], code[129] = 155, 156
    return bytes(patch + code)


def fixed_blocks(*tables):
    """Share identical I2C payloads across fixed-grid banks in the RAM bridge."""
    from lab import confirmed_retry, distant_probe, margin_probe, rise_probe, secondary_probe, snapshot_probe

    blocks = {}
    chunks = {}
    indexes = bytearray()
    for cases in (distant_probe.cases, rise_probe.cases, secondary_probe.timing_cases,
                  margin_probe.timing_cases, snapshot_probe.distinct_bank, confirmed_retry.timing_banks):
        for i, (page, low, high) in enumerate(struct.iter_unpack("<B64s64s", distant_probe.input_pages(cases))):
            if page != 32 + i % 32:
                raise ValueError("unexpected fixed grid page order")
            for data in (low, high):
                indexes.extend(struct.pack("<H", blocks.setdefault(data, len(blocks))))
    for table in tables:
        if len(table) != 40 * 129 or table[::129] != bytes(range(24, 64)):
            raise ValueError("unexpected delivery grid page order")
        for _, low, high in struct.iter_unpack("<B64s64s", table):
            for data in (low, high):
                indexes.extend(struct.pack("<H", blocks.setdefault(data, len(blocks))))
    # Many distinct writes differ only in one corner of a sparse grid.
    # Share 16-byte pieces too, leaving room for ESP-IDF and USB at startup.
    pieces = bytearray()
    for block in blocks:
        for offset in range(0, 64, 16):
            chunk = block[offset:offset + 16]
            pieces.extend(struct.pack("<H", chunks.setdefault(chunk, len(chunks))))
    return b"".join(chunks), bytes(pieces), bytes(indexes)


def build(out, image):
    from lab import combined, delivery, dual, ids, multi

    programs = {name: assemble(out, name) for name in ("counter", "setup", *INDEPENDENT_PAGES)}
    for name, data in programs.items():
        (out / f"{name}.bin").write_bytes(data)
    # Share the delivery tables with the existing grid dictionary too.
    tables = {"combined_inputs": combined.input_pages(),
              "delivery_inputs": combined.input_pages(delivery.grids()),
              "tap_inputs": combined.input_pages(delivery.tap_grids())}
    programs["fixed_data"], programs["fixed_pieces"], index = fixed_blocks(*tables.values())
    stride = 40 * 4  # Two 16-bit indexes per page
    offset = len(index) - len(tables) * stride
    programs["fixed_index"] = index[:offset]
    for name in tables:
        programs[name] = index[offset:offset + stride]
        offset += stride
    programs["dual_inputs"] = dual.fixture_pages()
    programs["ids_inputs"] = ids.input_pages()
    programs["multi_inputs"] = multi.input_pages()
    if image:
        programs["monitor"] = assemble(out, "monitor")
        programs["scan"] = pages(image.read_bytes())
        probe = assemble(out, "live")
        programs["live_first"] = live_pages(programs["scan"], probe, first=True)
        programs["live_last"] = live_pages(programs["scan"], probe, first=False)
        programs["settings"] = live_pages(programs["scan"], assemble(out, "registers"), first=True)
        programs["restart_probe"] = assemble(out, "restart")
        startup = assemble(out, "startup")
        programs["mask_first"] = startup_pages(programs["scan"], startup)
        programs["control_first"] = startup_pages(programs["scan"], startup, entry=0x4d88)
        for name in ("visibility", "visibility_nop", "freshness", "freshness_once",
                     "word_map", "word_map_once", "counter_read", "counter_skip", "counter_shift",
                     "eviction", "eviction_control", "eviction_each",
                     "eviction_fixed_only", "eviction_lines_only"):
            programs[name] = startup_pages(programs["scan"], assemble(out, name))
        programs["sweep_reads"] = b"".join(
            startup_pages(programs["scan"], assemble(out, f"line_{tag}", read_address=addr))
            for tag, addr in SWEEP_READS.items()
        )
    # Keep the two complete images for simulation. Only store changed
    # pages for the silent variant in the ESP32's limited bridge RAM.
    normal = programs["single_clear"]
    silent = programs.pop("single_clear_missing")
    if len(normal) != len(silent):
        raise ValueError("single-clear program size mismatch")
    programs["silent_pages"] = b"".join(silent[i:i+129] for i in range(0, len(normal), 129)
                                        if normal[i:i+129] != silent[i:i+129])
    with (out / "images.h").open("w") as f:
        print(f"#define HAVE_SCAN {int(bool(image))}", file=f)
        for name, data in programs.items():
            print(f"static const unsigned char {name}[] = {{", file=f)
            for pos in range(0, len(data), 16):
                print(",".join(map(str, data[pos:pos + 16])) + ",", file=f)
            print("};", file=f)
    return programs


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else None)
