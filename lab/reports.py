"""Decode the controller's report and optionally verify its saved differences."""

import re
import struct

from lab.coordinates import position
from lab.peaks import local_peaks


def unpack_point(report):
    if report == 0:
        return None
    if report == 0xffffffff:
        return "bezel"
    across, down = report >> 16, report & 0xffff
    if not (32 <= across <= 608 and 32 <= down <= 864):
        raise ValueError("coordinate outside sensor grid")
    return across, down


def decode(reply, last):
    if not re.fullmatch(r">(?: [0-9a-f]{8}){74}", reply):
        raise ValueError("invalid coordinate record")
    sequence, report, checksum, *words = (int(x, 16) for x in reply.split()[1:])
    if sequence <= max(last, 64):
        raise ValueError("stale coordinate report")
    *delta, padding = struct.unpack("<142h", struct.pack("<71I", *words))
    if padding or (sum(delta) & 0xffffffff) != checksum:
        raise ValueError("coordinate checksum mismatch")
    point = unpack_point(report)
    expected = position(delta)
    if point != expected:
        raise ValueError(f"scan {sequence} reported {point}, expected {expected}")
    return sequence, point, delta


def decode_peaks(reply, last):
    """Verify peak count and the two strongest channels on the same scan."""
    if not re.fullmatch(r'"(?: [0-9a-f]{8}){76}', reply):
        raise ValueError("invalid peak record")
    record, packed, remaining = reply.rsplit(" ", 2)
    sequence, point, delta = decode(">" + record[1:], last)
    channels = local_peaks(delta)
    expected = len(channels) << 16
    for i, channel in enumerate(channels[:2]):
        expected |= (255 - channel) << (8 - 8 * i)
    if int(packed, 16) != expected:
        raise ValueError(f"scan {sequence} reported {packed}, expected {expected:08x}")
    polls = 65536 - int(remaining, 16)
    if not 0 < polls < 65536:
        raise ValueError("invalid peak poll count")
    return sequence, point, delta, channels[:2], polls
