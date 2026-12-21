from dataclasses import replace
import gzip
from io import BytesIO
import struct
import unittest

import run
from lab import held
from lab.baseline import starts_from_log
from lab.centered_retaps import Sample, reference_values
from lab.coordinates import centroid
from lab.grid_recovery import analyze, center_contact, score, trials, verify
from lab.paths import EXAMPLES
from lab.peaks import local_peaks
from lab.recovery import CLOSED
from lab.second_contact import BOTTOM


IDLE = EXAMPLES / "grid-idle-a4lite.log.gz"
LIFTS = EXAMPLES / "grid-lifts-a4lite.log.gz"
DISTANT = EXAMPLES / "distant-lifts-a4lite.log.gz"


class GridRecorderTests(unittest.TestCase):
    def test_read_one_grid_at_a_time(self):
        with gzip.open(IDLE) as log:
            next(log)
            header, frame = next(log), next(log)
        error = b"ERROR stopped\n"
        port = BytesIO(header + frame + error)
        for line in header, frame, error:
            self.assertEqual(run.read_grid_reply(port), line)
        with self.assertRaisesRegex(RuntimeError, "incomplete"):
            run.read_grid_reply(BytesIO(frame[:-1]))

    def test_grid_validation(self):
        def start():
            return held.Start("g 0" + " 00001f40" * 282, tag="g")

        cells = [0] * 142
        cells[0] = 200
        data = struct.unpack("<71I", struct.pack("<142h", *cells))
        line = ") 17 17 00200360 ffff00c8" + "".join(f" {v:08x}" for v in data)
        self.assertEqual(start().frame(line).point, (32, 864))
        for old, new, reason in (("00200360", "00210360", "coordinates"),
                                 ("ffff00c8", "ffff00c9", "screen peak"),
                                 ("17 17", "17 24", "stale"),
                                 ("17 17", "18 18", "missed")):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                start().frame(line.replace(old, new))
        with self.assertRaisesRegex(ValueError, "padding"):
            start().frame(line[:-8] + "00010000")
        with self.assertRaisesRegex(ValueError, "scaled"):
            held.Start("g 0" + " 00001f40" * 281 + " 00001f41", tag="g")

    def test_idle_and_fresh_references(self):
        segments = list(starts_from_log(IDLE))
        self.assertEqual([len(fs) for _, fs in segments], [32, 1025] * 2)
        for start, frames in segments:
            current, candidate = verify(start, frames)
            self.assertEqual(current, candidate)
            self.assertFalse(any(current.screen) or any(current.home))
        for (clear, _), (trial, _) in zip(segments[::2], segments[1::2], strict=True):
            self.assertFalse(any(map(any, clear.offsets)))
            for bank in (0, 1):
                self.assertEqual(trial.offsets[bank], [a - b for a, b in zip(
                    trial.means[bank], clear.means[bank], strict=True)])

    def test_full_grid_gestures(self):
        rows = trials(LIFTS)
        self.assertEqual([r.bottom for r in rows], [5, 6, 4, 5, 5, 7])
        self.assertEqual([r.decision for r in rows], [CLOSED, 387, 395, 389, 386, 389])
        self.assertIn("misplaced", rows[0].issue)
        self.assertFalse(any(r.issue for r in rows[1:]))
        self.assertEqual([r.tap for r in rows], [0, 5, 5, 0, 0, 3])
        self.assertEqual([r.detected for r in rows], [(0, 0), (4, 5), (5, 5), (0, 0), (0, 0), (0, 3)])
        for row in rows:
            self.assertTrue(row.band_matches)
            self.assertEqual((row.outside, row.home, row.extra_reference), ((0, 0), (0, 0), 0))

    def test_distant_idle(self):
        path = EXAMPLES / "distant-lifts-idle-a4lite.log.gz"
        segments = list(starts_from_log(path, expected="distant-idle"))
        self.assertEqual([len(fs) for _, fs in segments], [32, 1025] * 2)
        for start, frames in segments:
            self.assertFalse(any(f.point or f.home for f in frames))
            self.assertFalse(any(start.rule.shift))

    def test_distant_gestures(self):
        rows = trials(DISTANT, distant=True)
        self.assertEqual([r.bottom for r in rows], [4, 6, 10, 4, 6, 11])
        self.assertEqual([r.other_hold_scans for r in rows], [310, 0, 0, 0, 0, 5])
        self.assertEqual([n for n, r in enumerate(rows, 1) if r.issue], [1, 6])
        self.assertEqual([r.decision for r in rows], [CLOSED, 383, 377, 386, 385, 384])
        self.assertEqual([r.tap for r in rows], [0, 5, 5, 0, 0, 12])
        self.assertEqual([r.detected for r in rows], [(0, 0), (5, 5), (0, 5), (0, 0), (0, 0), (10, 11)])
        for row in rows:
            self.assertTrue(row.band_matches)
            self.assertEqual((row.outside, row.home, row.extra_reference), ((0, 0), (0, 0), 0))

    def test_distant_bottom_taps_and_holds(self):
        starts = list(starts_from_log(DISTANT, expected="distant-lifts"))[1::2]
        for start, frames in starts:
            ordinary, distant = verify(start, frames)
            _, down = center_contact(start, frames)
            lift = down.index(False)
            self.assertEqual(ordinary.peaks[:lift], distant.peaks[:lift])
            # Check the bottom tap against the untouched reference even when
            # the held finger is stronger. No correction has taken effect yet.
            self.assertGreater(start.rule.state, frames[lift].scan)
            for f in frames[:lift]:
                ref = reference_values(start, f)
                bottom = any(centroid(ref, c)[1] >= BOTTOM for c in local_peaks(ref))
                self.assertEqual(bottom, f.point is not None and f.point[1] >= BOTTOM)
                self.assertLessEqual(len(local_peaks(f.samples)), 1)

    def test_missed_retap_and_remote_peak(self):
        (_, placement), (start, frames) = list(starts_from_log(LIFTS))[-2:]
        current, candidate = verify(start, frames)
        tap = slice(629 - 17, 632 - 17)
        self.assertEqual([f.peak for f in frames[tap]], [412, 421, 365])
        self.assertEqual(current.peaks[tap], (99, 97, 67))
        self.assertEqual(candidate.peaks[tap], (362, 360, 316))
        self.assertEqual(candidate.shifts[52], 263)

        # Without a cue even a genuine return stays in the outside count.
        row = analyze(start, frames, False, placement)
        self.assertEqual((row.outside, row.extra_reference), ((0, 3), 3))
        index = tap.start
        # A weaker remote peak must still count even when the center wins.
        rest = frames[index].samples[1:]
        for level, outside in ((179, 0), (180, 1)):
            frames[index] = Sample(629, (level,) + rest)
            self.assertEqual(score(candidate, frames, 62, 384 - 17, tap.start, tap.stop),
                             (3, outside, 0))
        frames[index] = Sample(629, (500,) + rest)
        remote = replace(candidate, peaks=candidate.peaks[:index] + (500,) + candidate.peaks[index + 1:])
        self.assertEqual(score(remote, frames, 62, 384 - 17, tap.start, tap.stop), (2, 1, 0))
