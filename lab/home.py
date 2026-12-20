"""Replay a candidate Home action using only the independent screen and bezel report."""

import argparse
from dataclasses import dataclass
from pathlib import Path

from lab import drift
from lab.coordinates import NOISE, PITCH, THRESHOLD

BOTTOM_ROW = 13 * PITCH


def weak_edge(point, bezel, screen_peak):
    """Offline candidate only. The live report does not carry peak strength."""
    return (bezel and isinstance(point, tuple) and point[1] >= BOTTOM_ROW
            and screen_peak < THRESHOLD + NOISE)


@dataclass(frozen=True)
class Release:
    start: int
    scan: int
    cancelled: bool


class HomeButton:
    """Decide on release so a slide that starts on the bezel can still cancel."""

    def __init__(self):
        self.start = None
        self.screen = False
        self.cancelled = False

    def update(self, scan: int, point: tuple[int, int] | None, bezel: bool) -> Release | None:
        previous_screen = self.screen
        self.screen = point is not None
        if bezel:
            if self.start is None:
                self.start = scan
                # A direct screen-to-bezel switch can skip the entire overlap.
                self.cancelled = previous_screen and not self.screen
            if point is not None and point[1] >= BOTTOM_ROW:
                self.cancelled = True
        elif self.start is not None:
            direct_to_screen = self.screen and not previous_screen
            result = Release(self.start, scan, self.cancelled or direct_to_screen)
            self.start = None
            return result
        return None


def replay(path):
    button = HomeButton()
    releases = []

    def observe(scan, point, bezel):
        result = button.update(scan, point, bezel)
        if result is not None:
            releases.append(result)

    drift.replay(path, on_bezel_report=observe)
    if button.start is not None:
        raise ValueError("recording ended before bezel release")
    return releases


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    events = replay(parser.parse_args().path)
    for event in events:
        action = "cancel" if event.cancelled else "Home"
        print(f"{event.start}–{event.scan - 1}  release {event.scan}  {action}")
    cancelled = sum(e.cancelled for e in events)
    print(f"{len(events) - cancelled} Home actions, {cancelled} cancelled")
