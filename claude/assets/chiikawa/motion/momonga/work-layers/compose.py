"""Rebuild the Momonga work atlas from its original-art layers."""
import argparse
from math import cos, pi, sin
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

ROOT = Path(__file__).resolve().parent
FRAME, COUNT, COLS = 192, 32, 12
PIVOT = (47, 126)
# The outline is entirely inside the original white arm/face silhouette.
CUTOUT = [
    (47, 121), (48, 113), (48, 109), (50, 107), (54, 106),
    (59, 107), (65, 103), (66, 94), (68, 91), (70, 89), (74, 88),
    (74, 92), (75, 89), (76, 89), (79, 90), (80, 93), (82, 92),
    (85, 88), (87, 91), (84, 96), (84, 104), (80, 108), (75, 112),
    (67, 115), (62, 117), (63, 122), (65, 125), (62, 130),
    (58, 130), (55, 129), (52, 129), (48, 129), (45, 129), (45, 126)
]


def layers():
    with Image.open(ROOT / "still.png") as raw:
        source = raw.convert("RGBA")
    mask = Image.new("L", source.size)
    ImageDraw.Draw(mask).polygon(CUTOUT, fill=255)
    grip = source.copy()
    grip.putalpha(ImageChops.multiply(grip.getchannel("A"), mask))
    base = source.copy()
    white = (*source.getpixel((67, 116))[:3], 255)
    # The original spoon and paw are enclosed by white fur. Leave the body,
    # plate, face marks and silhouette outside the cutout completely untouched.
    base.paste(white, (0, 0, FRAME, FRAME), mask)
    return source, base, grip, mask


def render():
    source, base, grip, mask = layers()
    frames = []
    x, y = PIVOT
    for tick in range(COUNT):
        t = 2 * pi * tick / COUNT
        a = .082 * sin(t) + .009 * sin(2*t)
        c, s = cos(a), sin(a)
        arm = grip.transform(
            grip.size, Image.Transform.AFFINE,
            (c, s, x*(1-c)-y*s, -s, c, y*(1-c)+x*s),
            Image.Resampling.BICUBIC,
        )
        if arm.getpixel((47, 126))[3] < 220:
            raise ValueError(f"Frame {tick} lost overlap at the original wrist")
        frames.append(Image.alpha_composite(base, arm))
    if frames[0].tobytes() != source.tobytes():
        raise ValueError("The neutral pose no longer matches the original")
    static_masks = [(0, 0, FRAME, 82), (0, 137, FRAME, FRAME),
                    (93, 0, FRAME, FRAME), (0, 0, 44, FRAME),
                    (67, 120, FRAME, FRAME)]
    for i, frame in enumerate(frames):
        diff = ImageChops.difference(frame, source)
        if any(diff.crop(box).getbbox(alpha_only=False) for box in static_masks):
            raise ValueError(f"Frame {i} changed a fixed region")
    if len({f.resize((64,64), Image.Resampling.LANCZOS).tobytes() for f in frames}) < 16:
        raise ValueError("Motion is not visible at 64px")
    atlas = Image.new("RGBA", (FRAME*COLS, FRAME*((COUNT+COLS-1)//COLS)))
    for i, frame in enumerate(frames):
        atlas.paste(frame, (i%COLS*FRAME, i//COLS*FRAME))
    return atlas, frames


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--output", type=Path, default=ROOT.parent / "work.png")
    args = parser.parse_args()
    atlas, _ = render()
    if args.check:
        with Image.open(args.output) as existing:
            if existing.convert("RGBA").tobytes() != atlas.tobytes() or existing.size != atlas.size:
                raise SystemExit("work.png does not match the composited layers")
        print("32 frames verified: original neutral pose, fixed face and plate, connected wrist")
    else:
        atlas.save(args.output, optimize=True)
