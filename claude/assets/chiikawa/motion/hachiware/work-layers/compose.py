"""Bake the Hachiware work pose from the exact original paws and prop pixels."""
import argparse
from math import cos, pi, sin
from pathlib import Path

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parent
FRAME = 246, 192
COUNT, COLS = 17, 12
NEAR_GRIP = 145.5, 114.4


def open_layer(name):
    with Image.open(ROOT / name) as source:
        if source.size != FRAME:
            raise ValueError(f"{name} must be 246×192")
        return source.convert("RGBA")


def frames():
    body, paws = (open_layer(name) for name in ("body.png", "grip.png"))
    fx, fy = NEAR_GRIP
    for i in range(COUNT):
        phase = 2 * pi * i / COUNT
        extension = (1 - cos(phase)) / 2
        angle = .027 * sin(phase) - .023 * extension
        c, s = cos(angle), sin(angle)
        dx, dy = fx - 5 * extension, fy + .9 * extension
        held = paws.transform(
            FRAME, Image.Transform.AFFINE,
            (c, s, fx - c * dx - s * dy, -s, c, fy + s * dx - c * dy),
            Image.Resampling.BICUBIC,
        )
        # Both paws are baked to the same rigid cutout; check the near shoulder and far wrist overlap.
        if any(held.getpixel(point)[3] < 175 or body.getpixel(point)[3] < 175
               for point in ((141, 113), (206, 93))):
            raise ValueError(f"Frame {i + 1}: grip disconnected")
        composed = body.copy()
        composed.alpha_composite(held)
        if ImageChops.difference(body.crop((0, 0, FRAME[0], 78)), composed.crop((0, 0, FRAME[0], 78))).getbbox(alpha_only=False):
            raise ValueError(f"Frame {i + 1}: fixed head changed")
        yield composed


def render():
    w, h = FRAME
    atlas = Image.new("RGBA", (COLS * w, ((COUNT + COLS - 1) // COLS) * h))
    visible = set()
    for i, frame in enumerate(frames()):
        atlas.paste(frame, (i % COLS * w, i // COLS * h))
        visible.add(frame.resize((82, 64), Image.Resampling.LANCZOS).tobytes())
    if len(visible) != COUNT:
        raise ValueError("The working pose must no longer jump between two holds")
    return atlas


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    target = ROOT.parent / "work.png"
    result = render()
    if args.check:
        with Image.open(target) as existing:
            if result.size != existing.size or result.tobytes() != existing.convert("RGBA").tobytes():
                raise SystemExit("work.png does not match its layers")
        print("17 source-size frames verified")
    else:
        result.save(target, optimize=True)
