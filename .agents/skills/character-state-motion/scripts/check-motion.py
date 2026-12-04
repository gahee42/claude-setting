"""Compare the visible action region of two equally sized frames using Pillow."""
import argparse
from pathlib import Path

from PIL import Image, ImageChops


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frames", nargs=2, type=Path)
    parser.add_argument("--region", required=True, type=int, nargs=4,
                        metavar=("LEFT", "TOP", "RIGHT", "BOTTOM"))
    parser.add_argument("--threshold", type=int, default=15,
                        help="Count pixels whose largest RGB channel change exceeds this value.")
    args = parser.parse_args()
    if not 0 <= args.threshold < 255:
        parser.error("threshold must be between 0 and 254")

    samples = []
    size = None
    left, top, right, bottom = args.region
    for path in args.frames:
        with Image.open(path) as image:
            if size is not None and image.size != size:
                parser.error("frames must have the same dimensions")
            size = image.size
            if not (0 <= left < right <= image.width and 0 <= top < bottom <= image.height):
                parser.error("region must be inside both frames")
            crop = image.crop(args.region).convert("RGBA")
            canvas = Image.new("RGBA", crop.size, "#202a27")
            samples.append(Image.alpha_composite(canvas, crop).convert("RGB"))

    red, green, blue = ImageChops.difference(*samples).split()
    histogram = ImageChops.lighter(ImageChops.lighter(red, green), blue).histogram()
    changed = sum(histogram[args.threshold + 1:])
    print(f"{changed} of {sum(histogram)} pixels changed inside the action region")
    return 0 if changed else 1


if __name__ == "__main__":
    raise SystemExit(main())
