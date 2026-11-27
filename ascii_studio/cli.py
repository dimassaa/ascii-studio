"""Command line interface for ASCII Studio."""

from __future__ import annotations

import argparse
import math
import os
import sys
import time
from pathlib import Path

from . import __version__
from .ansi import animation_to_html, frame_to_html, resolve_color_mode, to_ansi
from .image import Image
from .png import PNGError, decode_png, encode_png
from .render import CHARSETS, render_braille, render_image
from .scenes import make_landscape_image, render_donut, render_mandel


def load_image_file(path: str) -> Image:
    """Load a PNG with the built-in decoder; fall back to Pillow if present.

    PNG is the only format guaranteed to work.  The optional fallback keeps
    JPEG screenshots usable without turning Pillow into a hard dependency.
    """
    data = Path(path).read_bytes()
    try:
        return decode_png(data)
    except PNGError as png_error:
        try:
            from PIL import Image as PILImage  # type: ignore
        except ImportError:
            raise SystemExit(
                f"{path}: not a supported PNG ({png_error}). "
                "Install Pillow for JPEG/WebP input, or convert to PNG."
            ) from None
        with PILImage.open(path) as pil:
            rgba = pil.convert("RGBA")
            return Image(rgba.width, rgba.height, bytearray(rgba.tobytes()))


def _write(path: str, text: str) -> None:
    p = Path(path)
    if p.parent and str(p.parent) not in ("", "."):
        p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def _save_frame(frame, args, title: str) -> None:
    mode = resolve_color_mode(args.color)
    wrote = False
    if getattr(args, "out", None):
        _write(args.out, to_ansi(frame, mode) + "\n")
        print(f"wrote {args.out}  ({frame.width}x{frame.height} cells)")
        wrote = True
    if getattr(args, "html", None):
        _write(args.html, frame_to_html(frame, title, font_size=args.font_size))
        print(f"wrote {args.html}")
        wrote = True
    if not wrote:
        print(to_ansi(frame, mode))


def _animation_outputs(frames, args, title: str, prefix: str, fps: float) -> None:
    mode = resolve_color_mode(args.color)
    html_path = args.html or f"{prefix}.html"
    _write(html_path, animation_to_html(frames, title, fps=fps, font_size=args.font_size))
    print(f"wrote {html_path}  ({len(frames)} frames @ {fps:g} fps)")
    if args.out:
        base = Path(args.out)
        base.mkdir(parents=True, exist_ok=True)
        for i, frame in enumerate(frames):
            p = base / f"{Path(prefix).name}_{i:03d}.txt"
            p.write_text(to_ansi(frame, mode) + "\n", encoding="utf-8")
        print(f"wrote {len(frames)} text frames into {base}")


def _live(render, args) -> None:
    mode = resolve_color_mode(args.color)
    fps = max(1.0, args.fps)
    if not sys.stdout.isatty():
        raise SystemExit("--frames 0 (live animation) needs a terminal; "
                         "use --frames N to export instead")
    sys.stdout.write("\x1b[2J\x1b[?25l")
    sys.stdout.flush()
    i = 0
    try:
        while True:
            started = time.monotonic()
            frame = render(i)
            sys.stdout.write("\x1b[H" + to_ansi(frame, mode) + "\x1b[0m")
            sys.stdout.flush()
            i += 1
            delay = 1.0 / fps - (time.monotonic() - started)
            if delay > 0:
                time.sleep(delay)
    except KeyboardInterrupt:
        pass
    finally:
        sys.stdout.write("\x1b[?25h\n")
        sys.stdout.flush()


def _add_common(p: argparse.ArgumentParser) -> None:
    p.add_argument("-w", "--width", type=int, default=100, help="output width in characters")
    p.add_argument("--height", type=int, default=None, help="output height (default: from aspect)")
    p.add_argument("--charset", choices=sorted(CHARSETS), default="classic")
    p.add_argument("--color", choices=["auto", "true", "256", "16", "none"], default="auto",
                   help="ANSI colour mode; auto = truecolor on a TTY, plain text otherwise")
    p.add_argument("--mono", action="store_true", help="shortcut for --color none")
    p.add_argument("--font-size", type=int, default=12, help="HTML font size in px")


