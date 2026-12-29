"""Check the public checkout without a reader, ESP-IDF or an OEM image."""

import json
import os
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

from lab import budget, combined, delivery, view
from lab.coordinates import GRID
from lab.paths import EXAMPLES, TEMPLATES
from tools import images, reader_candidate


def check_files():
    # Include force-added files that would normally be ignored. Never print file contents.
    entries = subprocess.check_output(["git", "ls-files", "--stage", "-z"])
    for entry in entries.rstrip(b"\0").split(b"\0"):
        info, name = entry.split(b"\t", 1)
        mode, oid, _ = info.split()
        path = Path(os.fsdecode(name))
        if path.suffix.lower() in {".bin", ".elf", ".o"} or path.name == "images.h":
            raise SystemExit(f"Tracked firmware or build output: {path}")
        if not mode.startswith(b"100"):
            continue
        # Read exactly the indexed blob even when a later edit changed the local file.
        blob = subprocess.check_output(["git", "cat-file", "blob", oid.decode("ascii")])
        try:
            images.pages(blob)
        except ValueError:
            continue
        raise SystemExit(f"Found the A4 V1.1.7 OEM table in {path}")


def check_replays(out):
    before, after = (TEMPLATES / "view.html").read_text().split("/*data*/")
    for name in ("sweeps", "bezel", "independent-touch", "paired", "controller",
                 "common-idle", "common-touch", "two-finger-touch", "local-idle", "local-touch",
                 "peaks-idle", "peaks-touch"):
        html = out / f"{name}.html"
        view.render(EXAMPLES / f"{name}.log.gz", html)
        payload = html.read_text().removeprefix(before).removesuffix(after)
        replay = json.loads(payload)
        if not replay["data"] or len(replay["points"]) != len(replay["data"]):
            raise SystemExit(f"Missing sensor data in {html.name}")
        expect_peaks = not name.endswith("-idle")
        if bool(replay["peaks"]) != expect_peaks:
            raise SystemExit(f"Unexpected signal activity in {html.name}")
        if replay["data"][0][6] == "C":
            if len(replay["offsets"]) != len(replay["data"]):
                raise SystemExit(f"Missing screen offsets in {html.name}")
            groups = replay["localOffsets"]
            if len(groups) != len(replay["data"]) or any(len(g) != 28 for g in groups):
                raise SystemExit(f"Missing local offsets in {html.name}")
        if name == "two-finger-touch":
            if len(replay["estimates"]) != len(replay["data"]) or len(replay["pairs"]) != 4:
                raise SystemExit("Missing two-finger comparison data")


def check_program(out, name, packed, pages):
    code = (out / f"{name}.text").read_bytes()
    if len(packed) != 129 * pages or packed[::129] != bytes(range(pages)):
        raise SystemExit(f"Unexpected {name} page count or order")
    if name.startswith(("line_", "eviction")) or name in (
            "live", "registers", "startup", "visibility", "visibility_nop", "freshness", "freshness_once",
            "word_map", "word_map_once", "counter_read", "counter_skip", "counter_shift"):
        if len(code) > 128 * pages - 4:
            raise SystemExit("A live routine must reserve its last word for the byte count")
    elif not code.startswith(bytes.fromhex("01000000")):
        raise SystemExit(f"Expected {name} to start with a SPARC nop")
    # Reverse each wire word and compare the complete image, including page padding.
    decoded = bytearray()
    for start in range(0, len(packed), 129):
        for i in range(start + 1, start + 129, 4):
            decoded.extend(packed[i:i+4][::-1])
    if decoded != code.ljust(128 * pages, b"\0"):
        raise SystemExit(f"Packed {name} differs from the assembled SPARC instructions")
    print(f"Verified {len(code)} bytes of SPARC code in {name}")


def check_store_pair(out, name, control, stores):
    """The control replaces only the last sta %l7, [%g0] 2 instruction with a nop."""
    for program in (name, control):
        check_program(out, program, images.assemble(out, program), 2)
    store = bytes.fromhex("eea00040")
    code = (out / f"{name}.text").read_bytes()
    offsets = [i for i in range(0, len(code), 4) if code[i:i+4] == store]
    if len(offsets) != stores:
        raise SystemExit(f"Unexpected ASI 2 store count in {name}")
    i = offsets[-1]
    if code[:i] + bytes.fromhex("01000000") + code[i+4:] != (out / f"{control}.text").read_bytes():
        raise SystemExit(f"{name} and {control} must differ only at the last ASI 2 store")


