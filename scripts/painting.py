"""Region-clipped paint actions. Coordinates denote pixel centres."""
from functools import lru_cache
from math import atan2, ceil, cos, hypot, sin, sqrt

import cv2
import numpy as np


@lru_cache(maxsize=256)
def _tip(r, stage):
    # Opaque centre, narrow edge for flats, wide falloff for ambient light.
    u = np.arange(-r, r + 1, dtype=np.float32) / r
    d = np.hypot(u[:, None], u)
    t = np.clip((1 - d) / (.07, .25, .49, .18)[stage], 0, 1)
    return np.rint(255 * t * t * (3 - 2 * t)).astype(np.uint8)


def _bucket(mask, z, region, x, y):
    h, w = z.shape
    if not (0 <= x < w and 0 <= y < h and z[y, x] == region):
        return
    # Expand only when the flooded component touches an artificial boundary.
    span = 32
    while True:
        l, t = max(0, x-span), max(0, y-span)
        r, b = min(w, x+span+1), min(h, y+span+1)
        patch = (z[t:b, l:r] == region).astype(np.uint8)
        _, _, _, (i, j, a, c) = cv2.floodFill(patch, None, (x-l, y-t), 2, flags=4)
        if ((l and not i) or (t and not j) or (r < w and i+a == r-l)
                or (b < h and j+c == b-t)):
            span *= 2
            continue
        mask[t:b, l:r][patch == 2] = 255
        return


def apply(mask, z, kind, region, points, stage):
    """Update in place. Max composition makes shared samples idempotent."""
    if not len(points):
        return
    if kind == 'fill':
        _bucket(mask, z, region, round(float(points[0, 0])), round(float(points[0, 1])))
        return
    if kind != 'brush':
        raise ValueError(kind)
    h, w = z.shape
    x, y, radius = points[0].tolist()
    for u, v, size in points.tolist():
        dx, dy = u-x, v-y
        # Interpolate each edge independently of its neighbours.
        steps = max(1, ceil(hypot(dx, dy) / max(1, .43 * min(radius, size))))
        for k in range(1, steps+1):
            f = k / steps
            cx, cy = round(x + f*dx), round(y + f*dy)
            r = max(1, round(radius + f*(size-radius)))
            l, t = max(0, cx-r), max(0, cy-r)
            right, bottom = min(w, cx+r+1), min(h, cy+r+1)
            if l >= right or t >= bottom:
                continue
            area = mask[t:bottom, l:right]
            tip = _tip(r, stage)[t-cy+r:bottom-cy+r, l-cx+r:right-cx+r]
            np.maximum(area, tip, out=area, where=z[t:bottom, l:right] == region)
        x, y, radius = u, v, size


def _sweep(x, y, base, energy, covered, grey, rng, stage):
    h, w = energy.shape
    s = round(1.6 * base)
    window = np.s_[max(0,y-s):y+s+1, max(0,x-s):x+s+1]
    local = energy[window]
    # Principal axis of the change mass, biased along nearby material edges.
    m = cv2.moments(local)
    a, b = m['mu20'] - m['mu02'], 2*m['mu11']
    norm = max(1., m['mu20'] + m['mu02'])
    patch = grey[window]
    gx = cv2.Sobel(patch, cv2.CV_32F, 1, 0)
    gy = cv2.Sobel(patch, cv2.CV_32F, 0, 1)
    xx, yy, xy = cv2.mean(gx*gx, local)[0], cv2.mean(gy*gy, local)[0], cv2.mean(gx*gy, local)[0]
    texture = xx + yy
    a = a/norm + (yy-xx)/(texture+180)
    b = b/norm - 2*xy/(texture+180)
    angle = .5*atan2(b, a) if hypot(a, b) > .09 else rng.uniform(0, 3.142)
    angle += rng.normal(0, .12)
    density = cv2.countNonZero(local) / local.size
    r = base * (.62 + .38*sqrt(density)) * rng.uniform(.82, 1.16)
    r = max(2, round(r * (1 - (.31 if stage == 3 else .17)*texture/(texture+1600))))
    path = [(x, y, r)]
    # Trace outwards in both directions. Reacquire nearby changed pixels on
    # narrow curves, lifting at gaps or already finished passages.
    bend = rng.normal(0, .055)
    for sign in (-1, 1):
        u, v = x, y
        side = []
        n = int(rng.integers(4, 10 if stage != 3 else 7))
        for i in range(1, n+1):
            theta = angle + sign*i*bend
            p = round(u + sign*r*.62*cos(theta))
            q = round(v + sign*r*.62*sin(theta))
            margin = max(1, round(.22*r))
            l, t = max(0, p-margin), max(0, q-margin)
            if l >= w or t >= h or p+margin < 0 or q+margin < 0:
                break
            if not (0 <= p < w and 0 <= q < h and energy[q,p] and covered[q,p] < 255):
                box = np.s_[t:q+margin+1, l:p+margin+1]
                _, value, _, (dx, dy) = cv2.minMaxLoc(energy[box], mask=cv2.bitwise_not(covered[box]))
                if not value:
                    break
                p, q = l+dx, t+dy
            if (p-u)*sign*cos(theta) + (q-v)*sign*sin(theta) < .2*r:
                break
            side.append((p, q, r*(1-.29*(i/n)**2)))
            u, v = p, q
        path = side[::-1] + path if sign < 0 else path + side
    return np.asarray(path, np.float32)


