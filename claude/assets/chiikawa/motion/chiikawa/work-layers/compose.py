"""Compose Chiikawa's original hand and weed over a motionless plate."""
import argparse
from math import cos, pi, sin
from pathlib import Path

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parent
FRAME, COUNT, COLS = 192, 20, 12
SIZE = (FRAME, FRAME)
SHOULDER = (36.5, 120.0)

def load(name):
    with Image.open(ROOT / name) as src:
        if src.size != SIZE:
            raise ValueError(f"{name} must be {FRAME}×{FRAME} px")
        return src.convert("RGBA")

def render():
    body, grip = load("body.png"), load("grip.png")
    out = Image.new("RGBA", (FRAME * COLS, FRAME * ((COUNT + COLS - 1) // COLS)))
    poses = set()
    x, y = SHOULDER
    for i in range(COUNT):
        phase = 2 * pi * i / COUNT
        angle = .145 * sin(phase - .35) - .025 * sin(2 * phase)
        c, s = cos(angle), sin(angle)
        arm = grip.transform(
            SIZE, Image.Transform.AFFINE,
            (c, s, x * (1 - c) - y * s, -s, c, y * (1 - c) + x * s),
            Image.Resampling.BICUBIC,
        )
        if arm.getpixel((37, 122))[3] < 230:
            raise ValueError(f"Frame {i + 1} lost overlap with the shoulder")
        f = body.copy()
        f.alpha_composite(arm)
        # Nothing on the face, right hand or feet follows the pull.
        for box in ((0, 0, FRAME, 113), (90, 113, FRAME, FRAME), (67, 155, FRAME, FRAME)):
            diff = ImageChops.difference(body.crop(box), f.crop(box))
            if diff.getbbox(alpha_only=False):
                raise ValueError(f"Frame {i + 1} changes artwork outside the cutout")
        poses.add(f.resize((64, 64), Image.Resampling.LANCZOS).tobytes())
        out.paste(f, (i % COLS * FRAME, i // COLS * FRAME))
    if len(poses) < 14:
        raise ValueError("Weed motion is not distinct enough at 64px")
    return out

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    atlas = render()
    target = ROOT.parent / "work.png"
    if args.check:
        with Image.open(target) as old:
            if old.size != atlas.size or old.convert("RGBA").tobytes() != atlas.tobytes():
                raise SystemExit("work.png differs from source layers")
        print("20 frames: solid shoulder, fixed face and body, visible weed pull")
    else:
        atlas.save(target, optimize=True)
