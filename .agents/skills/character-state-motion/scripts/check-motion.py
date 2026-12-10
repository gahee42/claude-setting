"""Compare a moving or fixed region of equally sized frames using Pillow."""
import argparse
from pathlib import Path

from PIL import Image, ImageChops


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frames", nargs=2, type=Path)
    region = parser.add_mutually_exclusive_group(required=True)
    for flag in ("--region", "--outside-region"):
        region.add_argument(flag, type=int, nargs=4, metavar=("LEFT", "TOP", "RIGHT", "BOTTOM"))
    parser.add_argument("--expect-fixed", action="store_true",
                        help="Pass only when no visible pixel changed above the threshold.")
    parser.add_argument("--threshold", type=int, default=15,
                        help="Count pixels whose largest RGB channel change exceeds this value.")
    args = parser.parse_args()
    if not 0 <= args.threshold < 255:
        parser.error("threshold must be between 0 and 254")

    samples = []
    size = None
    left, top, right, bottom = args.region or args.outside_region
    for path in args.frames:
        with Image.open(path) as image:
            if size is not None and image.size != size:
                parser.error("frames must have the same dimensions")
            size = image.size
            if not (0 <= left < right <= image.width and 0 <= top < bottom <= image.height):
                parser.error("region must be inside both frames")
            sample = image.convert("RGBA")
            if args.outside_region:
                sample.paste((0, 0, 0, 0), (left, top, right, bottom))
            else:
                sample = sample.crop(args.region)
            samples.append(sample)

    # Evaluating on dark and light backgrounds detects opacity differences too.
    maxima = []
    for background in ("#000000", "#ffffff"):
        images = [Image.alpha_composite(Image.new("RGBA", s.size, background), s).convert("RGB")
                  for s in samples]
        red, green, blue = ImageChops.difference(*images).split()
        maxima.append(ImageChops.lighter(ImageChops.lighter(red, green), blue))
    histogram = ImageChops.lighter(*maxima).histogram()
    changed = sum(histogram[args.threshold + 1:])
    total = sum(histogram)
    if args.outside_region:
        total -= (right - left) * (bottom - top)
    print(f"{changed} of {total} pixels changed in the checked region")
    return int(bool(changed) == args.expect_fixed)


if __name__ == "__main__":
    raise SystemExit(main())
