"""Bake the approved Shisa work preview into the existing side-panel atlas."""
import argparse
from math import cos, pi, sin
from pathlib import Path

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parent
FRAME, COUNT, COLS = 192, 24, 12
SIZE = (FRAME, FRAME)
SHOULDER = (43.8, 149.2)

def load(name):
    with Image.open(ROOT / name) as source:
        if source.size != SIZE:
            raise ValueError(f"{name} must be {FRAME}×{FRAME}")
        return source.convert("RGBA")

def render():
    body, grip, rim = (load(name) for name in ("body.png", "stir.png", "pot-front.png"))
    out = Image.new("RGBA", (COLS * FRAME, COUNT // COLS * FRAME))
    visible = set()
    x, y = SHOULDER
    for i in range(COUNT):
        angle = .14 * sin(2 * pi * i / COUNT)
        c, s = cos(angle), sin(angle)
        # One source cutout preserves the original cuff, fingers and held spoon.
        arm = grip.transform(
            SIZE, Image.Transform.AFFINE,
            (c, s, x * (1 - c) - y * s, -s, c, y * (1 - c) + x * s),
            Image.Resampling.BICUBIC,
        )
        if arm.getpixel((44, 150))[3] <= 165:
            raise ValueError(f"Frame {i + 1} lost overlap at the shoulder")
        frame = body.copy()
        frame.alpha_composite(arm)
        frame.alpha_composite(rim)
        if ImageChops.difference(body.crop((0, 0, FRAME, 129)), frame.crop((0, 0, FRAME, 129))).getbbox(alpha_only=False):
            raise ValueError(f"Frame {i + 1} changed the protected face")
        visible.add(frame.resize((64, 64), Image.Resampling.LANCZOS).tobytes())
        out.paste(frame, (i % COLS * FRAME, i // COLS * FRAME))
    # A back-and-forth loop intentionally revisits poses.
    if len(visible) < COUNT // 2:
        raise ValueError("The original sleeve does not move enough at 64 px")
    return out

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    atlas = render()
    target = ROOT.parent / "work.png"
    if args.check:
        with Image.open(target) as existing:
            if existing.size != atlas.size or existing.convert("RGBA").tobytes() != atlas.tobytes():
                raise SystemExit("work.png does not match its layers")
        print("24 frames: fixed face, overlapping shoulder and visible sleeve motion")
    else:
        atlas.save(target, optimize=True)