def check_counter_reads(out):
    """Change only the load immediately before the buffer walk."""
    def instructions(name, address=None):
        packed = images.assemble(out, name, read_address=address)
        check_program(out, name, packed, 2)
        code = (out / f"{name}.text").read_bytes()
        return [code[i:i+4].hex() for i in range(0, len(code), 4)]

    reference = instructions("counter_read")
    # One ASI 2 store, a pre-scan load into %o7 and two loads into %o4 (loop and end).
    if reference.count("eea00040") != 1 or reference.count("de002500") != 1 or reference.count("d8002500") != 2:
        raise SystemExit("Unexpected ASI 2 store or counter reads")
    i = reference.index("d8002500")

    def compare(name, instruction, address=None):
        if instructions(name, address) != reference[:i] + [instruction] + reference[i+1:]:
            raise SystemExit(f"{name} must change only the in-loop counter read")

    compare("counter_skip", "01000000")
    compare("counter_shift", "d8002520")
    if "".join(images.SWEEP_READS) != "abcdefghijklmnopqrstuvwxyz":
        raise SystemExit("Sweep programs must be packed in bridge command order")
    for tag, addr in images.SWEEP_READS.items():
        compare(f"line_{tag}", f"{0xd8002000 | addr:08x}", addr)  # ld [addr], %o4


def check_eviction(out):
    """Match both controls and verify the 640-byte walk in 32-byte steps."""
    check_store_pair(out, "eviction_each", "eviction_control", 2)
    check_store_pair(out, "eviction_control", "eviction_fixed_only", 1)
    check_store_pair(out, "eviction", "eviction_lines_only", 1)
    control = (out / "eviction_control.text").read_bytes()
    # mov 640, %o2 / subcc %o2, 32, %o2 / bne back to subcc / ld in the delay slot
    loop = bytes.fromhex("94102280 94a2a020 12bfffff")
    fixed = loop + bytes.fromhex("da002600")  # ld [0x600], %o5
    walk = loop + bytes.fromhex("da02a780")   # ld [%o2 + 0x780], %o5
    if control.count(fixed) != 1 or control.replace(fixed, walk) != (out / "eviction.text").read_bytes():
        raise SystemExit("Eviction probes must differ only in the load inside the 20-line loop")


