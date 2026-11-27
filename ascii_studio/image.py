"""In-memory RGBA image plus the sampling helpers used by the renderers."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Image:
    """Simple RGBA image; ``rgba`` holds width*height*4 bytes."""

    width: int
    height: int
    rgba: bytearray

    def __post_init__(self) -> None:
        if len(self.rgba) != self.width * self.height * 4:
            raise ValueError("pixel buffer does not match dimensions")

    def get(self, x: int, y: int) -> tuple[int, int, int, int]:
        o = (y * self.width + x) * 4
        return tuple(self.rgba[o:o + 4])  # type: ignore[return-value]

    def set(self, x: int, y: int, r: int, g: int, b: int, a: int = 255) -> None:
        o = (y * self.width + x) * 4
        self.rgba[o:o + 4] = bytes((r, g, b, a))

    def area_average(self, x0: float, y0: float, x1: float, y1: float,
                     background: tuple[int, int, int] = (0, 0, 0)) -> tuple[int, int, int, int]:
        """Average the pixels covered by a rectangle, weighting partial pixels.

        Averaging happens in gamma-encoded space: cheap, and visually fine for
        downscaling.  Alpha is composited over ``background`` so transparent
        images render on the terminal background instead of turning black.
        """
        x0 = max(0.0, min(self.width, x0))
        x1 = max(0.0, min(self.width, x1))
        y0 = max(0.0, min(self.height, y0))
        y1 = max(0.0, min(self.height, y1))
        if x1 <= x0 or y1 <= y0:
            return (background[0], background[1], background[2], 0)

        ix0, ix1 = int(x0), min(self.width, int(x1) + (0 if x1 == int(x1) else 1))
        iy0, iy1 = int(y0), min(self.height, int(y1) + (0 if y1 == int(y1) else 1))
        total = 0.0
        acc_r = acc_g = acc_b = acc_a = 0.0
        for y in range(iy0, iy1):
            wy = min(y + 1.0, y1) - max(float(y), y0)
            if wy <= 0:
                continue
            row = y * self.width
            for x in range(ix0, ix1):
                wx = min(x + 1.0, x1) - max(float(x), x0)
                if wx <= 0:
                    continue
                w = wx * wy
                o = (row + x) * 4
                r, g, b, a = self.rgba[o], self.rgba[o + 1], self.rgba[o + 2], self.rgba[o + 3]
                total += w
                af = a / 255.0
                acc_r += r * af * w
                acc_g += g * af * w
                acc_b += b * af * w
                acc_a += a * w
        if total == 0:
            return (background[0], background[1], background[2], 0)
        alpha = acc_a / total / 255.0
        if alpha <= 1e-6:
            return (background[0], background[1], background[2], 0)
        # Premultiplied colour over background; report effective alpha.
        inv = 1.0 - alpha
        r = acc_r / total / alpha + background[0] * inv
        g = acc_g / total / alpha + background[1] * inv
        b = acc_b / total / alpha + background[2] * inv
        clamp = lambda v: max(0, min(255, int(round(v))))
        return (clamp(r), clamp(g), clamp(b), clamp(alpha * 255))


def rgba_bytes(image: Image) -> bytes:
    return bytes(image.rgba)


def new_image(width: int, height: int, color: tuple[int, int, int, int] = (0, 0, 0, 255)) -> Image:
    return Image(width, height, bytearray(bytes(color) * (width * height)))
