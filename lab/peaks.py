"""Compare separate active regions with local peaks on the upright screen grid."""

from statistics import median

from lab.coordinates import GRID, NOISE, THRESHOLD, centroid


def neighbors(index):
    y, x = divmod(index, 10)
    return tuple(GRID[10 * r + c]
                 for r in range(max(0, y - 1), min(14, y + 2))
                 for c in range(max(0, x - 1), min(10, x + 2))
                 if (r, c) != (y, x))


NEIGHBORS = {channel: neighbors(i) for i, channel in enumerate(GRID)}


def groups(delta, *, equal=False):
    """Flood-fill above-threshold cells, optionally splitting at changes in strength."""
    remaining = {i for i in GRID if delta[i] >= THRESHOLD}
    while remaining:
        group = [remaining.pop()]
        # Appending to the list extends the walk to the next layer of neighbors.
        for i in group:
            for j in NEIGHBORS[i]:
                if j in remaining and (not equal or delta[i] == delta[j]):
                    remaining.remove(j)
                    group.append(j)
        yield group


def local_peaks(delta):
    """A flat top counts once. Break ties in raw channel order like the controller."""
    peaks = []
    for plateau in groups(delta, equal=True):
        if all(delta[i] >= delta[j] for i in plateau for j in NEIGHBORS[i]):
            peaks.append(min(plateau))
    return sorted(peaks, key=lambda i: (-delta[i], i))


def region_count(delta):
    """Count connected groups above threshold, including diagonal neighbors."""
    return sum(1 for _ in groups(delta))


def screen_median(delta):
    """Estimate the shared offset of a single scan, excluding the bezel."""
    return median(delta[:140])


def quiet_offsets(delta):
    """Estimate background for each group of five alternating columns in a row."""
    background = round(screen_median(delta))
    offsets = []
    for start in range(0, 140, 5):
        # A wide touch can occupy most of a group. Avoid estimating it away.
        quiet = [v for v in delta[start:start + 5] if abs(v - background) <= NOISE // 4]
        offsets.append(round(sum(quiet) / len(quiet)) if len(quiet) >= 2 else background)
    return offsets


def screen(delta, *, weights=None):
    """Estimate each peak independently. The order can change as finger pressure changes."""
    points = []
    for i in local_peaks(delta):
        # A broad signal can leave no positive weights after subtraction.
        values = weights if weights is not None and weights[i] > NOISE else delta
        points.append(centroid(values, i))
    return region_count(delta), points
