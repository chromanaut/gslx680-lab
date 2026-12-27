"""Experiment 181. Check the reader inputs without requiring LLVM, QEMU or a reader."""

from pathlib import Path
import re
import struct
import unittest

from lab.confirmed_retry import predictions
from tools import images, reader_candidate as candidate, reader_sim, release


class ReaderCandidateTests(unittest.TestCase):
    def test_isolated_reader_sources_and_separate_release(self):
        pending = [candidate.PROGRAM + ".s"]
        sources = set()
        while pending:
            source = pending.pop()
            if source not in sources:
                sources.add(source)
                text = (Path("firmware") / source).read_text()
                pending.extend(re.findall(r'^\s*\.include "([^"]+)"', text, re.MULTILINE))
        self.assertCountEqual(candidate.SOURCES, sources)
        self.assertTrue(sources.isdisjoint({"retry_live.s", "retry_replay.s", "fixed_input.inc"}))
        self.assertEqual(images.INDEPENDENT_PAGES[candidate.PROGRAM], candidate.PAGES)
        self.assertEqual((release.PROGRAM, release.PAGES), ("combined", 22))

    def test_page_order_and_word_endianness(self):
        pages = [struct.pack("<B32I", i, *range(32 * i, 32 * i + 32)) for i in range(candidate.PAGES)]
        packed = b"".join(pages)
        self.assertEqual(candidate.decode(packed), b"".join(
            struct.pack(">I", word) for word in range(32 * candidate.PAGES)))
        for data in (packed[:-1], packed + pages[0], b"".join(pages[::-1])):
            with self.assertRaises(ValueError):
                candidate.decode(data)

    def test_second_lowest_in_each_bank(self):
        for bank in (1, 2):
            rows = [reader_sim.calibration(scan) for scan in range(bank, candidate.BASELINE + 1, 2)]
            self.assertEqual(len(rows), 8)
            for values, expected in zip(zip(*rows, strict=True), reader_sim.baseline(bank), strict=True):
                self.assertLess(min(values), expected)
                self.assertEqual(sorted(values)[1], expected)
                self.assertNotEqual(sum(values) // 8, expected)

    def test_reader_protocol(self):
        frames = list(predictions(reader_sim.protocol()))
        self.assertEqual([i for i, f in enumerate(frames) if f.report[1]], [1, 11, 12, 13])
        self.assertEqual([i for i, f in enumerate(frames) if f.report[2]], [8, 12])
        self.assertEqual([k for k, _ in frames[4].report[0]], [1, 2])
        self.assertEqual(frames[5].report[0], frames[4].report[0][1:])
        self.assertEqual([i for i, f in enumerate(frames) if not f.pulse], [0, 3, 10, 15])
