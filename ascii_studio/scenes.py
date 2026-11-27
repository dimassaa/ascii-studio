"""Procedural scenes: a raymarched torus, the Mandelbrot set, and a demo image."""

from __future__ import annotations

import math

from .image import Image
from .render import CHARSETS, Cell, Frame

TAU = 2.0 * math.pi


# --------------------------------------------------------------------------- #
# Torus: signed-distance raymarcher with a key light, soft shadow and rim light
# --------------------------------------------------------------------------- #

def _norm(x: float, y: float, z: float) -> tuple[float, float, float]:
    n = math.sqrt(x * x + y * y + z * z)
    if n < 1e-12:
        return (0.0, 0.0, 0.0)
    return (x / n, y / n, z / n)


def _sdf_torus(x: float, y: float, z: float, big_r: float = 1.0, small_r: float = 0.42) -> float:
    q = math.hypot(x, z) - big_r
    return math.hypot(q, y) - small_r


def _rotate(x: float, y: float, z: float, ay: float, ax: float) -> tuple[float, float, float]:
    """Rotate a point around Y then X (inverse object rotation)."""
    cy, sy = math.cos(ay), math.sin(ay)
    x, z = x * cy + z * sy, -x * sy + z * cy
    cx, sx = math.cos(ax), math.sin(ax)
    y, z = y * cx - z * sx, y * sx + z * cx
    return (x, y, z)


def _hash01(a: int, b: int) -> float:
    """Deterministic 2D hash in [0, 1); used for the star field."""
    n = (a * 374761393 + b * 668265263) & 0xFFFFFFFF
    n = (n ^ (n >> 13)) * 1274126177 & 0xFFFFFFFF
    n ^= n >> 16
    return n / 4294967296.0


def _donut_pixel(
    u: float, v: float, t: float, aspect: float, fov: float = 0.52
) -> tuple[tuple[int, int, int], float] | None:
    """Return (colour, luminance) for one ray, or None on a miss."""
    px, py, pz = 0.0, 1.15, 3.1
    tx, ty, tz = 0.0, 0.0, 0.0
    fx, fy, fz = _norm(tx - px, ty - py, tz - pz)
    rx, ry, rz = _norm(-fz, 0.0, fx)  # right = forward x up(0,1,0)
    ux, uy, uz = ry * fz - rz * fy, rz * fx - rx * fz, rx * fy - ry * fx
    sx = u * aspect * fov
    sy = v * fov
    dx, dy, dz = _norm(fx + rx * sx + ux * sy, fy + ry * sx + uy * sy, fz + rz * sx + uz * sy)

    # Ray/sphere bound (torus fits in radius 1.5).
    b = px * dx + py * dy + pz * dz
    c = px * px + py * py + pz * pz - 2.25
    disc = b * b - c
    if disc <= 0:
        return None
    root = math.sqrt(disc)
    t0, t1 = -b - root, -b + root
    if t1 <= 0:
        return None

    def sdf(x: float, y: float, z: float) -> float:
        qx, qy, qz = _rotate(x, y, z, t * 0.9, 0.78 + 0.16 * math.sin(t * 0.55))
        return _sdf_torus(qx, qy, qz)

    dist = max(t0, 0.0)
    hit = False
    for _ in range(110):
        x, y, z = px + dx * dist, py + dy * dist, pz + dz * dist
        d = sdf(x, y, z)
        if d < 0.0009:
            hit = True
            break
        dist += d * 0.9
        if dist > t1:
            break
    if not hit:
        return None
    hx, hy, hz = px + dx * dist, py + dy * dist, pz + dz * dist

    eps = 0.0015
    nx = sdf(hx + eps, hy, hz) - sdf(hx - eps, hy, hz)
    ny = sdf(hx, hy + eps, hz) - sdf(hx, hy - eps, hz)
    nz = sdf(hx, hy, hz + eps) - sdf(hx, hy, hz - eps)
    nx, ny, nz = _norm(nx, ny, nz)

    lx, ly, lz = _norm(-0.55, 0.95, 0.6)
    diff = max(0.0, nx * lx + ny * ly + nz * lz)

    # Soft shadow: the closest approach to the light ray drives penumbra.
    shadow = 1.0
    if diff > 0.0:
        res = 1.0
        sd = 0.02
        for _ in range(28):
            sx_, sy_, sz_ = hx + lx * sd, hy + ly * sd, hz + lz * sd
            h = sdf(sx_, sy_, sz_)
            res = min(res, 10.0 * h / sd)
            if res < 0.01:
                break
            sd += max(0.015, min(0.22, h))
            if sd > 3.2:
                break
        shadow = max(0.0, min(1.0, res))

    vx, vy, vz = -dx, -dy, -dz
    ndv = max(0.0, nx * vx + ny * vy + nz * vz)
    hx2, hy2, hz2 = _norm(lx + vx, ly + vy, lz + vz)
    spec = max(0.0, nx * hx2 + ny * hy2 + nz * hz2) ** 32.0 * 0.95
    rim = (1.0 - ndv) ** 3.2

    # Three lights: warm key (with shadows), cool fill from below-right, and a
    # cool rim.  The fill is what keeps the underside readable as a silhouette.
    key = diff * shadow
    fill = max(0.0, nx * 0.45 - ny * 0.75 - nz * 0.48)
    amb = 0.42 + 0.20 * max(0.0, ny)
    r = 238 * (0.92 * key + 0.26 * fill) + 40 * amb + 95 * rim + 255 * spec
    g = 176 * (0.92 * key + 0.36 * fill) + 62 * amb + 135 * rim + 246 * spec
    b = 96 * (0.92 * key + 0.55 * fill) + 118 * amb + 205 * rim + 250 * spec
    # Slight fog toward the background for depth.
    fog = min(0.30, max(0.0, (dist - 2.2) / 8.0))
    r, g, b = r * (1 - fog) + 12 * fog, g * (1 - fog) + 18 * fog, b * (1 - fog) + 34 * fog
    col = (max(0, min(255, int(r))), max(0, min(255, int(g))), max(0, min(255, int(b))))
    lum = (0.2126 * col[0] + 0.7152 * col[1] + 0.0722 * col[2]) / 255.0
    return col, lum


