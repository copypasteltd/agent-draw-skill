"""A small, screen-space HSV picker. All inputs and compositing are RGB."""
from collections import deque
from colorsys import hsv_to_rgb, rgb_to_hsv
from functools import lru_cache
from math import cos, sin, tau

from core import Image, ImageDraw, cv, np
from PIL import ImageFilter, ImageFont


# Logical coordinates include the soft shadow. Draw once at print resolution,
# then sample down for the video rather than rounding the controls individually.
_AA = 3
_WIDTH, _HEIGHT = 176, 236
_CX, _CY = 88, 122
_INNER, _OUTER = 54, 66
_HALF_SV = 33
_SLOTS = 6
_PAPER = "#f8f9fb"
_INK = "#222735"
_EDGE = "#a7afbc"


def _selection(previous, rgb, progress):
    """Cross the red seam on the short arc; gray has no hue of its own."""
    h0, s0, v0 = rgb_to_hsv(*(c / 255 for c in previous))
    h1, s1, v1 = rgb_to_hsv(*(c / 255 for c in rgb))
    if not s0:
        h0 = h1
    if not s1:
        h1 = h0
    t = min(1., max(0., float(progress)))
    dh = (h1 - h0 + .5) % 1 - .5
    return (h0 + t * dh) % 1, s0 + t * (s1 - s0), v0 + t * (v1 - v0)


def _px(*values):
    return tuple(round(x * _AA) for x in values)


def _spectrum(hue, sat, val):
    """OpenCV float HSV uses degrees. The output is explicitly RGB, not BGR."""
    hsv = np.stack(np.broadcast_arrays(hue, sat, val), axis=-1).astype(np.float32)
    return Image.fromarray(np.rint(cv.cvtColor(hsv, cv.COLOR_HSV2RGB) * 255).astype(np.uint8))


@lru_cache(maxsize=1)
def _shell():
    tile = Image.new("RGBA", _px(_WIDTH, _HEIGHT))
    ImageDraw.Draw(tile).rounded_rectangle(_px(12, 15, 164, 226), 11 * _AA, (16, 24, 38, 66))
    tile = tile.filter(ImageFilter.GaussianBlur(4 * _AA))
    pen = ImageDraw.Draw(tile)
    pen.rounded_rectangle(_px(12, 12, 164, 224), 11 * _AA, _PAPER, _EDGE, _AA)
    pen.rounded_rectangle(_px(13, 13, 163, 48), 10 * _AA, "#e7ebf1")
    pen.rectangle(_px(13, 32, 163, 48), "#e7ebf1")
    pen.line(_px(13, 48, 163, 48), "#cbd1da", _AA)

    # Hue zero is at three o'clock; positive hue is counterclockwise.
    r = _OUTER * _AA
    y, x = np.ogrid[-r:r+1, -r:r+1]
    hue = np.degrees(np.arctan2(-y, x)) % 360
    distance = np.hypot(x, y)
    ring = (distance >= _INNER * _AA) & (distance <= r)
    tile.paste(_spectrum(hue, 1., 1.), _px(_CX - _OUTER, _CY - _OUTER), Image.fromarray(ring))

    # History glyph, followed by recessed slots rather than invented pigments.
    icon = "#5c687b"
    pen.arc(_px(23, 198, 39, 214), 210, 510, icon, 2 * _AA)
    pen.polygon([_px(22, 197), _px(22, 204), _px(28, 203)], icon)
    pen.line(_px(31, 201.5, 31, 206, 35, 208), icon, 2 * _AA)
    return tile, ImageFont.load_default(size=19 * _AA)


def _marker(pen, x, y, radius):
    # The double keyline stays visible on white, on black and across the rim.
    for r, color, width in ((radius, "#10141d", 4), (radius - 1, "white", 2)):
        pen.ellipse(_px(x-r, y-r, x+r, y+r), outline=color, width=width * _AA)


@lru_cache(maxsize=4)
def _picker(width, stage, previous, history, hsv):
    """Cache the complete overlay during steady strokes, never the artwork."""
    shell, font = _shell()
    tile = shell.copy()
    pen = ImageDraw.Draw(tile)
    h, s, v = hsv
    color = tuple(round(c * 255) for c in hsv_to_rgb(h, s, v))
    pen.text(_px(65, 30), stage.capitalize(), _INK, font=font, anchor="lm", stroke_width=1)
    pen.rounded_rectangle(_px(34, 25, 56, 42), 4 * _AA, previous, _EDGE, _AA)
    pen.rounded_rectangle(_px(22, 18, 48, 38), 5 * _AA, color, _PAPER, 2 * _AA)
    pen.rounded_rectangle(_px(22, 18, 48, 38), 5 * _AA, outline="#687385", width=_AA)
    for i in range(_SLOTS):
        x = 46 + 18 * i
        fill = history[i] if i < len(history) else "#e6eaf0"
        pen.rounded_rectangle(_px(x, 198, x+15, 214), 3 * _AA, fill, "#c3cad5", 2)

    ramp = np.linspace(0, 1, 2 * _HALF_SV * _AA + 1, dtype=np.float32)
    square = _spectrum(h * 360, ramp, ramp[::-1, None])
    tile.paste(square, _px(_CX - _HALF_SV, _CY - _HALF_SV))
    radius = (_INNER + _OUTER) / 2
    _marker(pen, _CX + radius * cos(tau*h), _CY - radius * sin(tau*h), 7.5)
    _marker(pen, _CX + (2*s - 1) * _HALF_SV, _CY + (1 - 2*v) * _HALF_SV, 6)

    size = (width, round(width * _HEIGHT / _WIDTH))
    pixels = cv.resize(np.asarray(tile), size, interpolation=cv.INTER_AREA)
    return pixels[:, :, :3].copy(), pixels[:, :, 3].astype(np.float32) / 255


def draw_palette(frame, rgb, previous, progress, stage, history, opacity=1.0, side="left"):
    """Draw on an RGB uint8 frame in place. History is oldest to newest.

    Progress moves both cursors and the front chip from previous to rgb.
    The caller owns the selection interval and visibility, including any fade.
    """
    opacity = min(1., max(0., float(opacity)))
    h, w = frame.shape[:2]
    short = min(w, h)
    if not opacity or short < 16:
        return
    # Allow a little extra space on preview frames; bound even square crops.
    width = round(min(short * .24, max(100, short * .175)))
    margin = round(short * .01)
    x = w - margin - width if side == "right" else margin
    old = tuple(map(int, previous))
    recent = tuple(tuple(map(int, c)) for c in deque(history, maxlen=_SLOTS))
    hsv = _selection(old, tuple(map(int, rgb)), progress)
    panel, alpha = _picker(width, stage, old, recent, hsv)
    target = frame[margin:margin + len(panel), x:x + width]
    a = alpha * opacity
    target[:] = cv.blendLinear(target, panel, 1 - a, a)
