"""Bake Shisa's independently composited layers into the side-panel atlas."""
import argparse
import json
from pathlib import Path

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parent
FRAME, COUNT, COLS = 192, 24, 12
SIZE = (FRAME, FRAME)
MOVING = ("steam.png", "stir.png", "paw.png")

def load(name):
    with Image.open(ROOT / name) as source:
        return source.convert("RGBA")

def render():
    placements = json.loads((ROOT / "placements.json").read_text())
    body, pot = load("body.png"), load("pot-front.png")
    if body.size != SIZE or pot.size != SIZE:
        raise ValueError("The fixed layers must match the frame dimensions")
    layers = {name: load(name) for name in MOVING}
    for name, layer in layers.items():
        x, y, w, h = placements[name]
        if min(x, y) < 0 or min(w, h) <= 0 or x + w > FRAME or y + h > FRAME:
            raise ValueError(f"{name} lies outside the sprite canvas")
        if layer.size != (COLS * w, COUNT // COLS * h):
            raise ValueError(f"{name} has invalid atlas dimensions")
    out = Image.new("RGBA", (COLS * FRAME, COUNT // COLS * FRAME))
    visible = set()
    fixed_face = None
    for i in range(COUNT):
        row, col = divmod(i, COLS)
        frame = Image.new("RGBA", SIZE)
        for name in MOVING:
            if name == "stir.png":
                frame.alpha_composite(body)
            x, y, w, h = placements[name]
            sx, sy = col * w, row * h
            frame.alpha_composite(layers[name].crop((sx, sy, sx + w, sy + h)), (x, y))
        frame.alpha_composite(pot)
        icon = frame.resize((64, 64), Image.Resampling.LANCZOS)
        face = icon.crop((0, 0, 64, 36))
        if fixed_face and ImageChops.difference(fixed_face, face).getbbox(alpha_only=False):
            raise ValueError(f"Frame {i + 1} moved the hat or face")
        fixed_face = face
        visible.add(icon.tobytes())
        out.paste(frame, (col * FRAME, row * FRAME))
    if len(visible) != COUNT:
        raise ValueError("The 64px preview has duplicate frames")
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
        print("24 frames verified at 64px; fixed face and hat")
    else:
        atlas.save(target, optimize=True)
