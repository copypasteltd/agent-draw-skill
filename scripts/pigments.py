"""Estimate one flat swatch per material, then separate its lighting shapes."""
from core import cv, need, np
from scipy.ndimage import find_objects


def _rgb(code):
    return list(bytes.fromhex(code[1:]))


def _swatch(rgb, mask, fallback):
    if not mask.any():
        return np.rint(fallback).astype(int).tolist()
    # Per-channel medians keep the actual reflected hue, not a black overlay.
    return np.rint(np.median(rgb[mask], axis=0)).astype(int).tolist()


def _shapes(candidate, clear, radius, minimum):
    """Consolidate pinholes and short breaks, then clip before counting areas."""
    if not candidate.any():
        return candidate
    size = 2 * radius + 1
    disk = cv.getStructuringElement(cv.MORPH_ELLIPSE, (size, size))
    merged = cv.morphologyEx(candidate.astype(np.uint8), cv.MORPH_CLOSE, disk)
    merged[~clear] = 0
    _, labels, stats, _ = cv.connectedComponentsWithStats(merged)
    keep = stats[:, cv.CC_STAT_AREA] >= minimum
    keep[0] = False
    return keep[labels]


def _tones(field, zones, sample):
    # Let a lit hand inform the colour of a larger shaded arm. Area alone
    # loses the smaller patch; equal votes give tiny fragments too much say.
    ids = zones[sample]
    counts = np.bincount(ids)
    weights = 1 / np.sqrt(np.maximum(counts, 1))
    hist = np.bincount(np.rint(field[sample]).astype(int), weights=weights[ids])
    cdf = np.cumsum(hist)
    return np.searchsorted(cdf, cdf[-1] * np.array([.06, .35, .65, .94, .96])).astype(float)


def _material(rgb, luma, zones, clear, sample, base, scale, style):
    # Normalized convolution: neither ink nor adjacent materials contribute
    # to the local light field, even along a narrow rim or at a crop edge.
    paper = style == "paper"
    sigma = scale * (2.3 if paper else 1.45)
    radius = max(1, round(sigma))
    minimum = min(round(32 * scale**2), max(8, int(clear.sum()) // 100))
    gap = {"soft": 6, "paper": 11}.get(style, 9)
    if not sample.any():
        sample = clear
    if not sample.any():
        # No uninked evidence: never infer a shadow from a solid ink mark.
        return {"base": base or [128]*3}, dict.fromkeys(("shadow", "deep", "light"), clear)

    weight = sample.astype(np.float32)
    mass = cv.GaussianBlur(weight, (0, 0), sigma)
    field = cv.GaussianBlur(weight * luma, (0, 0), sigma) / np.maximum(mass, 1e-6)
    valid = clear & (mass > .001)

    # Anchor the diffuse colour above the shadow population but below glints.
    # A manually picked base can steer the anchor, not recolour the evidence.
    low, lower, anchor, upper, high = _tones(field, zones, sample)
    if base is not None:
        hint = np.dot(base, [.299, .587, .114])
        anchor = np.clip(hint, lower, upper)
    else:
        diffuse = sample & (np.abs(field - anchor) <= 5)
        base = _swatch(rgb, diffuse, [128]*3)

    dark_cut = anchor - np.clip(.29 * (anchor-low), gap, 21)
    light_cut = anchor + np.clip(.48 * (high-anchor), gap+1, 26)
    # Require both a local mass and a matching source pixel before joining
    # the shapes: one grain of very dark pigment cannot seed a blurred halo.
    dark = (luma < dark_cut) & valid
    bright = (luma > light_cut) & valid
    shadow = _shapes(dark & (field < dark_cut), valid, radius, minimum)
    light = _shapes(bright & (field > light_cut), valid & ~shadow, radius, minimum)
    deep = np.zeros_like(clear)
    dark_samples = shadow & sample & dark
    if dark_samples.any():
        # Measure raw values only within the cleaned shape. Blurring a hard
        # boundary would invent a second tonal band inside a flat shadow.
        floor, body = np.percentile(luma[dark_samples], [5, 72]).astype(float)
        if body-floor >= gap * 1.6:
            cut = .56*floor + .44*body
            deep = _shapes(shadow & (field < cut) & (luma < cut), shadow, radius, minimum)

    shades = {"base": base}
    shades["shadow"] = _swatch(rgb, dark_samples & ~deep, np.multiply(base, .78))
    shades["deep"] = _swatch(rgb, dark_samples & deep, np.multiply(shades["shadow"], .68))
    shades["light"] = _swatch(rgb, sample & light & bright, np.multiply(base, .65) + 255*.35)
    return shades, {"shadow": shadow, "deep": deep, "light": light}


def build(rgb, z, parts, ink, p):
    """Return boolean pass masks and JSON-ready RGB swatches by visible zone.

    Regions sharing (subject, material) share a diffuse pigment, even if one
    is entirely in cast shadow. Explicit lighting swatches are per region.
    """
    groups = {}
    for key, part in parts.items():
        groups.setdefault((part["subject"], part["material"]), []).append(int(key))
    lookup = np.zeros(256, np.int16)
    for index, keys in enumerate(groups.values(), 1):
        lookup[keys] = index
    materials = lookup[z]
    need(np.all(materials), "missing part for visible pigment zone")
    bounds = find_objects(materials, max_label=len(groups))
    layers = {key: np.zeros_like(z, bool) for key in ("base", "shadow", "deep", "light")}
    layers["base"].fill(True)
    palette = {}
    scale = max(.7, min(2.5, max(z.shape) / 1450))
    luma = cv.cvtColor(rgb, cv.COLOR_RGB2GRAY)
    # Skip the antialiased skirt when sampling; extend tones up to the line.
    near_ink = cv.dilate(ink, np.ones((3, 3), np.uint8)) >= 32
    for index, keys in enumerate(groups.values(), 1):
        roi = bounds[index-1]
        need(roi is not None, "no pixels for pigment group")
        clear = (materials[roi] == index) & (ink[roi] < 32)
        bases = {parts[k]["base"].lower() for k in keys if "base" in parts[k]}
        need(len(bases) <= 1, "conflicting base pigments for the same subject and material")
        base = _rgb(bases.pop()) if bases else None
        shades, masks = _material(rgb[roi], luma[roi], z[roi], clear, clear & ~near_ink[roi],
                                  base, scale, p.get("style", "clean"))
        for layer, mask in masks.items():
            layers[layer][roi] |= mask
        for k in keys:
            palette[k] = {"base": shades["base"].copy()}
            for layer in masks:
                color = parts[k].get(layer)
                palette[k][layer] = _rgb(color) if color else shades.get(layer, shades["base"]).copy()
    return layers, palette
