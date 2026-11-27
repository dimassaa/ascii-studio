"""Core types and the image -> character-cell pipeline."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .image import Image

# Ordered by ink coverage.  The detailed ramp is long on purpose: with error
# diffusion every extra level buys real detail.
CHARSETS = {
    "classic": " .:-=+*#%@",
    "detailed": " .'`^\",:;Il!i~+_-?][}{1)(|\\/tfjrxnuvczXYUJCLQ0OZmwqpdbkhao*#MW&8%B@$",
    "blocks": " ░▒▓█",
}


@dataclass(frozen=True)
class Cell:
    char: str
    fg: tuple[int, int, int] | None = None
    bg: tuple[int, int, int] | None = None


@dataclass
class Frame:
    width: int
    height: int
    rows: list[list[Cell]] = field(default_factory=list)

    def text(self) -> str:
        """Plain-text rendering; trailing spaces are insignificant."""
        return "\n".join("".join(c.char for c in row).rstrip() for row in self.rows)


def luma(r: int, g: int, b: int) -> float:
    """Rec. 709 luma on gamma-encoded values (0..1)."""
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    k = (len(ordered) - 1) * max(0.0, min(100.0, pct)) / 100.0
    lo = int(math.floor(k))
    hi = min(len(ordered) - 1, lo + 1)
    frac = k - lo
    return ordered[lo] * (1 - frac) + ordered[hi] * frac


def dither(values: list[list[float]], levels: int, serpentine: bool = True) -> list[list[int]]:
    """Floyd-Steinberg quantisation to ``levels`` steps (0..levels)."""
    h = len(values)
    w = len(values[0]) if h else 0
    work = [row[:] for row in values]
    out = [[0] * w for _ in range(h)]
    for y in range(h):
        rev = serpentine and (y % 2 == 1)
        xs = range(w - 1, -1, -1) if rev else range(w)
        for x in xs:
            v = work[y][x]
            q = int(round(v * levels))
            q = max(0, min(levels, q))
            out[y][x] = q
            err = v - q / levels
            step = -1 if rev else 1
            if 0 <= x + step < w:
                work[y][x + step] += err * 7 / 16
            if y + 1 < h:
                if 0 <= x - step < w:
                    work[y + 1][x - step] += err * 3 / 16
                work[y + 1][x] += err * 5 / 16
                if 0 <= x + step < w:
                    work[y + 1][x + step] += err * 1 / 16
    return out


def _sobel_overlay(values: list[list[float]], threshold_pct: float = 82.0) -> tuple[list[list[str]], float]:
    h = len(values)
    w = len(values[0]) if h else 0
    mags = [[0.0] * w for _ in range(h)]
    dirs = [[0.0] * w for _ in range(h)]
    flat: list[float] = []
    for y in range(h):
        for x in range(w):
            gx = gy = 0.0
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    xx, yy = x + dx, y + dy
                    if 0 <= xx < w and 0 <= yy < h:
                        v = values[yy][xx]
                        gx += v * dx
                        gy += v * dy
            m = math.hypot(gx, gy)
            mags[y][x] = m
            dirs[y][x] = math.degrees(math.atan2(gy, gx))
            flat.append(m)
    threshold = max(0.10, percentile(flat, threshold_pct))
    chars = [[""] * w for _ in range(h)]
    for y in range(h):
        for x in range(w):
            if mags[y][x] < threshold:
                continue
            deg = (dirs[y][x] + 90.0) % 180.0
            if deg < 22.5 or deg >= 157.5:
                ch = "-"
            elif deg < 67.5:
                ch = "/"
            elif deg < 112.5:
                ch = "|"
            else:
                ch = "\\"
            chars[y][x] = ch
    return chars, threshold


def render_image(
    image: Image,
    width: int = 100,
    *,
    height: int | None = None,
    aspect: float = 0.5,
    charset: str = "detailed",
    half: bool = False,
    color: bool = True,
    do_dither: bool = True,
    edges: bool = False,
    autolevel: bool = True,
    gamma: float = 1.0,
    invert: bool = False,
    background: tuple[int, int, int] = (0, 0, 0),
) -> Frame:
    """Sample ``image`` into a character grid.

    ``aspect`` is the terminal cell width/height ratio (0.5 = glyphs twice as
    tall as wide).  In ``half`` mode each cell samples two vertical sub-pixels
    and uses U+2580 (upper half block) so vertical resolution doubles.
    """
    if width < 1:
        raise ValueError("width must be >= 1")
    if charset not in CHARSETS:
        raise ValueError(f"unknown charset {charset!r}")
    ramp = CHARSETS[charset]
    if height is None:
        height = max(1, int(round(width * (image.height / image.width) * aspect)))
    height = max(1, height)
    sub = 2 if half else 1

    # Sample a grid of (height*sub) x width cells.
    samples: list[list[tuple[int, int, int, int]]] = []
    values: list[list[float]] = []
    for sy in range(height * sub):
        row_colors = []
        row_values = []
        y0 = image.height * sy / (height * sub)
        y1 = image.height * (sy + 1) / (height * sub)
        for x in range(width):
            x0 = image.width * x / width
            x1 = image.width * (x + 1) / width
            r, g, b, a = image.area_average(x0, y0, x1, y1, background)
            row_colors.append((r, g, b, a))
            row_values.append(luma(r, g, b))
        samples.append(row_colors)
        values.append(row_values)

    flat = [v for row in values for v in row]
    if autolevel and flat:
        lo = percentile(flat, 1.0)
        hi = percentile(flat, 99.0)
        span = hi - lo
        if span < 1e-6:
            values = [[0.5 for _ in row] for row in values]
        else:
            values = [[max(0.0, min(1.0, (v - lo) / span)) for v in row] for row in values]
    if gamma != 1.0:
        g = max(0.05, gamma)
        values = [[max(0.0, min(1.0, v)) ** g for v in row] for row in values]
    if invert:
        values = [[1.0 - v for v in row] for row in values]

    levels = len(ramp) - 1
    if do_dither:
        idx = dither(values, levels)
    else:
        idx = [[max(0, min(levels, int(round(v * levels)))) for v in row] for row in values]

    edge_chars: list[list[str]] = []
    if edges and not half:
        edge_chars, _ = _sobel_overlay(values)

    rows: list[list[Cell]] = []
    for y in range(height):
        cells: list[Cell] = []
        for x in range(width):
            if half:
                top = samples[y * 2][x]
                bot = samples[y * 2 + 1][x]
                top_visible = top[3] >= 8
                bot_visible = bot[3] >= 8
                if not top_visible and not bot_visible:
                    cells.append(Cell(" "))
                    continue
                if not color:
                    # Two thresholds per cell -> four glyphs, 2x vertical detail.
                    top_on = idx[y * 2][x] >= (levels + 1) / 2
                    bot_on = idx[y * 2 + 1][x] >= (levels + 1) / 2
                    ch = {(False, False): " ", (True, False): "▀",
                          (False, True): "▄", (True, True): "█"}[(top_on, bot_on)]
                    cells.append(Cell(ch))
                elif top_visible and bot_visible:
                    cells.append(Cell("▀", fg=top[:3], bg=bot[:3]))
                elif top_visible:
                    cells.append(Cell("▀", fg=top[:3]))
                else:
                    cells.append(Cell("▄", fg=bot[:3]))
                continue
            ch = ramp[idx[y][x]]
            if edge_chars and edge_chars[y][x]:
                ch = edge_chars[y][x]
            r, g, b, a = samples[y][x]
            if a < 8:
                cells.append(Cell(" "))
            else:
                cells.append(Cell(ch, fg=(r, g, b) if color else None))
        rows.append(cells)
    return Frame(width, height, rows)


# Braille cells are a 2x4 dot matrix; dots are roughly square, so the 2:4 cell
# matches the 1:2 terminal cell aspect.  This yields 8x more samples per cell
# than a single character and is a much better monochrome photo mode.
_BRAILLE_BITS = (
    (0x01, 0x08),
    (0x02, 0x10),
    (0x04, 0x20),
    (0x40, 0x80),
)


def render_braille(
    image: Image,
    width: int = 100,
    *,
    height: int | None = None,
    aspect: float = 0.5,
    color: bool = True,
    do_dither: bool = True,
    autolevel: bool = True,
    gamma: float = 1.0,
    invert: bool = False,
    background: tuple[int, int, int] = (0, 0, 0),
) -> Frame:
    """Render using Unicode braille patterns (U+2800..U+28FF).

    Each character is a 2x4 dot matrix; dots are thresholded with the same
    Floyd-Steinberg diffusion used for character ramps.  Not ASCII, but the
    best-looking monochrome mode in a monospaced terminal.
    """
    if width < 1:
        raise ValueError("width must be >= 1")
    if height is None:
        height = max(1, int(round(width * (image.height / image.width) * aspect)))
    height = max(1, height)
    gw, gh = width * 2, height * 4
    colors: list[list[tuple[int, int, int]]] = []
    values: list[list[float]] = []
    alphas: list[list[int]] = []
    for gy in range(gh):
        y0 = image.height * gy / gh
        y1 = image.height * (gy + 1) / gh
        crow: list[tuple[int, int, int]] = []
        vrow: list[float] = []
        arow: list[int] = []
        for gx in range(gw):
            x0 = image.width * gx / gw
            x1 = image.width * (gx + 1) / gw
            r, g, b, a = image.area_average(x0, y0, x1, y1, background)
            crow.append((r, g, b))
            vrow.append(luma(r, g, b))
            arow.append(a)
        colors.append(crow)
        values.append(vrow)
        alphas.append(arow)

    flat = [v for row in values for v in row]
    if autolevel and flat:
        lo, hi = percentile(flat, 1.0), percentile(flat, 99.0)
        if hi - lo < 1e-6:
            values = [[0.5] * gw for _ in range(gh)]
        else:
            values = [[max(0.0, min(1.0, (v - lo) / (hi - lo))) for v in row] for row in values]
    if gamma != 1.0:
        g = max(0.05, gamma)
        values = [[max(0.0, min(1.0, v)) ** g for v in row] for row in values]
    if invert:
        values = [[1.0 - v for v in row] for row in values]

    bits = dither(values, 1) if do_dither else [
        [1 if v >= 0.5 else 0 for v in row] for row in values
    ]
    rows: list[list[Cell]] = []
    for y in range(height):
        row: list[Cell] = []
        for x in range(width):
            pattern = 0
            acc_r = acc_g = acc_b = 0
            visible = 0
            for dy in range(4):
                for dx in range(2):
                    gy, gx = y * 4 + dy, x * 2 + dx
                    if alphas[gy][gx] >= 8 and bits[gy][gx]:
                        pattern |= _BRAILLE_BITS[dy][dx]
                    if alphas[gy][gx] >= 8:
                        r, g, b = colors[gy][gx]
                        acc_r += r
                        acc_g += g
                        acc_b += b
                        visible += 1
            ch = chr(0x2800 + pattern)
            if pattern == 0:
                row.append(Cell(" "))
            else:
                fg = (acc_r // visible, acc_g // visible, acc_b // visible) if color and visible else None
                row.append(Cell(ch, fg=fg))
        rows.append(row)
    return Frame(width, height, rows)
