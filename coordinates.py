"""Single-touch estimates in upright sensor units. No report or display calibration needed."""

COLUMNS = (0, 5, 1, 6, 2, 7, 3, 8, 4, 9)
GRID = tuple(10 * row + offset for row in reversed(range(14)) for offset in COLUMNS)
PITCH = 64
THRESHOLD = 180
NOISE = 64


def position(delta):
    """Use one local peak. Channel 140 is separate from the screen and 141–149 are unknown."""
    peak = max(delta[:141])
    if peak < THRESHOLD:
        return None
    if delta[140] == peak:
        return "bezel"

    return centroid(delta, delta.index(peak))


def centroid(delta, channel):
    """Use the 3 × 3 neighborhood of an above-threshold screen peak."""
    row, column = divmod(GRID.index(channel), 10)
    across = down = total = 0
    for y in range(max(0, row - 1), min(14, row + 2)):
        for x in range(max(0, column - 1), min(10, column + 2)):
            weight = max(0, delta[GRID[y * 10 + x]] - NOISE)
            across += x * weight
            down += y * weight
            total += weight

    def center(moment):
        return PITCH // 2 + (PITCH * moment + total // 2) // total

    return center(across), center(down)


def reference(contact):
    """Orient an ordinary OEM report for comparison with the upright grid."""
    if contact and contact[2] == 0 and contact[3] == 1:
        return contact[1], 14 * PITCH - contact[0]
    return None
