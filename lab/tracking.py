"""Offline two-finger IDs for screen peaks in strength order."""


def distance2(a, b):
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2


def assign(previous, points):
    """Return IDs aligned with points, or None if the assignment is ambiguous."""
    if not points:
        return []
    if len(points) > 2 or (len(points) == 2 and points[0] == points[1]):
        return None
    if not previous:
        # Start a gesture in spatial order, independent of pressure.
        if len(points) == 1:
            return [1]
        return [1, 2] if points[0] < points[1] else [2, 1]
    if len(previous) == len(points) == 1:
        return list(previous)

    # One finger joining or lifting leaves just one shared ID per candidate.
    # When both stay down, compare the sum for the pair as a whole.
    def cost(ids):
        return sum(distance2(previous[k], p) for k, p in zip(ids, points) if k in previous)

    direct, swapped = ([1], [2]) if len(points) == 1 else ([1, 2], [2, 1])
    a, b = cost(direct), cost(swapped)
    if a == b:
        return None
    return direct if a < b else swapped


def track(frames):
    """Compute once in time order so replay can seek to any frame."""
    previous = {}
    for points in frames:
        ids = assign(previous, points)
        previous = {} if ids is None else dict(zip(ids, points, strict=True))
        yield ids
