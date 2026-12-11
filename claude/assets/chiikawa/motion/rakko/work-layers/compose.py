"""Bake Rakko's original-art sword swing into the side-panel atlas."""
import argparse
from math import cos, sin
from pathlib import Path
from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parent
SIZE, COUNT, COLS = 192, 28, 12
CANVAS = (SIZE, SIZE)
ATLAS = (SIZE * COLS, SIZE * ((COUNT + COLS - 1) // COLS))
PIVOT = (34, 134)
ANGLES = (
    0, -.012, -.047, -.11, -.18, -.21, -.155, .11, .46, .57, .59, .56, .53, .49,
    .43, .35, .254, .16, .083, .028, -.007, -.014, -.016, -.013, -.008, -.004, 0, 0,
)
CAPE_BOX = (143, 110, 192, 192)
CW, CH = (CAPE_BOX[2] - CAPE_BOX[0], CAPE_BOX[3] - CAPE_BOX[1])

def load(name, size):
    with Image.open(ROOT / name) as source:
        if source.size != size:
            raise ValueError(f"{name} must be {size}")
        return source.convert("RGBA")

def render():
    body, sword = (load(name, CANVAS) for name in ("body.png", "sword-and-paw.png"))
    cape = load("cape.png", (CW * COLS, CH * (ATLAS[1] // SIZE)))
    seam = load("cape-mask.png", (CW, CH)).getchannel("A")
    out = Image.new("RGBA", ATLAS)
    x, y = PIVOT
    icons = set()
    foreface = body.crop((0, 0, SIZE, 74))
    for i, angle in enumerate(ANGLES):
        row, col = divmod(i, COLS)
        sx, sy = (col * CW, row * CH)
        cloth = cape.crop((sx, sy, sx + CW, sy + CH))
        frame = body.copy()
        # Replace rather than overlay: some original cape poses expose transparency.
        frame.paste(Image.composite(cloth, body.crop(CAPE_BOX), seam), CAPE_BOX[:2])
        c, s = cos(angle), sin(angle)
        hand = sword.transform(
            CANVAS, Image.Transform.AFFINE,
            (c, s, x * (1 - c) - y * s, -s, c, y * (1 - c) + x * s),
            Image.Resampling.BICUBIC,
        )
        if hand.getpixel(PIVOT)[3] < 224:
            raise ValueError(f"Frame {i + 1} lost the overlap at the sleeve")
        frame.alpha_composite(hand)
        if ImageChops.difference(frame.crop((0, 0, SIZE, 74)), foreface).getbbox(alpha_only=False):
            raise ValueError(f"Frame {i + 1} moved the fixed face")
        icons.add(frame.resize((64, 64), Image.Resampling.LANCZOS).tobytes())
        out.paste(frame, (col * SIZE, row * SIZE))
    if len(icons) < COUNT // 2:
        raise ValueError("The held sword does not visibly swing at 64 px")
    return out

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    generated = render()
    target = ROOT.parent / "work.png"
    if args.check:
        with Image.open(target) as existing:
            if generated.size != existing.size or generated.tobytes() != existing.convert("RGBA").tobytes():
                raise SystemExit("work.png does not match the source layers")
        print("28 frames verified: fixed face, sleeve overlap and visible motion at 64 px")
    else:
        generated.save(target, optimize=True)
