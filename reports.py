"""Verify a controller report against the differences saved for that exact scan."""

import re
import struct

from coordinates import position


def decode(reply, last):
    if not re.fullmatch(r">(?: [0-9a-f]{8}){74}", reply):
        raise ValueError("invalid coordinate record")
    sequence, report, checksum, *words = (int(x, 16) for x in reply.split()[1:])
    if sequence <= max(last, 64):
        raise ValueError("stale coordinate report")
    *delta, padding = struct.unpack("<142h", struct.pack("<71I", *words))
    if padding or (sum(delta) & 0xffffffff) != checksum:
        raise ValueError("coordinate checksum mismatch")
    if report == 0:
        point = None
    elif report == 0xffffffff:
        point = "bezel"
    else:
        point = report >> 16, report & 0xffff
    expected = position(delta)
    if point != expected:
        raise ValueError(f"scan {sequence} reported {point}, expected {expected}")
    return sequence, point, delta