def _flats(region, inside, energy, base, bucket_cap=.18):
    # Leave large expanses for broad strokes and specks for small touch-ups.
    _, labels, stats, _ = cv2.connectedComponentsWithStats(inside, connectivity=4)
    for k in np.argsort(-stats[:, 4]):
        if k == 0:
            continue
        x, y, w, h, area = map(int, stats[k])
        if area < base**2 * .45:
            break
        if area > inside.size * bucket_cap:
            continue
        box = np.s_[y:y+h, x:x+w]
        component = (labels[box] == k).astype(np.uint8)
        _, peak, _, (i, j) = cv2.minMaxLoc(energy[box], mask=component)
        if peak:
            yield 'fill', region, np.array([[x+i, y+j, 2]], np.float32), 1+sqrt(area)/base
            energy[box][component != 0] = 0


def plan_pass(z, order, before, after, rng, stage, *, bucket_cap=.18):
    """Plan one RGB transition, appending any omitted changed region IDs."""
    diff = cv2.absdiff(before, after)
    energy = np.maximum.reduce(cv2.split(diff))
    if not energy.any():
        return []
    grey = cv2.cvtColor(after, cv2.COLOR_RGB2GRAY)
    covered = np.zeros(z.shape, np.uint8)
    base = max(5, round(sqrt(z.size) * (.042, .027, .047, .015)[stage]))
    size = 5*base
    actions = []
    present = np.flatnonzero(np.bincount(z[energy != 0]))
    for region in dict.fromkeys(map(int, [*order, *present])):
        if region not in present:
            continue
        inside = (z == region).astype(np.uint8)
        work = energy * inside
        if stage == 0 and bucket_cap > 0:
            actions.extend(_flats(region, inside, work, base, bucket_cap))
        # Tiles index seeds only. Strokes can freely cross tile boundaries.
        tiles = []
        for y in range(0, z.shape[0], size):
            for x in range(0, z.shape[1], size):
                score = cv2.sumElems(work[y:y+size, x:x+size])[0]
                if score:
                    tiles.append((score, x, y))
        if not tiles:
            continue
        _, px, py = max(tiles)
        cursor = (px+size//2, py+size//2)
        while tiles:
            # Prefer nearby strong changes, breaking equidistant tile ties
            # by the actual pen position instead of row-major traversal.
            cx, cy = cursor
            tile = min(tiles, key=lambda item: (
                (item[1]+size/2-cx)**2 + (item[2]+size/2-cy)**2
                - .4 * item[0] / 255))
            tiles.remove(tile)
            _, px, py = tile
            box = np.s_[py:py+size, px:px+size]
            # Dither ties within uniform colour patches to avoid scan lines.
            priority = work[box] * rng.uniform(.85, 1., work[box].shape).astype(np.float32)
            # Every seed is a changed, unfinished pixel. Its opaque centre
            # guarantees progress even on one-pixel islands and RGB deltas of 1.
            while True:
                remaining = cv2.bitwise_not(covered[box])
                score = priority * remaining
                _, peak, _, (dx, dy) = cv2.minMaxLoc(score)
                if not peak:
                    break
                points = _sweep(px+dx, py+dy, base, work, covered, grey, rng, stage)
                cursor = points[-1,:2].tolist()
                apply(covered, z, 'brush', region, points, stage)
                weight = (.38 + .43*len(points)) * (.2 + .8*min(1, sqrt(peak)/48))
                actions.append(('brush', region, points, weight))
    return actions
