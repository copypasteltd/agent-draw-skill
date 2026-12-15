"""Reconstruct pressure strokes in pixel space. No animation or file I/O."""
from math import ceil, floor, hypot, sqrt

import cv2 as cv
import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.spatial import cKDTree
from skimage.morphology import skeletonize


def dab(mask, p0, p1):
    """Union the sweep of a linearly varying disc with a uint8 coverage mask."""
    x, y, r = map(float, p0)
    u, v, s = map(float, p1)
    dx, dy, dr = u-x, v-y, s-r
    length = hypot(dx, dy)
    if length <= abs(dr):
        # One cap contains the entire sweep, including zero-length dabs.
        if dr > 0:
            x, y, r = u, v, s
        u, v, s = x, y, r
        dx = dy = slope = 0.0
        cosine = 1.0
    else:
        dx, dy, slope = dx/length, dy/length, dr/length
        cosine = sqrt(max(0.0, 1-slope*slope))
    h, w = mask.shape
    left = max(0, ceil(min(x-r, u-s)-.5))
    right = min(w, floor(max(x+r, u+s)+.5)+1)
    top = max(0, ceil(min(y-r, v-s)-.5))
    bottom = min(h, floor(max(y+r, v+s)+.5)+1)
    # In the tangent region use signed distance to the common tangent;
    # outside it use the nearer round cap. Scalar math for tiny footprints.
    for j in range(top, bottom):
        b = j-y
        for i in range(left, right):
            a = i-x
            along = dx*a+dy*b
            across = abs(dy*a-dx*b)
            t = along*cosine+across*slope
            if t <= 0:
                d = r-hypot(a, b)
            elif t >= length*cosine:
                d = s-hypot(i-u, j-v)
            else:
                d = r+along*slope-across*cosine
            if d > -.5:
                value = 255 if d >= .5 else int(128+255*d)
                if value > mask[j, i]:
                    mask[j, i] = value


def rasterize(strokes, shape):
    """Replay the same segments used for animation. Zero means bare paper."""
    mask = np.zeros(shape, np.uint8)
    for path in strokes:
        for a, b in zip(path, path[1:]):
            dab(mask, a, b)
    return mask


def _candidates(rgb, style, scale, gain):
    paper = style == "paper"
    gray = cv.cvtColor(rgb, cv.COLOR_RGB2GRAY)
    clean = cv.bilateralFilter(gray, 7 if paper else 5, 21 if paper else 10, 2)
    def blur(a, sigma):
        return cv.GaussianBlur(a, (0, 0), sigma)
    def disk(radius):
        n = 2*round(radius)+1
        return cv.getStructuringElement(cv.MORPH_ELLIPSE, (n, n))

    # Measure coherence from the smoothed structure tensor. Even a thin
    # dark stroke with opposing gradients has a consistent local normal.
    base = blur(clean.astype(np.float32), .64*scale)
    gx = cv.Sobel(base, -1, 1, 0)
    gy = cv.Sobel(base, -1, 0, 1)
    xx, xy, yy = (blur(a, 1.8*scale) for a in (gx*gx, gx*gy, gy*gy))
    coherence = cv.magnitude(xx-yy, 2*xy)/(xx+yy+12)
    del xx, xy, yy, gx, gy
    trough = cv.morphologyEx(base, cv.MORPH_BLACKHAT, disk(4*scale))
    score = trough*(.57+.43*coherence)*gain
    # Keep faint tails attached to a reliable core. Suppress texture before
    # using the result as an exclusion zone for single-sided boundaries.
    low = 7 if paper else 5
    # Relative contrast separates lashes and pupil cores from nearby shadows.
    local_peak = cv.dilate(score, disk(2.3*scale))
    support = (score > low) & (score > .32*local_peak)
    # Preserve broad dark accents (upper lashes, pupils) where fine
    # blackhat misses the center. Limit their footprint to dark cores.
    shadow = cv.morphologyEx(base, cv.MORPH_BLACKHAT, disk(7*scale))
    accents = (base < 116) & (shadow > 54) & (base < blur(base, 5*scale)-24)
    support |= accents
    score[accents] = np.maximum(score[accents], shadow[accents]*gain)
    del shadow, accents, local_peak
    _, labels = cv.connectedComponents(support.astype(np.uint8))
    hits = np.bincount(labels[support & (score > low*1.9)], minlength=int(labels.max())+1)
    ridges = hits[labels] >= 3
    del labels, hits
    smooth = blur(clean, 1.05*scale)
    threshold = (39 if style == "soft" else 58)/(gain*scale)
    edges = cv.Canny(smooth, .43*threshold, threshold, L2gradient=True)
    edges[cv.dilate(ridges.astype(np.uint8), disk(2.5*scale)) > 0] = 0
    slope = cv.magnitude(cv.Sobel(smooth, cv.CV_32F, 1, 0),
                         cv.Sobel(smooth, cv.CV_32F, 0, 1))
    score = np.where(ridges, score, slope*.26*gain*scale)
    width = cv.distanceTransform(ridges.astype(np.uint8), cv.DIST_L2, 5)
    return skeletonize(ridges | (edges > 0)), score, coherence, width


