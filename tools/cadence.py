"""Read-only MP4 cadence check. Print JSON to stdout (NumPy + FFmpeg/ffprobe).

Compare identical windows, frame rates and scale. PTS measure presentation timing,
not playback performance. RGB differences include camera, cursor and compression.
Small strokes may fall below the low-change threshold. A large changed area can
also come from motion. The mean color shift helps distinguish fills from motion.
"""

import argparse
import json
import math
import subprocess
from fractions import Fraction
from pathlib import Path

import numpy as np


def probe(source, start, end):
    # Decode in presentation order, not packet order. Select the same frame indices
    # in FFmpeg to avoid keyframe seek errors and rounding at the half-open edges.
    args = [
        "ffprobe", "-v", "error", "-protocol_whitelist", "file", "-f", "mov",
        "-select_streams", "v:0", "-show_frames", "-show_entries",
        "stream=codec_name,width,height,time_base,avg_frame_rate,r_frame_rate:frame=pts",
        "-of", "json", source,
    ]
    result = subprocess.run(args, capture_output=True)
    if result.returncode or result.stderr:
        raise ValueError(result.stderr.decode(errors="replace").strip() or "ffprobe failed")
    info = json.loads(result.stdout)
    if not info.get("streams") or not info.get("frames"):
        raise ValueError("No decodable video frames")
    stream = info["streams"][0]
    tick = Fraction(stream["time_base"])
    frames = info["frames"]
    if any("pts" not in frame for frame in frames):
        raise ValueError("Missing decoded PTS, cannot align frames")
    origin = int(frames[0]["pts"])
    pts = np.array([int(frame["pts"]) - origin for frame in frames], dtype=np.int64)
    if np.any(np.diff(pts) < 0):
        raise ValueError("Decoded PTS go backwards, cannot select a continuous window")
    bounds = [math.ceil(Fraction(str(s)) / tick) for s in (start, end)]
    first, stop = map(int, np.searchsorted(pts, bounds))
    if stop - first < 2:
        raise ValueError("Need at least two frames in [start, end). Check the window and video duration")
    return stream, origin, first, pts[first:stop], tick


def differences(source, first, count, width, height, pixel_delta):
    vf = (f"trim=start_frame={first}:end_frame={first + count},"
          f"scale={width}:{height}:flags=area")
    args = [
        "ffmpeg", "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file",
        "-noautorotate", "-f", "mov", "-i", source, "-map", "0:v:0", "-vf", vf,
        "-fps_mode", "passthrough", "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1",
    ]
    size = width * height * 3
    stats = []
    previous = None
    with subprocess.Popen(args, stdout=subprocess.PIPE) as proc:
        while raw := proc.stdout.read(size):
            if len(raw) != size:
                raise ValueError("Truncated RGB frame")
            frame = np.frombuffer(raw, np.uint8).reshape(-1, 3).astype(np.int16)
            if previous is not None:
                delta = frame - previous
                absolute = np.abs(delta)
                changed = absolute.sum(axis=1) >= 3 * pixel_delta
                shift = np.abs(delta.mean(axis=0)).max()
                stats.append((absolute.mean(), 100 * changed.mean(), shift))
            previous = frame
        if proc.wait() or len(stats) != count - 1:
            raise ValueError(f"FFmpeg failed or RGB frame count disagrees with {count} PTS")
    return np.array(stats).T


def percentiles(values):
    levels = [0, 5, 10, 25, 50, 75, 90, 95, 99, 100]
    return {f"p{k}": round(float(v), 6) for k, v in zip(levels, np.percentile(values, levels))}


def longest(low, pts, tick):
    # A run of N low differences spans N presentation intervals, not N+1.
    edges = np.flatnonzero(np.diff(np.r_[False, low, False]))
    if not len(edges):
        return dict(pairs=0, seconds=0, start_s=None, end_s=None)
    a, b = max(edges.reshape(-1, 2), key=lambda ab: pts[ab[1]] - pts[ab[0]])
    return dict(pairs=int(b - a), seconds=round(float((pts[b] - pts[a]) * tick), 6),
                start_s=round(float(pts[a] * tick), 6), end_s=round(float(pts[b] * tick), 6))


