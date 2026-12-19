"""Order visible ink in subject and construction passes; never invent connectors."""
from collections import defaultdict
from dataclasses import dataclass

from core import math, need, np


TIERS = ("contour", "contact", "structure", "detail", "ornament", "background")


def _subjects(parts, order):
    """Stable topological order. A cross-subject edge constrains the whole group."""
    groups = defaultdict(list)
    waiting = defaultdict(set)
    local = {}
    for key, part in parts.items():
        subject = part["subject"]
        groups[subject].append(key)
        local[key] = set()
        for prev in part.get("after", ()):
            need(prev in parts, f"ink: unknown dependency {prev} for region {key}")
            other = parts[prev]["subject"]
            if other == subject:
                local[key].add(prev)
            else:
                waiting[subject].add(other)

    # Prefer the supplied drawing order within each tier, not z (occlusion) order.
    index = {k: i for i, k in enumerate(order)}
    result = {}
    while groups:
        ready = [s for s in groups if not waiting[s] - result.keys()]
        need(ready, "ink: cyclic dependencies between subjects")
        subject = min(ready, key=lambda s: all(parts[k]["role"] == "background" for k in groups[s]))
        result[subject] = sorted(groups.pop(subject), key=lambda k: index.get(k, len(order)))
    return result, local


def _unique(paths):
    """Consume each exact undirected pressure segment once, even in retraced seams."""
    seen = set()
    for source, path in enumerate(paths):
        q = np.asarray(path, np.float32)
        if not len(q):
            continue
        start = 0
        a = q[0].tobytes()
        for j, point in enumerate(q[1:], 1):
            b = point.tobytes()
            edge = a + b if a < b else b + a
            if edge in seen:
                if j - start >= 2:
                    yield source, q[start:j]
                start = j
            else:
                seen.add(edge)
            a = b
        if len(q) - start >= 2:
            yield source, q[start:]


def _owners(z, subjects, parts):
    """Give a shared arc to one side only, independent of traversal direction."""
    priority = np.full(256, 256, dtype=int)
    # A hand owns its grip. A trim line belongs with its ornament, not the shirt.
    roles = {"contact": 0, "ornament": 1, "body": 2, "prop": 2, "background": 3}
    keys = [k for group in subjects.values() for k in group]
    subject = np.zeros(256, int)
    for i, group in enumerate(subjects.values()):
        subject[group] = i
    keys.sort(key=lambda k: (parts[k]["role"] == "background", subject[k], roles[parts[k]["role"]]))
    priority[keys] = np.arange(len(keys))
    area = np.bincount(z.ravel(), minlength=256)
    need(not np.any((area > 0) & (priority == 256)), "ink: visible region missing from parts")
    sizes = np.sqrt(np.bincount(subject, weights=area))
    return priority, subject, np.sqrt(area), sizes[subject]


def _runs(ids, distances, minimum):
    """Reject short excursions across a ragged mask, not short original strokes."""
    cuts = np.r_[0, np.flatnonzero(ids[1:] != ids[:-1]) + 1, len(ids)]
    if len(cuts) == 2:
        yield 0, len(ids), int(ids[0])
        return
    arc = np.r_[0., np.cumsum(distances)]
    lengths = np.diff(arc[cuts])
    anchors = np.flatnonzero(lengths >= minimum)
    if not len(anchors):
        winner = np.bincount(ids[cuts[:-1]], weights=lengths).argmax()
        yield 0, len(ids), int(winner)
        return
    start = 0
    for a, b in zip(anchors, anchors[1:]):
        if ids[cuts[a]] != ids[cuts[b]]:
            middle = (arc[cuts[a+1]] + arc[cuts[b]]) * .5
            end = int(np.searchsorted(arc, middle))
            yield start, end, int(ids[cuts[a]])
            start = end
    yield start, len(ids), int(ids[cuts[anchors[-1]]])


def _pieces(q, z, priority, subject, scale):
    """Probe segment normals to distinguish a seam from crossing into another part."""
    delta = np.diff(q, axis=0)
    dist = np.hypot(delta[:, 0], delta[:, 1])
    # vectorize samples at <= 2.15 * scale. Probe sparse inputs as well, but
    # interpolate geometry only if a real crossing falls between two samples.
    if dist.max() > 2.2 * scale:
        count = np.ceil(dist / (1.25 * scale)).astype(int).clip(1)
        idx = np.repeat(np.arange(len(dist)), count)
        t = (np.arange(len(idx)) - np.repeat(count.cumsum() - count, count)) / count[idx]
        samples = np.vstack((q[idx] + delta[idx] * t[:, None], q[-1])).astype(np.float32)
        delta = np.diff(samples, axis=0)
        dist = np.hypot(delta[:, 0], delta[:, 1])
        original = np.r_[t == 0, True]
    else:
        samples = q
        original = None
    h, w = z.shape
    mid = samples[:-1] + .5 * delta
    reach = (1.25 * scale + mid[:, 2]) / np.maximum(dist, 1e-6)
    dx, dy = -delta[:, 1] * reach, delta[:, 0] * reach

    def labels(x, y):
        return z[np.rint(y).astype(int).clip(0, h-1), np.rint(x).astype(int).clip(0, w-1)]

    x, y = mid[:, :2].T
    center = labels(x, y)
    a, b = labels(x + dx, y + dy), labels(x - dx, y - dy)
    seam = (a != b) & ((center == a) | (center == b))
    outside = seam & (subject[a] != subject[b])
    owner = np.where(seam, np.where(priority[a] < priority[b], a, b), center)
    for lo, hi, key in _runs(owner, dist, 3.5 * scale):
        piece = samples[lo:hi+1]
        if original is not None:
            keep = original[lo:hi+1].copy()
            keep[0] = keep[-1] = True
            piece = piece[keep]
        length = float(dist[lo:hi].sum())
        if length > 0:
            yield key, piece, length, float(outside[lo:hi].mean()), float(seam[lo:hi].mean())