def render_donut(
    width: int = 100,
    height: int | None = None,
    *,
    t: float = 0.6,
    color: bool = True,
    charset: str = "classic",
    ss: int = 1,
) -> Frame:
    """Render the torus at time ``t``.

    ``ss`` is supersampling per axis (1 or 2); 2 costs 4x but cleans silhouettes.
    """
    if width < 8:
        raise ValueError("width too small")
    if height is None:
        height = max(12, int(round(width * 0.42)))
    aspect = width / (2.0 * height)
    ramp = CHARSETS[charset]
    levels = len(ramp) - 1
    ss = max(1, min(3, ss))
    rows: list[list[Cell]] = []
    for y in range(height):
        row: list[Cell] = []
        for x in range(width):
            acc_col = [0, 0, 0]
            acc_lum = 0.0
            hits = 0
            for sy in range(ss):
                for sx in range(ss):
                    u = ((x + (sx + 0.5) / ss) / width) * 2 - 1
                    v = 1 - ((y + (sy + 0.5) / ss) / height) * 2
                    out = _donut_pixel(u, v, t, aspect)
                    if out is not None:
                        hits += 1
                        acc_col[0] += out[0][0]
                        acc_col[1] += out[0][1]
                        acc_col[2] += out[0][2]
                        acc_lum += out[1]
            if hits == 0:
                # Sparse deterministic star field so the object floats.
                h = _hash01(x * 7 + 13, y * 11 + 5)
                if h > 0.9990:
                    row.append(Cell("." if h < 0.9985 else "+", fg=(96, 116, 158) if color else None))
                else:
                    row.append(Cell(" "))
                continue
            r, g, b = (int(round(c / hits)) for c in acc_col)
            lum = acc_lum / hits
            # Edge rays average torus and background; fade those toward space.
            coverage = hits / (ss * ss)
            lum *= 0.35 + 0.65 * coverage
            idx = max(0, min(levels, int(round(lum ** 0.72 * levels))))
            ch = ramp[idx]
            if ch == " " and coverage > 0.5:
                ch = ramp[1]
            row.append(Cell(ch, fg=(r, g, b) if color else None))
        rows.append(row)
    return Frame(width, height, rows)


# --------------------------------------------------------------------------- #
# Mandelbrot
# --------------------------------------------------------------------------- #

_MANDEL_STOPS = [
    (0.00, (7, 9, 26)),
    (0.22, (36, 26, 96)),
    (0.44, (142, 44, 130)),
    (0.64, (247, 120, 62)),
    (0.83, (255, 214, 128)),
    (1.00, (255, 252, 236)),
]