def _add_output(p: argparse.ArgumentParser) -> None:
    p.add_argument("--out", help="write text/ANSI to this path (or directory for animations)")
    p.add_argument("--html", help="write a standalone HTML preview to this path")


# --------------------------------------------------------------------------- #
# Commands
# --------------------------------------------------------------------------- #

def cmd_image(args: argparse.Namespace) -> int:
    if args.mono:
        args.color = "none"
    if args.braille and (args.half or args.edges):
        raise SystemExit("--braille cannot be combined with --half or --edges")
    image = load_image_file(args.path)
    if args.braille:
        frame = render_braille(
            image, args.width, height=args.height,
            aspect=args.aspect,
            color=args.color != "none",
            do_dither=args.dither == "fs",
            autolevel=not args.no_autolevel,
            gamma=args.gamma,
            invert=args.invert,
        )
    else:
        frame = render_image(
            image, args.width, height=args.height,
            aspect=args.aspect,
            charset=args.charset,
            half=args.half,
            color=args.color != "none",
            do_dither=args.dither == "fs",
            edges=args.edges,
            autolevel=not args.no_autolevel,
            gamma=args.gamma,
            invert=args.invert,
        )
    _save_frame(frame, args, f"ASCII Studio — {Path(args.path).name}")
    return 0


def cmd_donut(args: argparse.Namespace) -> int:
    if args.mono:
        args.color = "none"
    if args.frames == 0:
        _live(lambda i: render_donut(args.width, args.height, t=args.t + i * 0.06,
                                     color=args.color != "none", charset=args.charset,
                                     ss=args.ss), args)
        return 0
    if args.frames == 1:
        frame = render_donut(args.width, args.height, t=args.t, color=args.color != "none",
                             charset=args.charset, ss=args.ss)
        _save_frame(frame, args, "ASCII Studio — torus")
        return 0
    # One turn per loop makes exported animations seamless.
    step = 2.0 * math.pi / args.frames
    frames = [render_donut(args.width, args.height, t=args.t + i * step,
                           color=args.color != "none", charset=args.charset, ss=args.ss)
              for i in range(args.frames)]
    prefix = args.prefix or "out/donut"
    _animation_outputs(frames, args, "ASCII Studio — torus", prefix, args.fps)
    return 0


def _parse_center(text: str) -> tuple[float, float]:
    try:
        a, b = text.replace(" ", "").split(",")
        return float(a), float(b)
    except ValueError:
        raise SystemExit("--center must look like '-0.7436,0.1318'") from None


def cmd_mandel(args: argparse.Namespace) -> int:
    if args.mono:
        args.color = "none"
    center = _parse_center(args.center)
    auto_path = args.center == "0,0" and args.zoom == 2.1
    target = (-0.743643887037151, 0.13182590420533)
    total = max(1, args.frames - 1) if args.frames > 1 else max(1, int(args.fps * 12))

    def render(t: float) -> object:
        if auto_path:
            # Dive into the seahorse valley at a fixed centre.  Starting already
            # zoomed in avoids crossing the set's black interior, which would
            # make a "fly from the full set" path go blank in the middle.
            u = (t % total) / total if args.frames == 0 else min(1.0, t / total)
            e = u * u * (3.0 - 2.0 * u)
            cx, cy = target
            z = math.exp(math.log(0.6) + (math.log(0.02) - math.log(0.6)) * e)
            it = int(args.iter * (1.0 + 2.5 * e))
            phase = 0.15 * u
        else:
            # A fixed view keeps its centre and just keeps magnifying.
            cx, cy = center
            z = args.zoom * (0.90 ** t)
            it = int(args.iter * (1.0 + t * 0.25))
            phase = 0.07 * t
        return render_mandel(args.width, args.height, center=(cx, cy), zoom=z, max_iter=it,
                             color=args.color != "none", charset=args.charset,
                             half=args.half, phase=phase)

    if args.frames == 1:
        frame = render_mandel(args.width, args.height, center=center, zoom=args.zoom,
                              max_iter=args.iter, color=args.color != "none",
                              charset=args.charset, half=args.half, phase=0.0)
        _save_frame(frame, args, "ASCII Studio — Mandelbrot")
        return 0
    if args.frames == 0:
        _live(render, args)
        return 0
    frames = [render(i) for i in range(args.frames)]
    prefix = args.prefix or "out/mandel"
    _animation_outputs(frames, args, "ASCII Studio — Mandelbrot zoom", prefix, args.fps)
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    image = make_landscape_image(args.width, args.height)
    data = encode_png(image)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_bytes(data)
    print(f"wrote {args.out}  ({image.width}x{image.height}, {len(data)} bytes)")
    return 0