def _tier(role, length, extent, size, subject_size, outside, seam, scale):
    if role == "background":
        return 5
    if role == "ornament":
        return 4
    local = max(12 * scale, .23 * size)
    if role == "contact":
        return 1 if length >= local * .4 or seam >= .35 else 3
    # Local scale alone would promote every lash in a tightly masked eye to a
    # major contour. Require subject-scale reach unless on the silhouette.
    major = max(local, .085 * subject_size)
    if outside >= .35 and length >= .35 * major:
        return 0
    if size >= .10 * subject_size or extent >= .18 * subject_size:
        if (seam >= .35 and extent >= major) or extent >= major * 1.35:
            return 0
    if seam >= .35 or length >= local * .5:
        return 2
    return 3


@dataclass
class _Stroke:
    source: int
    q: np.ndarray
    length: float
    extent: float


def _route(batch, last, scale):
    """Start with a defining gesture. Follow connected tips before lifting far."""
    ends = np.array([s.q[[0, -1], :2] for s in batch])
    widths = np.array([s.q[[0, -1], 2] for s in batch])
    # Prefer entering at the stronger tip; break ties top-down, then left-right.
    direction = ends[:, :, 1] + .45 * ends[:, :, 0]
    penalty = 3 * scale * (direction > direction[:, ::-1]) - 2 * widths
    importance = np.array([math.sqrt(scale * s.extent) for s in batch])
    for j in range(len(batch)):
        if last is None:
            travel = 0.
        else:
            travel = np.hypot(ends[:, :, 0] - last[0], ends[:, :, 1] - last[1])
            if not j:
                travel = np.minimum(travel, 15 * scale)
        cost = travel + penalty - (4 if not j else .95) * importance[:, None]
        i, flip = divmod(int(cost.argmin()), 2)
        stroke = batch[i]
        q = stroke.q[::-1] if flip else stroke.q
        last = q[-1, :2]
        importance[i] = -np.inf
        yield stroke, q


def _weight(q, length, tier, scale):
    # Preserve vectorize's pressure and tapered tips at every original sample,
    # including split points. Spend more time on loaded strokes and turns.
    d = np.diff(q[:, :2], axis=0)
    d /= np.maximum(np.hypot(d[:, 0], d[:, 1])[:, None], 1e-6)
    turns = float(np.maximum(0, 1 - (d[1:] * d[:-1]).sum(axis=1)).sum())
    load = min(1., float(q[:, 2].mean()) / (2 * scale ** .72))
    effort = 1 + .22 * load + .22 * min(1., turns / 2)
    pace = (1.12, 1.26, 1., .9, 1.03, .76)[tier]
    return float((length ** .85 + 2 * scale) * effort * pace)


def arrange(paths, z, order, parts):
    """Return timing actions and parallel JSON metadata, without mutating inputs.

    A subject is never interrupted. Within a subject the lowest ready tier
    wins; an explicit `after` waits for *all* passes of its prerequisites.
    `round` counts actual passes within that subject, so it still increases
    when an unlocked prerequisite chain returns to a lower `tier_rank`.
    """
    subjects, local = _subjects(parts, order)
    priority, subject_id, size, subject_size = _owners(z, subjects, parts)
    scale = max(.85, min(2.4, max(z.shape) / 1400))
    batches = {k: defaultdict(list) for k in parts}
    for source, q in _unique(paths):
        for key, piece, length, outside, seam in _pieces(q, z, priority, subject_id, scale):
            extent = math.hypot(*np.ptp(piece[:, :2], axis=0))
            tier = _tier(parts[key]["role"], length, extent, size[key], subject_size[key],
                         outside, seam, scale)
            batches[key][tier].append(_Stroke(source, piece, length, extent))

    actions, metadata = [], []
    last = None
    for subject, keys in subjects.items():
        pending = dict.fromkeys(keys)
        previous, turn = None, 0
        while pending:
            ready = [k for k in pending if local[k].isdisjoint(pending)]
            need(ready, f"ink: cyclic dependencies within subject {subject}")
            key = min(ready, key=lambda k: min(batches[k], default=-1))
            if not batches[key]:
                del pending[key]
                continue
            tier = min(batches[key])
            if previous != tier:
                turn += 1
                previous = tier
            for stroke, q in _route(batches[key].pop(tier), last, scale):
                weight = _weight(q, stroke.length, tier, scale)
                actions.append(("ink", int(key), q, weight))
                metadata.append(dict(subject=subject, tier=TIERS[tier], tier_rank=tier,
                                     round=turn, source_index=stroke.source))
                last = q[-1, :2]
    return actions, metadata