def analyze(args):
    if args.mp4.as_posix().startswith("//"):
        raise ValueError("Expected a local path, not a network share")
    source = args.mp4.resolve(strict=True)
    if not source.is_file():
        raise ValueError("Expected a local MP4 file")
    stream, origin, first, pts, tick = probe(source, args.start, args.end)
    w, h = stream["width"], stream["height"]
    scale = 384 / max(w, h)
    w, h = max(1, round(w * scale)), max(1, round(h * scale))
    mae, area, shift = differences(source, first, len(pts), w, h, args.pixel_delta)
    times = pts * float(tick)
    dt = np.diff(pts)
    low = mae < args.low
    jump = (area >= args.area) & (shift >= args.shift)
    candidates = np.flatnonzero(jump)
    top = candidates[np.argsort(-shift[candidates])[:5]]

    def event(i):
        return dict(frame=int(first + i + 1), time_s=round(float(times[i + 1]), 6),
                    pts=int(pts[i + 1]) + origin, delta_ticks=int(dt[i]),
                    mae=round(float(mae[i]), 6), changed_pct=round(float(area[i]), 6),
                    mean_shift=round(float(shift[i]), 6), low=bool(low[i]), jump=bool(jump[i]))

    report = {
        "input": args.mp4.as_posix(),
        "window": {"start_s": args.start, "end_exclusive_s": args.end,
                   "first_frame": first, "frames": len(pts), "pairs": len(dt),
                   "first_s": round(float(times[0]), 6), "last_s": round(float(times[-1]), 6)},
        "timing": {
            "stream": stream, "video_origin_pts": origin,
            "interval_ms": percentiles(dt * (1000 * float(tick))),
            "equal_positive_steps": bool(dt[0] > 0 and np.all(dt == dt[0])),
            "duplicate_pts": int(np.sum(dt == 0)),
            "gaps_gt_1_5x_median": int(np.sum(dt > 1.5 * np.median(dt))),
        },
        "content": {
            "rgb24_size": [w, h], "mae_0_255": percentiles(mae),
            "identical_pairs": int(np.sum(mae == 0)),
            "low_mae_lt": args.low, "low_pairs": int(low.sum()),
            "low_pct": round(float(low.mean()) * 100, 4),
            "longest_low": longest(low, pts, tick),
            "pixel_mae_gte": args.pixel_delta, "changed_pct": percentiles(area),
            "jump_area_pct_gte": args.area, "jump_mean_shift_gte": args.shift,
            "jump_pairs": int(jump.sum()),
            "largest_jumps": [event(i) for i in top],
            "peak_mae": event(mae.argmax()),
        },
    }
    if args.details:
        report["pairs"] = [event(i) for i in range(len(dt))]
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    parser.add_argument("mp4", type=Path, help="local MP4 (first video stream)")
    parser.add_argument("--start", type=float, default=40, help="seconds from first video PTS")
    parser.add_argument("--end", type=float, default=57, help="exclusive end in seconds")
    parser.add_argument("--low", type=float, default=0.1, help="low if frame RGB MAE is below this")
    parser.add_argument("--pixel-delta", type=float, default=20, help="minimum changed pixel RGB MAE")
    parser.add_argument("--area", type=float, default=5, help="minimum changed percentage for a jump")
    parser.add_argument("--shift", type=float, default=2,
                        help="also require this absolute change in any channel average for a jump")
    parser.add_argument("--details", action="store_true",
                        help="include every pair, indexed by its later frame (zero-based)")
    args = parser.parse_args()
    if not 0 <= args.start < args.end < math.inf:
        parser.error("require finite 0 <= start < end")
    if not (0 < args.area <= 100 and 0 <= args.shift <= 255 and
            0 < args.pixel_delta <= 255 and 0 < args.low <= 255):
        parser.error("invalid area (0, 100], shift [0, 255], pixel-delta or low (0, 255]")
    try:
        print(json.dumps(analyze(args), indent=2, allow_nan=False))
    except (OSError, ValueError, OverflowError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
