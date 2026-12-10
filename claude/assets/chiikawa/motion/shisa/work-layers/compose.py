"""Bake the Shisa work layers into the atlas consumed by the side panel."""
import argparse
from pathlib import Path

from PIL import Image, ImageChops


ROOT = Path(__file__).resolve().parent
FRAME, COUNT, COLS = 192, 24, 12
LEFT, TOP = 20, 128


def render():
    with Image.open(ROOT / "body.png") as source:
        body = source.convert("RGBA")
    with Image.open(ROOT / "stir.png") as source:
        motion = source.convert("RGBA")
    width, height = motion.width // COLS, motion.height // (COUNT // COLS)
    assert body.size == (FRAME, FRAME)
    assert motion.size == (width * COLS, height * (COUNT // COLS))
    assert LEFT + width <= FRAME and TOP + height <= FRAME

    atlas = Image.new("RGBA", (COLS * FRAME, (COUNT // COLS) * FRAME))
    first = None
    for i in range(COUNT):
        row, col = divmod(i, COLS)
        x, y = col * width, row * height
        frame = body.copy()
        frame.alpha_composite(motion.crop((x, y, x + width, y + height)), (LEFT, TOP))
        if first is None:
            first = frame.copy()
        diff = ImageChops.difference(first, frame).getbbox(alpha_only=False)
        if i:
            assert diff and LEFT <= diff[0] < diff[2] <= LEFT + width
            assert TOP <= diff[1] < diff[3] <= TOP + height
        atlas.paste(frame, (col * FRAME, row * FRAME))
    return atlas


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify the existing atlas without writing it")
    args = parser.parse_args()
    target = ROOT.parent / "work.png"
    atlas = render()
    if args.check:
        with Image.open(target) as committed:
            if committed.size != atlas.size or committed.convert("RGBA").tobytes() != atlas.tobytes():
                raise SystemExit("work.png does not match its layers")
        print("24 frames verified: only the stir layer moves")
    else:
        atlas.save(target, optimize=True)
