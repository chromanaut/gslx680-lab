from dataclasses import replace
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest

from lab import held
from lab.baseline import starts_from_log
from lab.centered_retaps import interval
from lab.coordinates import NOISE
from lab.distant_recovery import edge_runs
from lab.paths import EXAMPLES
from lab.pause_recovery import held as archived
from lab.recovery import CLOSED
from lab.second_contact import analyze, matched, trials
from lab.short_gap import replay


def header(down=False):
    words = [8000] * 41
    if down:
        words[12], words[17] = 8 * 1480, 8 * 1320
    return "n 0" + "".join(f" {v:08x}" for v in words * 2)


def frame(scan, *, state=0, peak=0, y=448, clear=False):
    values = [0] * 42
    if clear:
        values[12], values[17] = -480, -320
    data = struct.unpack("<21I", struct.pack("<42h", *values))
    point = (320 << 16) + y if peak else 0
    return (f") {scan} {scan} {point:08x} {state:04x}{peak:04x}"
            + "".join(f" {v:08x}" for v in data))


def fixture(second):
    yield header()
    for scan in range(17, 49):
        yield frame(scan)
    for scan in range(49, 65):
        yield frame(scan, state=CLOSED, peak=480)
    yield "r 50 " + header()
    yield "f 50 " + header(True)
    for scan in range(17, 361):
        # Five bottom reports while the center is still held. The center
        # clears at 299 and returns on 335-336 under either baseline.
        edge = second and 130 <= scan < 135
        tap = scan in (335, 336)
        state = (CLOSED if scan >= 130 else 0) if second else (303 if scan >= 303 else 0)
        peak = 500 if edge else 416 if tap and not second else 0
        line = frame(scan, state=state, peak=peak, y=816 if edge else 448, clear=scan >= 299 and not tap)
        if not second and scan == 304:
            line += " + 2 2 003e01a0 00430100"
        yield line


class SecondContactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = TemporaryDirectory()
        cls.addClassCleanup(cls.directory.cleanup)
        cls.path = Path(cls.directory.name) / "paired.log"
        lines = [line for second in held.SECOND_CONTACT for line in fixture(second)]
        cls.path.write_text("follow-pairs\n" + "\n".join(lines) + "\nend\n")
        cls.segments = list(starts_from_log(cls.path))[1::2]

    def test_replay_includes_missed_taps(self):
        cues = []
        held.replay(self.path, cues.append)
        self.assertEqual(cues[1::4], ["Keep holding", "Tap bottom", "Tap bottom", "Keep holding"] * 2)
        self.assertEqual(cues[2::4], ["Lift"] * 8)
        self.assertEqual(cues[3::4], ["Tap center"] * 8)
        pairs = list(matched(trials(self.path)))
        self.assertEqual(len(pairs), 4)
        for control, second in pairs:
            self.assertEqual((control.edge, control.decision, control.reports, control.projected), (0, 303, 2, 2))
            self.assertEqual((second.edge, second.decision, second.reports, second.projected), (5, 130, 0, 2))
            self.assertEqual((second.reference, second.screen, second.gap), (480, 0, 36))

    def test_exclusions(self):
        start, frames = self.segments[1]
        self.assertIn("control", analyze(start, frames, False))
        for scan, fields, reason in (
                (130, dict(home=True), "Home"),
                (131, dict(point=None), "interrupted"),
                (130, dict(point=(320, 448)), "misplaced"),
                (300, dict(point=(320, 810)), "after lift"),
                (30, dict(peak=0), "interrupted"),
                (130, dict(point=(320, 767)), "misplaced")):
            changed = frames.copy()
            changed[scan - 17] = replace(frames[scan - 17], **fields)
            result = analyze(start, changed, True)
            self.assertIn(reason, result)
        self.assertIn("no second", analyze(*self.segments[0], True))
        self.assertIn("missing", analyze(start, frames[:318], True))

    def test_pairing_does_not_depend_on_outcome(self):
        a, b = trials(self.path)[:2]
        self.assertEqual(list(matched([a, "invalid", "invalid", b])), [])
        self.assertEqual(list(matched([a, replace(b, held=90)])), [])
        self.assertEqual(list(matched([a, replace(b, returned=90)])), [])
        self.assertEqual(len(list(matched([a, replace(b, projected=None)]))), 1)

    def test_keep_a_device_miss_even_if_replay_disagrees(self):
        start, frames = self.segments[1]
        changed = frames.copy()
        changed[340 - 17] = replace(frames[340 - 17], point=(320, 448), screen_peak=200)
        result = analyze(start, changed, True)
        self.assertEqual((result.reports, result.outside, result.projected), (0, 1, None))

    def test_reject_unpaired_archives(self):
        for log in ("lift-control-a4", "lift-control-repeat-a4", "centered-retaps-a4", "follow-touch-a4"):
            for start, frames in archived(log):
                self.assertIsInstance(analyze(start, frames, False), str)

    def test_lite_recordings(self):
        idle = held.replay(EXAMPLES / "second-contact-idle-a4lite.log.gz", lambda _: None)
        self.assertIn("11/11 clear bands", idle)
        path = EXAMPLES / "second-contact-a4lite.log.gz"
        rows = trials(path)
        self.assertEqual(rows[3], "tied retap peak on [62, 67]")
        self.assertEqual([(t.edge, t.decision) for t in rows if not isinstance(t, str) and t.second],
                         [(4, 229), (4, 215), (5, 197), (5, 208)])
        pairs = list(matched(rows))
        self.assertEqual([(a.reports, b.reports, b.projected) for a, b in pairs],
                         [(12, 4, 4), (3, 0, 5), (4, 4, 4)])
        for pair in pairs:
            for trial in pair:
                self.assertEqual((trial.outside, trial.other_changes), (0, 0))
        self.assertEqual((rows[2].reference, rows[2].screen, rows[2].reports, rows[2].projected),
                         (649, 175, 0, 3))
        self.assertEqual((rows[5].reference, rows[5].screen, rows[5].gap), (504, 35, 134))

    def test_lite_same_electrode_miss(self):
        start, frames = archived("second-contact-a4lite")[5]
        # Retain the original center samples, varying only whether the
        # bottom reports close recovery.
        peaks = {f.scan: f.screen_peak for f in frames if f.point is not None}
        self.assertEqual(list(peaks), list(range(197, 202)))
        base, _, candidate = edge_runs(start, frames, peaks)
        without_edge = replay(start, frames)
        self.assertEqual((base.state, candidate.state, without_edge.state), (CLOSED, 385, 385))
        self.assertEqual(candidate.shifts[1:], without_edge.shifts)
        self.assertEqual(candidate.shifts[1 + start.channels.index(62)], 561)
        tap = slice(515 - frames[0].scan, 520 - frames[0].scan)
        self.assertEqual([f.peak for f in frames[tap]], [403, 417, 475, 504, 461])
        self.assertEqual([f.screen_peak for f in frames[tap]], [8, 7, 6, 30, 35])
        self.assertEqual(candidate.peaks[tap], (320, 339, 392, 426, 378))
        self.assertEqual(candidate.peaks[tap], without_edge.peaks[tap])

    def test_marked_a4_recordings(self):
        idle = held.replay(EXAMPLES / "second-contact-idle-a4.log.gz", lambda _: None)
        self.assertIn("11/11 clear bands", idle)
        rows = trials(EXAMPLES / "second-contact-a4.log.gz")
        pairs = list(matched(rows))
        self.assertEqual(len(pairs), 4)
        self.assertEqual([(a.reports, a.length, b.reports, b.length, b.projected) for a, b in pairs],
                         [(1, 3, 0, 6, 4), (3, 6, 0, 5, 5), (0, 6, 0, 6, 0), (0, 5, 1, 4, 1)])
        for control, bottom in pairs:
            self.assertEqual(control.reports, control.projected)
            for trial in (control, bottom):
                self.assertEqual((trial.outside, trial.other_changes), (0, 0))

    def test_marked_a4_bottom_closure(self):
        rounds = archived("second-contact-a4")
        for n, decision, expected in ((2, 363, (152, 196, 203, 204, 201, 156)),
                                      (3, 362, (280, 288, 275, 277, 251))):
            start, frames = rounds[n - 1]
            _, begin, end = interval(frames)
            peaks = {f.scan: f.screen_peak for f in frames[:begin] if f.point is not None}
            base, _, candidate = edge_runs(start, frames, peaks)
            self.assertEqual((base.state, candidate.state), (CLOSED, decision))
            self.assertEqual(candidate.peaks[begin:end], expected)
            # Suppress just the distant reports while retaining the same center rows.
            ordinary = replay(start, frames)
            self.assertEqual(ordinary.shifts, candidate.shifts[1:])
            self.assertEqual(ordinary.peaks[begin:end], expected)

    def test_marked_a4_remaining_misses(self):
        rounds = archived("second-contact-a4")
        # Trial 5 corrected two electrodes but missed the one under the return.
        start, frames = rounds[4]
        shifts = {c: v for c, v in zip(start.channels, start.rule.shift, strict=True) if v}
        self.assertEqual(shifts, {62: 137, 67: 155})
        row = analyze(start, frames, False)
        self.assertEqual((row.returned, row.reference, row.screen), (57, 292, 144))

        # Check every five-scan window after lift, even if a bottom tap closed recovery.
        for n, channel in ((6, 57), (8, 62)):
            start, frames = rounds[n - 1]
            gap, begin, _ = interval(frames)
            eligible = set()
            for i in range(begin - gap, begin - 4):
                history = [f.samples for f in frames[i:i + 5]]
                shifts = start.rule.stable_changes(NOISE, history=history)
                eligible.update(c for c, v in zip(start.channels, shifts, strict=True) if v)
            self.assertEqual(eligible, {channel})
            self.assertFalse(any(replay(start, frames).shifts))

    def test_truncated_log(self):
        path = self.path.with_suffix(".short")
        path.write_text("\n".join(self.path.read_text().splitlines()[:-2]) + "\nend\n")
        with self.assertRaises(ValueError):
            trials(path)