def _gradient(t: float, stops: list[tuple[float, tuple[int, int, int]]] = _MANDEL_STOPS) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    for i in range(len(stops) - 1):
        a, ca = stops[i]
        b, cb = stops[i + 1]
        if a <= t <= b:
            f = (t - a) / (b - a)
            return tuple(int(round(ca[j] + (cb[j] - ca[j]) * f)) for j in range(3))  # type: ignore[return-value]
    return stops[-1][1]


def _mandel(cx: float, cy: float, max_iter: int) -> tuple[float, bool]:
    """Return (smooth escape value in 0..1, inside) for c = cx + i*cy."""
    zx = zy = 0.0
    i = 0
    while i < max_iter:
        zx2 = zx * zx
        zy2 = zy * zy
        if zx2 + zy2 > 4.0:
            break
        zy = 2.0 * zx * zy + cy
        zx = zx2 - zy2 + cx
        i += 1
    if i >= max_iter and zx * zx + zy * zy <= 4.0:
        return 1.0, True
    mod = max(math.hypot(zx, zy), 2.0000001)
    nu = i + 1.0 - math.log2(math.log2(mod))
    return max(0.0, min(1.0, nu / max_iter)), False


def _mandel_tone(val: float) -> float:
    """Lift the low escape values so the far exterior fades to empty space.

    Without the floor, every exterior cell gets one of the two darkest glyphs
    and the whole frame reads as uniform noise.
    """
    return max(0.0, (val - 0.02) / 0.98) ** 0.55


def render_mandel(
    width: int = 110,
    height: int | None = None,
    *,
    center: tuple[float, float] = (-0.743643887037151, 0.13182590420533),
    zoom: float = 0.55,
    max_iter: int = 320,
    color: bool = True,
    charset: str = "classic",
    half: bool = False,
    phase: float = 0.0,
) -> Frame:
    if width < 8:
        raise ValueError("width too small")
    if height is None:
        height = max(12, int(round(width * 0.40)))
    ramp = CHARSETS[charset]
    levels = len(ramp) - 1
    sub = 2 if half else 1
    # A character cell is twice as tall as it is wide, so the complex-plane
    # vertical half-extent is zoom * (2*height/width).
    vertical_half = 2.0 * zoom * height / width
    rows: list[list[Cell]] = []
    for y in range(height):
        row: list[Cell] = []
        for x in range(width):
            samples: list[tuple[float, tuple[int, int, int], bool]] = []
            for sy in range(sub):
                q = (y + (sy + 0.5) / sub) / height
                wx = (x + 0.5 - width / 2) / width * 2.0 * zoom
                wy = (0.5 - q) * 2.0 * vertical_half
                val, inside = _mandel(center[0] + wx, center[1] + wy, max_iter)
                if inside:
                    col = (5, 7, 15)
                else:
                    col = _gradient((_mandel_tone(val) + phase) % 1.0) if color else (0, 0, 0)
                samples.append((val, col, inside))
            if half:
                top, bot = samples[0], samples[-1]
                if color:
                    if top[2] and bot[2]:
                        row.append(Cell(" "))
                    else:
                        row.append(Cell("▀", fg=top[1], bg=bot[1]))
                else:
                    top_on = top[2] or _mandel_tone(top[0]) > 0.5
                    bot_on = bot[2] or _mandel_tone(bot[0]) > 0.5
                    row.append(Cell({(False, False): " ", (True, False): "▀",
                                     (False, True): "▄", (True, True): "█"}[(top_on, bot_on)]))
                continue
            val, col, inside = samples[0]
            if inside:
                row.append(Cell("@" if not color else " ",
                                fg=(5, 7, 15) if color else None))
                continue
            idx = max(0, min(levels, int(round(_mandel_tone(val) * levels))))
            row.append(Cell(ramp[idx], fg=col if color else None))
        rows.append(row)
    return Frame(width, height, rows)


# --------------------------------------------------------------------------- #
# Procedural landscape used as the demo image (no external assets, no licences)
# --------------------------------------------------------------------------- #

def _hash2(ix: int, iy: int, seed: int = 0) -> float:
    n = (ix * 374761393 + iy * 668265263 + seed * 1442695040) & 0xFFFFFFFF
    n = (n ^ (n >> 13)) * 1274126177 & 0xFFFFFFFF
    n ^= n >> 16
    return n / 4294967296.0