def cmd_test(args: argparse.Namespace) -> int:
    import unittest
    root = Path(__file__).resolve().parent.parent
    suite = unittest.defaultTestLoader.discover(str(root / "tests"))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="ascii-studio",
        description="Turn images and procedural scenes into ASCII / ANSI art.",
    )
    p.add_argument("--version", action="version", version=f"ascii-studio {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    pi = sub.add_parser("image", help="render a PNG (or, with Pillow, JPEG) as characters")
    pi.add_argument("path")
    _add_common(pi)
    _add_output(pi)
    pi.add_argument("--aspect", type=float, default=0.5,
                    help="terminal cell width/height ratio (default 0.5)")
    pi.add_argument("--half", action="store_true", help="upper-half-block mode: 2x vertical detail")
    pi.add_argument("--braille", action="store_true",
                    help="2x4 dot patterns (U+28xx): 8x detail, best for mono photos")
    pi.add_argument("--dither", choices=["fs", "none"], default="fs")
    pi.add_argument("--edges", action="store_true", help="overlay directional edge glyphs")
    pi.add_argument("--gamma", type=float, default=1.0)
    pi.add_argument("--invert", action="store_true")
    pi.add_argument("--no-autolevel", action="store_true")
    pi.set_defaults(func=cmd_image)

    pd = sub.add_parser("donut", help="raymarched rotating torus")
    _add_common(pd)
    _add_output(pd)
    pd.add_argument("--t", type=float, default=0.6, help="rotation/animation time")
    pd.add_argument("--ss", type=int, default=1, choices=[1, 2, 3], help="supersampling per axis")
    pd.add_argument("--frames", type=int, default=1, help="number of frames; 0 = live (TTY only)")
    pd.add_argument("--fps", type=float, default=12.0)
    pd.add_argument("--prefix", help="output prefix for animations (default out/donut)")
    pd.set_defaults(func=cmd_donut)

    pm = sub.add_parser("mandel", help="smooth-shaded Mandelbrot zoom")
    _add_common(pm)
    _add_output(pm)
    pm.add_argument("--center", default="0,0",
                    help="real,imag centre; animations default to the seahorse valley")
    pm.add_argument("--zoom", type=float, default=2.1, help="half-width of the view")
    pm.add_argument("--iter", type=int, default=220)
    pm.add_argument("--half", action="store_true")
    pm.add_argument("--frames", type=int, default=1)
    pm.add_argument("--fps", type=float, default=10.0)
    pm.add_argument("--prefix", help="output prefix for animations (default out/mandel)")
    pm.set_defaults(func=cmd_mandel)

    pdem = sub.add_parser("demo", help="generate the procedural demo PNG")
    pdem.add_argument("--width", type=int, default=320)
    pdem.add_argument("--height", type=int, default=180)
    pdem.add_argument("--out", default="out/landscape.png")
    pdem.set_defaults(func=cmd_demo)

    pt = sub.add_parser("test", help="run the test suite")
    pt.set_defaults(func=cmd_test)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (PNGError, OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