def _trace(skeleton):
    """Walk each skeleton pixel once, favoring straight exits at junctions."""
    w = skeleton.shape[1]
    offsets = (1, -1, w, -w, w+1, w-1, 1-w, -1-w)
    pixels = np.flatnonzero(skeleton).tolist()
    free = set(pixels)
    def adjacent(i):
        return [i+d for d in offsets if i+d in free and abs((i+d)%w-i%w) <= 1]
    tips = [i for i in pixels if len(adjacent(i)) == 1]
    for start in tips + pixels:
        if start not in free:
            continue
        path = [start]
        free.remove(start)
        for side in range(2):
            if side:
                path.reverse()
            i = path[-1]
            while choices := adjacent(i):
                if len(choices) > 1 and len(path) > 1:
                    k = path[-min(5, len(path))]
                    dx, dy = i%w-k%w, i//w-k//w
                    def alignment(j):
                        a, b = j%w-i%w, j//w-i//w
                        return (a*dx+b*dy)/hypot(a, b)
                    i = max(choices, key=alignment)
                else:
                    i = choices[0]
                free.remove(i)
                path.append(i)
        if len(path) >= 4:
            yield np.asarray(path)


def _join(paths, gap):
    """Match facing tips one-to-one, then traverse chains and cycles."""
    if not paths:
        return
    ends = np.concatenate([p[[0, -1], :2] for p in paths])
    inside = np.concatenate([p[[min(5, len(p)-1), -min(6, len(p))], :2] for p in paths])
    tangents = ends-inside
    tangents /= np.maximum(1, np.linalg.norm(tangents, axis=1, keepdims=True))
    candidates = []
    for i, j in cKDTree(ends).query_pairs(gap):
        if i//2 == j//2:
            continue
        vec = ends[j]-ends[i]
        d = hypot(*vec)
        a, b = tangents[i], tangents[j]
        facing = min(a@vec, -b@vec)/d
        if facing > (.34 if d < 3 else .67) and a@b < -.45:
            candidates.append((d+gap*(1-facing+.4*(1+a@b)), i, j))
    links = {}
    for _, i, j in sorted(candidates):
        if i not in links and j not in links:
            links[i], links[j] = j, i
    seen = set()
    for i in sorted(range(len(ends)), key=links.__contains__):
        pieces = []
        while i//2 not in seen:
            seen.add(i//2)
            curve = paths[i//2]
            pieces.append(curve[::-1] if i%2 else curve)
            if i^1 not in links:
                break
            i = links[i^1]
        if pieces:
            yield np.concatenate(pieces)


def _finish(curve, scale, detail):
    xy, signal, width = curve[:, :2], curve[:, 2], curve[:, 3]
    closed = hypot(*(xy[-1]-xy[0])) < 2.1*scale
    mode = "wrap" if closed else "nearest"
    pts = gaussian_filter1d(xy, 1.12*scale, axis=0, mode=mode)
    pressure = gaussian_filter1d(signal, 2.3*scale, mode=mode)
    depth = gaussian_filter1d(width, 2.3*scale, mode=mode)
    if closed:
        pts = np.vstack((pts, pts[:1]))
        pressure = np.append(pressure, pressure[0])
        depth = np.append(depth, depth[0])
    arc = np.r_[0., np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
    length = arc[-1]
    # Short accents need more contrast than long, coherent hair strands.
    power = float(signal.mean())
    if length < max(3.5, (3.5+13*np.exp(-power/24))*scale/detail**.45):
        return
    if power < (9+9*np.exp(-length/32)):
        return
    s = np.linspace(0, length, max(5, ceil(length/(2.15*scale))+1))
    weight = np.clip((pressure-8)/80, 0, 1)
    body = .49+.29*weight+.08*min(length/90, 1)
    body += .66*weight*np.clip(depth/scale-1.4, 0, 2.6)
    radius = np.interp(s, arc, body)*scale**.72
    if not closed:
        taper = min(9*scale, length*.25)
        radius *= .36+.64*np.sqrt(np.minimum(1, np.minimum(s, length-s)/taper))
    return np.column_stack((np.interp(s, arc, pts[:, 0]),
                            np.interp(s, arc, pts[:, 1]), radius)).astype(np.float32)


def vectorize(rgb, p):
    """Extract a list of float32 [x, y, radius] paths from uint8 RGB."""
    h, w = rgb.shape[:2]
    if min(h, w) < 3:
        return []
    detail = float(np.clip(p.get("ink_detail", 1.), .5, 1.5))
    scale = max(.85, min(2.4, max(h, w)/1400))
    gain = max(.05, float(p.get("strength", 1.)))*detail**.72
    skeleton, score, coherence, width = _candidates(rgb, p.get("style"), scale, gain)
    paths = []
    for ids in _trace(skeleton):
        strength = score.flat[ids]
        direction = coherence.flat[ids]
        core = np.flatnonzero((strength > 14) | ((strength > 8) & (direction > .6)))
        if len(core) < 3 or (direction.mean() < .36 and strength.mean() < 24):
            continue
        ids = ids[max(0, core[0]-2):core[-1]+3]
        paths.append(np.column_stack((ids%w, ids//w, score.flat[ids], width.flat[ids])))
    strokes = []
    for curve in _join(paths, 7*scale):
        path = _finish(curve, scale, detail)
        if path is not None:
            strokes.append(path)
    return strokes
