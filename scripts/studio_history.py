"""One reversible trial on the live sketch or ink mask, not an overlay.

Use begin(make_trial(points, mask.shape, seed)), then draw(u) in frame order.
Call undo() and discard() before resuming the original Replay. No other stroke
may write to the same mask between begin and discard.
"""
from math import ceil

from core import need, np
from ink import dab
from strokes import Replay, timing


def _path(points, shape):
    h, w = shape[:2]
    need(h > 0 and w > 0, "empty canvas")
    q = np.array(points, dtype=np.float64, copy=True)
    need(q.ndim == 2 and q.shape[1] == 3 and len(q), "expected nonempty (x,y,r) path")
    need(np.isfinite(q).all() and (q[:, 2] >= 0).all(), "invalid pen position or radius")
    # Sketch echoes can drift a few pixels off the paper. dab clips the brush itself.
    np.clip(q[:, :2], 0, (w - 1, h - 1), out=q[:, :2])
    return q


def _arc(q):
    return np.r_[0., np.cumsum(np.linalg.norm(np.diff(q[:, :2], axis=0), axis=1))]


def make_trial(points, shape, seed):
    """Bend a real path once along its normals; retain pressure and both contacts.

    shape starts with (height, width). Only a two-contact line needs additional
    samples to support a bow. Very short marks deflect proportionally less.
    """
    h, w = shape[:2]
    dtype = np.result_type(np.asarray(points).dtype, np.float32)
    q = _path(points, shape)
    arc = _arc(q)
    length = arc[-1]
    if length == 0:
        return q.astype(dtype, copy=False)
    if len(q) == 2:
        q = np.linspace(q[0], q[-1], 17)
        arc = np.linspace(0., length, len(q))

    rng = np.random.default_rng(seed)
    size = 1.7 + .0014 * max(h, w) + .7 * np.median(q[:, 2])
    amplitude = min(.11 * length, np.clip(size * rng.uniform(.94, 1.18), 2.2, 5.8))
    # A secant over several brush widths ignores skeleton stair steps. Let the
    # normal shrink at tight reversals rather than flipping across the contour.
    span = min(length / 4, 2.5 * amplitude)
    dx, dy = [np.interp(arc + span, arc, a) - np.interp(arc - span, arc, a)
              for a in q[:, :2].T]
    normal = np.column_stack((-dy, dx)) / np.maximum(span, np.hypot(dx, dy))[:, None]
    t = arc / length
    phase = t + rng.uniform(-.28, .28) * t * (1 - t)
    bow = amplitude * np.sin(np.pi * phase) ** 2
    bow[[0, -1]] = 0.
    delta = normal * bow[:, None] * rng.choice((-1, 1))

    # Prefer the inward bow when the seeded direction would flatten on a margin.
    xy = q[:, :2]
    limit = (w - 1, h - 1)
    a = np.clip(xy + delta, 0, limit)
    b = np.clip(xy - delta, 0, limit)
    xy[:] = b if np.abs(b - xy).sum() > np.abs(a - xy).sum() + 1.e-6 else a
    return q.astype(dtype, copy=False)


def _snapshot(mask, q):
    """Save disjoint tiles along the stroke, even for a canvas-wide diagonal."""
    tile = 32
    step = tile // 2
    h, w = mask.shape
    arc = _arc(q)
    samples = np.linspace(0., arc[-1], 1 + ceil(arc[-1] / step))
    # Every center is within half a step of a sample. Include the AA fringe.
    margin = step / 2 + q[:, 2].max() + .5
    xs, ys = [np.interp(samples, arc, a) for a in q[:, :2].T]

    def tiles(center, extent):
        left = int(max(0, center - margin)) // tile
        right = int(min(extent - 1, center + margin)) // tile
        return range(left, right + 1)

    keys = {(j * tile, i * tile) for x, y in zip(xs, ys)
            for j in tiles(y, h) for i in tiles(x, w)}
    blocks = []
    for y, x in keys:
        view = mask[y:y + tile, x:x + tile]
        blocks.append((view, view.copy()))
    return blocks


class History:
    """Single trial. Undo/redo swap local pixels, including pre-existing ink."""

    def __init__(self, mask):
        need(isinstance(mask, np.ndarray) and mask.ndim == 2 and mask.dtype == np.uint8
             and mask.size and mask.flags.writeable, "expected a writable 2D uint8 mask")
        self.mask = mask
        self._blocks = []
        self._replay = None
        self._undone = False

    def begin(self, trial):
        """Cancel any old trial and save the paper before making contact."""
        q = _path(trial, self.mask.shape)
        spans, _, times = timing([("ink", 0, q, 1.)])
        # Stages 0..2 need no region map. Avoid allocating a second full mask
        # in Replay.__init__; bind the live bitmap before the first advance.
        replay = Replay(2, (spans, q, times), self.mask[:0, :0])
        replay.mask = self.mask
        self.discard()
        self._blocks = _snapshot(self.mask, q)
        self._replay = replay
        self._progress = 0.
        self._tip = tuple(map(float, q[0]))

    def draw(self, progress):
        """Advance monotonically from hover (0) to the last contact (1)."""
        r = self._replay
        need(r is not None and not self._undone, "begin or redo a trial before drawing")
        u = float(progress)
        need(self._progress <= u <= 1., "trial progress must increase within [0, 1]")
        if u == self._progress:
            return self._tip
        # Remove the stage lead-in/out. Replay draws every crossed segment;
        # dab sweeps the partial final segment so sparse samples never jump.
        clock = r.times[0] + u * (r.times[-1] - r.times[0])
        r.advance(1. if u == 1. else clock)
        i = r.offset - 1
        tip = r.points[i]
        if i + 1 < len(r.points):
            fraction = (clock - r.times[i]) / (r.times[i + 1] - r.times[i])
            tip = tip + fraction * (r.points[i + 1] - tip)
            dab(self.mask, r.points[i], tip)
        self._tip = tuple(map(float, tip))
        self._progress = u
        return self._tip

    @property
    def changed(self):
        """Count distinct pixels differing from the pre-trial bitmap."""
        if self._undone:
            return 0
        return sum(int(np.count_nonzero(view != saved)) for view, saved in self._blocks)

    def _swap(self):
        count = 0
        for view, saved in self._blocks:
            count += int(np.count_nonzero(view != saved))
            view[:], saved[:] = saved, view.copy()
        self._undone = not self._undone
        return count

    def undo(self):
        """Restore the paper and return the number of pixels actually restored."""
        return self._swap() if self._blocks and not self._undone else 0

    def redo(self):
        """Restore exactly the last drawn prefix; drawing may then continue."""
        return self._swap() if self._undone else 0

    def discard(self):
        """Cancel a visible trial if needed and release both undo and redo."""
        if not self._undone:
            for view, saved in self._blocks:
                view[:] = saved
        self._blocks = []
        self._replay = None
        self._undone = False
