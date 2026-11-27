"""Dev aid: rasterise a Frame with Pillow so the art can be eyeballed.

Not part of the core (which is stdlib-only).  Usage:
    python3 tools/preview.py donut out/p.png --width 100
    python3 tools/preview.py mandel out/p.png --width 100
    python3 tools/preview.py image out/landscape.png out/p.png --width 90
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image as PILImage, ImageDraw, ImageFont  # noqa: E402

from ascii_studio.cli import load_image_file  # noqa: E402
from ascii_studio.render import render_image  # noqa: E402
from ascii_studio.scenes import render_donut, render_mandel  # noqa: E402

FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"


def rasterise(frame, path, font_size=14, bg=(7, 9, 15), padding=10):
    font = ImageFont.truetype(FONT_PATH, font_size)
    cw = int(round(font.getlength("M")))
    ch = int(round(font_size * 1.15))
    img = PILImage.new("RGB", (frame.width * cw + padding * 2,
                              frame.height * ch + padding * 2), bg)
    draw = ImageDraw.Draw(img)
    for y, row in enumerate(frame.rows):
        for x, cell in enumerate(row):
            px, py = padding + x * cw, padding + y * ch
            if cell.bg is not None:
                draw.rectangle((px, py, px + cw, py + ch), fill=cell.bg)
            if cell.char != " ":
                draw.text((px, py), cell.char, font=font,
                          fill=cell.fg or (210, 218, 232), anchor="lt")
    img.save(path)
    print(f"wrote {path} ({img.width}x{img.height})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scene", choices=["donut", "mandel", "image"])
    ap.add_argument("source", nargs="?")
    ap.add_argument("out")
    ap.add_argument("--width", type=int, default=100)
    ap.add_argument("--height", type=int, default=None)
    ap.add_argument("--t", type=float, default=0.6)
    ap.add_argument("--mono", action="store_true")
    ap.add_argument("--half", action="store_true")
    ap.add_argument("--charset", default="classic")
    ap.add_argument("--dither", choices=["fs", "none"], default="fs")
    ap.add_argument("--edges", action="store_true")
    ap.add_argument("--no-autolevel", action="store_true")
    ap.add_argument("--invert", action="store_true")
    ap.add_argument("--gg", type=float, default=1.0)
    args = ap.parse_args()
    color = not args.mono
    if args.scene == "donut":
        frame = render_donut(args.width, args.height, t=args.t, color=color, charset=args.charset)
    elif args.scene == "mandel":
        frame = render_mandel(args.width, args.height, center=(0.0, 0.0), zoom=2.1,
                              max_iter=220, color=color, charset=args.charset,
                              half=args.half)
    else:
        frame = render_image(load_image_file(args.source), args.width,
                             charset=args.charset, color=color, half=args.half,
                             gamma=args.gg, do_dither=args.dither == "fs",
                             edges=args.edges, autolevel=not args.no_autolevel,
                             invert=args.invert)
    assert args.out
    rasterise(frame, args.out)


if __name__ == "__main__":
    main()
