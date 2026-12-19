"""Stateless camera for a paper canvas. All coordinates refer to pixel centres."""
import math

from core import Image, cv, need, np


def view_matrix(shape, out, zoom, cx, cy, angle, focus=None):
    """Map page (x, y, 1) to frame (x, y); positive degrees turn clockwise.

    shape is (height, width), out is (width, height). cx and cy are fractions
    of the page. An optional focus is in page pixels, not fractions. It is a
    visibility constraint, not a tracking target inside the safe area.
    """
    h, w = shape
    need(min(h, w, *out, zoom) > 0 and np.isfinite([zoom, cx, cy, angle]).all(),
         'invalid viewport size, zoom or camera pose')
    frame = np.asarray(out, dtype=np.float64)
    paper = frame * zoom
    scale = paper / (w, h)
    theta = math.radians(angle)
    c, s = math.cos(theta), math.sin(theta)
    rotate = np.array([[c, -s], [s, c]])

    # Clamp in paper axes first, so an unrotated view never exposes the desk.
    # Rotate *after* the full-page resize, about the requested viewport centre.
    travel = np.maximum(0., (paper - frame) / 2)
    pan = np.clip((np.array([cx, cy]) - .5) * paper, -travel, travel)
    offset = (frame - 1) / 2
    if focus is not None:
        fx, fy = focus
        need(np.isfinite([fx, fy]).all(), 'non-finite page focus')
        point = (np.clip([fx, fy], (0, 0), (w - 1, h - 1)) + .5) * scale - paper / 2
        safe = .45 * frame
        projected = rotate @ (point - pan)
        excess = projected - np.clip(projected, -safe, safe)
        pan = np.clip(pan + rotate.T @ excess, -travel, travel)

        # A rotated corner may still hide the tip. Relax the desk constraint
        # only as needed, with the extra margin vanishing at zero rotation.
        projected = rotate @ (point - pan)
        limit = frame * (.5 - min(.05, abs(s) * .5))
        pan += rotate.T @ (projected - np.clip(projected, -limit, limit))

        # On panoramic pages the above correction can move the camera centre
        # off the paper. Slide towards a feasible pose instead of clipping one
        # axis (which could hide the focus again). The anchor is within the
        # inscribed safe circle even at a paper corner: sqrt(2) * .3 < .45.
        margin = .3 * min(frame)
        anchor = np.clip(point, margin - paper / 2, paper / 2 - margin)
        overshoot = np.maximum(0., np.abs(pan) - paper / 2 + .75 * margin)
        pan += (anchor - pan) * np.max(overshoot / np.maximum(np.abs(anchor - pan), 1e-12))

    linear = rotate * scale
    centre = ((w - 1) / 2, (h - 1) / 2)
    return np.column_stack((linear, offset - rotate @ pan - linear @ centre))


def _paper_edge(shape, out, matrix):
    """Signed distance to the nearest paper edge in screen pixels, or None inside."""
    h, w = shape
    ow, oh = out
    inv = cv.invertAffineTransform(matrix)
    corners = np.array([[0, 0], [ow, 0], [ow, oh], [0, oh]]) - .5
    page = corners @ inv[:, :2].T + inv[:, 2] + .5
    if (page >= -1e-8).all() and (page <= (w + 1e-8, h + 1e-8)).all():
        return None

    # Use fractional physical edges (-.5 .. n-.5), not integer polygon
    # vertices. The AA band stays one output pixel wide at every zoom.
    x = np.arange(ow, dtype=np.float32)
    y = np.arange(oh, dtype=np.float32)[:, None]

    def distance(row, span):
        a, b, t = map(float, row)
        d = a * x + b * y + (t - (span - 1) / 2)
        np.abs(d, out=d)
        np.subtract(span / 2, d, out=d)
        d /= math.hypot(a, b)
        return d

    edge = distance(inv[0], w)
    np.minimum(edge, distance(inv[1], h), out=edge)
    return edge


def transform(page, out, matrix):
    """Render a writable RGB uint8 frame using the same matrix as the cursor."""
    page = np.asarray(page)
    need(page.ndim == 3 and page.shape[2] == 3 and page.dtype == np.uint8,
         'expected an RGB uint8 page')
    h, w = page.shape[:2]
    sx, sy = out[0] / w, out[1] / h
    full = ((sx, 0, (sx - 1) / 2), (0, sy, (sy - 1) / 2))
    if np.allclose(matrix, full, rtol=0., atol=1e-9):
        return np.array(Image.fromarray(page).resize(out, Image.Resampling.BICUBIC))

    # A fixed four-tap cubic kernel aliases thin strokes in small previews.
    # Widen its footprint continuously while zooming out, with no grid change.
    reduction = 1. / min(np.linalg.norm(matrix[:, :2], axis=0))
    if reduction > 1.:
        sigma = .5 * math.sqrt(reduction * reduction - 1.)
        page = cv.GaussianBlur(page, (0, 0), sigma)

    # Replication supplies cubic interpolation taps only; the geometric mask
    # below replaces everything beyond the paper, including high-zoom edges.
    dst = cv.warpAffine(page, matrix, out, flags=cv.INTER_CUBIC, borderMode=cv.BORDER_REPLICATE)
    edge = _paper_edge((h, w), out, matrix)
    if edge is None:
        return dst
    alpha = np.clip(edge + .5, 0., 1.)
    edge /= max(3., .014 * min(out))
    np.clip(edge + 1., 0., 1., out=edge)
    desk = cv.convertScaleAbs(edge * edge, alpha=-19., beta=184.)
    return cv.blendLinear(dst, cv.cvtColor(desk, cv.COLOR_GRAY2RGB), alpha, 1. - alpha, dst)