def _smooth(t: float) -> float:
    return t * t * (3.0 - 2.0 * t)


def _value_noise(x: float, y: float, seed: int) -> float:
    ix, iy = math.floor(x), math.floor(y)
    fx, fy = _smooth(x - ix), _smooth(y - iy)
    a = _hash2(ix, iy, seed)
    b = _hash2(ix + 1, iy, seed)
    c = _hash2(ix, iy + 1, seed)
    d = _hash2(ix + 1, iy + 1, seed)
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def _fbm(x: float, y: float, seed: int, octaves: int = 5) -> float:
    total = 0.0
    amp = 0.5
    freq = 1.0
    norm = 0.0
    for _ in range(octaves):
        total += amp * _value_noise(x * freq, y * freq, seed)
        norm += amp
        amp *= 0.5
        freq *= 2.03
    return total / norm


def _mix(a: tuple[int, int, int], b: tuple[int, int, int], f: float) -> tuple[int, int, int]:
    f = max(0.0, min(1.0, f))
    return tuple(int(round(a[i] + (b[i] - a[i]) * f)) for i in range(3))  # type: ignore[return-value]


def make_landscape_image(width: int = 320, height: int = 180) -> Image:
    """Generate a small landscape: sky, sun, hazy ridges, lake reflection.

    Entirely procedural, so the repository ships no third-party imagery.
    """
    img = Image(width, height, bytearray(width * height * 4))
    horizon = int(height * 0.58)
    sun_x, sun_y = width * 0.72, horizon * 0.62
    sun_r = height * 0.055
    layers = [
        # (baseline y, amplitude, frequency, colour, haze)
        (horizon - height * 0.10, height * 0.22, 2.4, (92, 84, 128), 0.45),
        (horizon - height * 0.04, height * 0.17, 3.4, (66, 58, 100), 0.25),
        (horizon + height * 0.02, height * 0.11, 5.0, (34, 32, 62), 0.10),
    ]
    for y in range(height):
        for x in range(width):
            if y < horizon:
                sky_t = y / horizon
                top = (16, 18, 48)
                mid = (72, 58, 110)
                low = (216, 126, 110)
                if sky_t < 0.55:
                    col = _mix(top, mid, sky_t / 0.55)
                else:
                    col = _mix(mid, low, (sky_t - 0.55) / 0.45)
                dx, dy = x - sun_x, y - sun_y
                dist = math.hypot(dx, dy)
                glow = max(0.0, 1.0 - dist / (sun_r * 6.0)) ** 2.2
                col = _mix(col, (255, 196, 118), glow * 0.55)
                if dist < sun_r:
                    edge = min(1.0, (sun_r - dist) / 2.0)
                    col = _mix((255, 238, 186), (255, 176, 96), 1.0 - edge)
                star = _hash2(x, y, 7)
                if star > 0.9988 and sky_t < 0.5:
                    col = _mix(col, (235, 238, 255), 0.8)
            else:
                # Water: vertical mirror of the sky plus ripples.
                mirror_y = max(0.0, horizon - (y - horizon) * 1.35)
                ripple = math.sin((y - horizon) * 0.9 + _value_noise(x * 0.08, y * 0.2, 3) * 5.0)
                sx = int(x + ripple * 2.0)
                sy = int(mirror_y)
                if 0 <= sx < width and 0 <= sy < horizon:
                    c = img.get(sx, sy)
                    col = _mix(c[:3], (12, 16, 38), 0.35)
                else:
                    col = (18, 20, 46)
                band = 0.5 + 0.5 * math.sin(y * 1.7 + x * 0.03)
                col = _mix(col, (40, 44, 86), band * 0.06)
            img.set(x, y, col[0], col[1], col[2], 255)

    # Ridges are painted after the sky/water pass; later layers sit in front.
    for li, (base, amp, freq, ridge_col, haze) in enumerate(layers):
        for x in range(width):
            n = _fbm(x / width * freq, li * 3.7, 11 + li, 5)
            ridged = 1.0 - abs(n * 2.0 - 1.0)
            ridge_y = int(base - amp * (ridged ** 1.5))
            for y in range(max(0, ridge_y), horizon):
                c = img.get(x, y)[:3]
                lit = 0.35 + 0.65 * (1.0 - (y - ridge_y) / max(1, horizon - ridge_y))
                shaded = tuple(int(v * lit) for v in ridge_col)
                img.set(x, y, *shaded, 255)
    return img
