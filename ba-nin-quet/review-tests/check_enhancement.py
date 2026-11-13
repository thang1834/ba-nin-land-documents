"""Measure the fictional colour sheet before/after Bá Nin Quét processing. No OCR or private inputs."""
from pathlib import Path
from statistics import mean
import argparse
import json

from PIL import Image


def sample(image, center):
    x, y = center
    pixels = [image.getpixel((u, v)) for u in range(x - 3, x + 4) for v in range(y - 3, y + 4)]
    return tuple(mean(channel) for channel in zip(*pixels))


def luminance(rgb):
    return sum(channel * weight for channel, weight in zip(rgb, (.2126, .7152, .0722)))


def measures(path):
    with Image.open(path) as original:
        im = original.convert("RGB")
    if im.size != (1000, 720):
        raise ValueError(f"Unexpected dimensions {im.size}; enhancement must preserve the raster geometry")
    paper = [luminance(sample(im, (x, 400))) for x in (180, 770)]
    ink = [luminance(sample(im, (x, 415))) for x in (180, 770)]
    pink = sample(im, (180, 540))
    red = sample(im, (350, 540))
    blue = sample(im, (530, 540))
    return {
        "ink_contrast": [round(bg - fg, 2) for bg, fg in zip(paper, ink)],
        "paper_brightness": [round(v, 2) for v in paper],
        "uneven_light": round(abs(paper[1] - paper[0]), 2),
        "pink_r_minus_g": round(pink[0] - pink[1], 2),
        "red_r_minus_g": round(red[0] - red[1], 2),
        "blue_b_minus_r": round(blue[2] - blue[0], 2),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("result", nargs="?", type=Path)
    args = parser.parse_args()
    source = Path(__file__).parent / "Fixtures" / "enhance-colour-sheet.jpg"
    before = measures(source)
    print("source", json.dumps(before))
    if not args.result:
        return
    after = measures(args.result)
    print("enhanced", json.dumps(after))
    checks = {
        "text gains contrast in shadow and light": all(a - b >= 4 for a, b in zip(after["ink_contrast"], before["ink_contrast"])),
        "shadowed paper is at least as bright": after["paper_brightness"][0] >= before["paper_brightness"][0],
        "uneven light is not made worse": after["uneven_light"] <= before["uneven_light"] + 2,
        "pink, red and blue stay distinguishable": all(after[key] >= 0.65 * before[key]
            for key in ("pink_r_minus_g", "red_r_minus_g", "blue_b_minus_r")),
    }
    for label, passed in checks.items():
        print("PASS" if passed else "FAIL", label)
    if not all(checks.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
