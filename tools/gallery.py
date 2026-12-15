"""Build 90-second README loops and full-resolution stills with FFmpeg and Pillow."""

import argparse
import subprocess
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageSequence

SECONDS = (6, 15, 23, 31, 39, 45, 51, 57, 66, 74, 81, 89)
DEFAULT_OUT = Path(__file__).resolve().parents[1] / "docs" / "gallery"


def render(source, *options, seek=None):
    command = ["ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "file"]
    if seek is not None:
        command.extend(["-ss", str(seek)])
    return subprocess.check_output([
        *command, "-i", source, "-map", "0:v:0", "-an", "-map_metadata", "-1",
        *options, "pipe:1",
    ])


def save_loop(source, target):
    # Round input timestamps up so the very first frame survives downsampling.
    for edge in (296, 280, 256, 224):
        filters = (
            f"fps=4:round=up,scale={edge}:{edge}:force_original_aspect_ratio=decrease:"
            "flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse=dither=none"
        )
        data = render(source, "-vf", filters, "-loop", "0", "-f", "gif")
        if len(data) < 10_000_000:
            break
    if len(data) >= 18_000_000:
        raise ValueError(f"{target.name} exceeds the GIF size limit")
    with Image.open(BytesIO(data)) as gif:
        if gif.info.get("loop") != 0:
            raise ValueError("Expected an infinite loop")
        delays = []
        for frame in ImageSequence.Iterator(gif):
            frame.load()
            delays.append(frame.info["duration"])
        if delays != [250] * 360:
            raise ValueError(f"Expected a 90-second source, got {sum(delays)} ms")
        target.write_bytes(data)
        print(target.name, gif.size, len(delays), "frames", sum(delays), "ms", len(data), "bytes")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--landscape", type=Path, required=True)
    parser.add_argument("--portrait", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for name, source in (("landscape", args.landscape), ("portrait", args.portrait)):
        source = source.resolve(strict=True)
        save_loop(source, args.out / f"{name}.gif")
        for index, second in enumerate(SECONDS, 1):
            data = render(source, "-frames:v", "1", "-c:v", "ppm", "-f", "image2pipe", seek=second)
            target = args.out / f"{name}-{index:02}.jpg"
            with Image.open(BytesIO(data)) as still:
                still.save(target, quality=95, subsampling=0, optimize=True)
                print(target.name, f"{second}s", still.size, target.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
