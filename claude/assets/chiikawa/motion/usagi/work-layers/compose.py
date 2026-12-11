"""Bake Usagi's original-pixel strumming paw over a stationary ukulele."""
import argparse
from math import cos, sin, pi
from pathlib import Path

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parent
SIZE = (192, 192)
COUNT, COLS = 25, 12
PIVOT = (58, 137.2)
# Two strums and return to the same held pose, matching the original loop.
ANGLES = (0, 0, 3, 8, 12, 7, -2, -8, -10, -5, -1, 0, 1,
          4, 9, 12, 7, -3, -9, -7, -1, 0, 0, 0, 0)


def load(name):
    with Image.open(ROOT / name) as source:
        if source.size != SIZE:
            raise ValueError(f"Unexpected dimensions for {name}")
        return source.convert("RGBA")


def render():
    base, paw, shoulder = (load(name) for name in ("body.png", "paw.png", "shoulder.png"))
    if len(ANGLES) != COUNT:
        raise ValueError("Frame count no longer matches the panel metadata")
    out = Image.new("RGBA", (COLS * SIZE[0], 3 * SIZE[1]))
    visible = set()
    px, py = PIVOT
    for i, degrees in enumerate(ANGLES):
        theta = degrees * pi / 180
        c, s = cos(theta), sin(theta)
        moving = paw.transform(
            SIZE, Image.Transform.AFFINE,
            (c, s, px * (1 - c) - py * s, -s, c, py * (1 - c) + px * s),
            Image.Resampling.BICUBIC,
        )
        if moving.getpixel((59, 135))[3] < 200 or shoulder.getpixel((59, 135))[3] < 200:
            raise ValueError(f"Strumming paw lost its shoulder overlap in frame {i + 1}")
        sprite = base.copy()
        sprite.alpha_composite(moving)
        sprite.alpha_composite(shoulder)
        for fixed in ((0, 0, 192, 124), (72, 128, 156, 173)):
            if ImageChops.difference(base.crop(fixed), sprite.crop(fixed)).getbbox(alpha_only=False):
                raise ValueError(f"Face or instrument moved in frame {i + 1}")
        visible.add(sprite.resize((64, 64), Image.Resampling.LANCZOS).tobytes())
        out.paste(sprite, (i % COLS * SIZE[0], i // COLS * SIZE[1]))
    if len(visible) < 8:
        raise ValueError("The paw is not visibly moving at 64 px")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    generated = render()
    target = ROOT.parent / "work.png"
    if args.check:
        with Image.open(target) as current:
            if generated.tobytes() != current.convert("RGBA").tobytes():
                raise SystemExit("work.png does not match its layers")
        print("25 frames: fixed face/ukulele and overlapping shoulder")
    else:
        generated.save(target, optimize=True)