def check_independent(out):
    for name, pages in images.INDEPENDENT_PAGES.items():
        check_program(out, name, (out / f"{name}.bin").read_bytes(), pages)
    # The timed assembly reads an upright grid at a fixed address.
    fixture = budget.fixture()
    if (out / "budget.text").read_bytes()[0xc00:] != struct.pack(">140i", *(fixture[i] for i in GRID)):
        raise SystemExit("Scan budget input differs from the reference grid")
    # Only the two scan limits, rounding constant and mean shift may change.
    reference = (out / "boot32.text").read_bytes()
    for shift in (2, 3, 4):
        n = 1 << shift
        expected = reference
        for word, value, count in (("80a46040", 2 * n, 2), ("9a036010", n // 2, 1), ("9b336005", shift, 1)):
            before = bytes.fromhex(word)
            if reference.count(before) != count:
                raise SystemExit(f"Unexpected boot32 instruction count for {word}")
            expected = expected.replace(before, before[:3] + bytes([value]))
        if (out / f"boot{n}.text").read_bytes() != expected:
            raise SystemExit(f"Unexpected startup changes in boot{n}")
    # Five versus six samples changes the first eligible scan, loop count and B0 signature.
    six = (out / "recovery_join.text").read_bytes()
    five = (out / "recovery5.text").read_bytes()
    changes = [(six[i:i+4].hex(), five[i:i+4].hex()) for i in range(0, len(six), 4)
               if six[i:i+4] != five[i:i+4]]
    if len(six) != len(five) or changes != [
        ("80a46046", "80a46045"), ("96102006", "96102005"), ("9001e007", "9001e008")
    ]:
        raise SystemExit("Unexpected changes in five-scan recovery")
    # The independent recorder changes both scan limits, rounding, shift,
    # first logged scan and B0 signature. Keep its 64-scan block format.
    bezel = (out / "bezel.text").read_bytes()
    short = (out / "bezel8.text").read_bytes()
    changes = [(bezel[i:i+4].hex(), short[i:i+4].hex()) for i in range(0, len(bezel), 4)
               if bezel[i:i+4] != short[i:i+4]]
    if len(bezel) != len(short) or changes != [
        ("80a46040", "80a46010"), ("9a036010", "9a036004"), ("9b336005", "9b336003"),
        ("80a46040", "80a46010"), ("bc246041", "bc246011"), ("9001e009", "9001e016"),
    ]:
        raise SystemExit("Unexpected changes in eight-sample bezel recorder")
    # The shorter live baseline retains the complete v0.2.0 report path.
    # Check the wait slot, both scan limits, rounded mean, recovery deadlines,
    # earliest lift and experimental signature, in instruction order.
    live = (out / "combined.text").read_bytes()
    # Check the release entry before the first windowed operand (%l7).
    # Preserve the reset nops, clear just PSR.CWP, then allow three
    # instructions for the write to take effect (nop, sethi, st).
    if not live.startswith(bytes.fromhex(
            "01000000 01000000 01000000 85480000 8428a01f 8188a000 01000000 033fc0c0 c0206004")):
        raise SystemExit("Expected combined to select SPARC window zero at startup")
    short = (out / "combined8.text").read_bytes()
    changes = [(live[i:i+4].hex(), short[i:i+4].hex()) for i in range(0, len(live), 4)
               if live[i:i+4] != short[i:i+4]]
    if len(live) != len(short) or changes != [
        ("80a46040", "80a46010"), ("80a46040", "80a46010"),
        ("9a036010", "9a036004"), ("9b336005", "9b336003"),
        ("80a46040", "80a46010"), ("80a46440", "80a46410"),
        ("80a46440", "80a46410"), ("80a46045", "80a46015"),
        ("9001e012", "9001e015"),
    ]:
        raise SystemExit("Unexpected changes in eight-sample combined program")
    # The live second-lowest program uses the exact estimator from the
    # overlap probe, but reads the electrode directly without the injector.
    second = (out / "combined_second.text").read_bytes()
    injected = (out / "boundary_second.text").read_bytes()
    load = bytes.fromhex("d812000b")  # lduh raw channel
    start = bytes.fromhex("80a46002 04800006")  # first visit to either bank
    finish = bytes.fromhex("9a036004 9b336003")  # rounded division by eight
    if injected.count(start) != 1 or injected.count(finish) != 1:
        raise SystemExit("Unexpected second-lowest probe layout")
    estimate = injected[injected.index(start):injected.index(finish)]
    if (len(second) != len(injected) - 40 or len(second) != len(short) + 56
            or second.count(load + estimate + finish) != 1
            or second.count(bytes.fromhex("9001e01b")) != 1):
        raise SystemExit("Live second-lowest estimator or signature differs from the probe design")
    # Both input probes must shift the pulse schedule with the baseline.
    # Keep the same live-program changes, plus the onset and distinct markers.
    probe = (out / "boundary.text").read_bytes()
    probe8 = (out / "boundary8.text").read_bytes()
    expected = changes[:1] + [("9a246031", "9a246001")] + changes[1:-1] + [("9001e017", "9001e018")]
    if len(probe) != len(probe8) or len(probe) != len(live) + 40 or [
        (probe[i:i+4].hex(), probe8[i:i+4].hex()) for i in range(0, len(probe), 4)
        if probe[i:i+4] != probe8[i:i+4]
    ] != expected:
        raise SystemExit("Unexpected changes between boundary probes")
    # Only the B0 signature and release IRQ decision may change.
    for program, silent, signature in (
        ("combined_replay", "combined_missing", ("9001e013", "9001e014")),
        ("single_clear", "single_clear_missing", ("9001e02e", "9001e02f")),
    ):
        normal = (out / f"{program}.text").read_bytes()
        missing = (out / f"{silent}.text").read_bytes()
        changes = [(normal[i:i+4].hex(), missing[i:i+4].hex()) for i in range(0, len(normal), 4)
                   if normal[i:i+4] != missing[i:i+4]]
        if len(normal) != len(missing) or changes != [signature, ("8094000f", "80940000")]:
            raise SystemExit(f"Unexpected changes in {silent}")
    # Match the two pulse programs outside the three-instruction signaling decision.
    periodic = (out / "irq_periodic.text").read_bytes()
    touch = (out / "irq_touch.text").read_bytes()
    changed = [i for i in range(0, len(touch), 4) if periodic[i:i+4] != touch[i:i+4]]
    if len(periodic) != len(touch) or len(changed) != 3 or changed[-1] - changed[0] != 8:
        raise SystemExit("Expected only the three IRQ decision instructions to differ")
    # Each control replaces just the listed stores with nops, preserving both loops.
    for active, control, stores in (
        ("independent", "independent_idle", ["cc210000"]),        # FF080000
        ("independent", "independent_mask", ["e021204c"]),        # FF08004C
        ("independent_mask", "independent_basic", ["ee20e058"]),  # FF050058
        ("independent_seq7", "independent_seq0", ["e02120a0", "e0248000"]),
        ("independent_seq14", "independent_seq7", ["e0248000"]),
        ("independent_seq15", "independent_seq14", ["e02120d8"]),
        ("independent_seq16", "independent_seq15", ["e02120dc"]),
    ):
        code = (out / f"{active}.text").read_bytes()
        expected = (out / f"{control}.text").read_bytes()
        differences = [(code[i:i+4].hex(), expected[i:i+4].hex()) for i in range(0, len(code), 4)
                       if code[i:i+4] != expected[i:i+4]]
        # Both loops store via %l2. All other store instructions should be unique.
        for store in stores:
            count = 2 if active == "independent_seq14" and store == "e0248000" else 1
            if code.count(bytes.fromhex(store)) != count:
                raise SystemExit(f"Unexpected store count in {active}")
        if len(code) != len(expected) or differences != [(store, "01000000") for store in stores]:
            raise SystemExit(f"Unexpected register write difference between {active} and {control}")


def check_delivery(out, programs):
    # Reconstruct exactly what the RAM bridge uploads, including zero pages.
    chunks = programs["fixed_data"]
    blocks = b"".join(chunks[16*i:16*i+16] for i, in struct.iter_unpack("<H", programs["fixed_pieces"]))
    for name, rows in (("combined_inputs", None), ("delivery_inputs", delivery.grids()),
                       ("tap_inputs", delivery.tap_grids())):
        data = b"".join(blocks[64*i:64*i+64] for i, in struct.iter_unpack("<H", programs[name]))
        expected = b"".join(page for _, page in struct.iter_unpack("<B128s", combined.input_pages(rows)))
        if data != expected:
            raise SystemExit(f"Bridge reconstruction differs for {name}")
    packed = bytearray(programs["single_clear"])
    for page, payload in struct.iter_unpack("<B128s", programs["silent_pages"]):
        packed[page*129+1:(page+1)*129] = payload
    if packed != (out / "single_clear_missing.bin").read_bytes():
        raise SystemExit("Bridge reconstruction differs for single_clear_missing")


def check_programs(out):
    check_delivery(out, images.build(out, None))
    check_program(out, "counter", (out / "counter.bin").read_bytes(), 1)
    check_program(out, "setup", (out / "setup.bin").read_bytes(), 2)
    check_independent(out)
    reader_candidate.verify(out, (out / f"{reader_candidate.PROGRAM}.bin").read_bytes())
    if "#define HAVE_SCAN 0" not in (out / "images.h").read_text().splitlines():
        raise SystemExit("The independent build must disable OEM acquisition")
    # Assemble the diagnostics separately so CI never needs an OEM program.
    check_program(out, "startup", images.assemble(out, "startup"), 2)
    check_store_pair(out, "visibility", "visibility_nop", 1)
    check_store_pair(out, "freshness", "freshness_once", 2)
    check_store_pair(out, "word_map", "word_map_once", 2)
    check_counter_reads(out)
    check_eviction(out)
    check_program(out, "monitor", images.assemble(out, "monitor"), 2)
    for name in ("live", "registers", "restart"):
        check_program(out, name, images.assemble(out, name), 1)


if __name__ == "__main__":
    check_files()
    with TemporaryDirectory() as tmp:
        check_replays(Path(tmp))
        check_programs(Path(tmp))
