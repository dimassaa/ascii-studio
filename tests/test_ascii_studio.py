"""Self-tests: python3 -m ascii_studio test (stdlib unittest only)."""

import struct
import unittest
import zlib

from ascii_studio.ansi import animation_to_html, frame_to_html, to_ansi
from ascii_studio.image import Image, new_image
from ascii_studio.png import PNG_SIGNATURE, decode_png, encode_png
from ascii_studio.render import (CHARSETS, Cell, Frame, dither, luma, render_braille,
                                  render_image)
from ascii_studio.scenes import _mandel, make_landscape_image, render_donut, render_mandel


def _chunk(kind: bytes, body: bytes) -> bytes:
    return (struct.pack(">I", len(body)) + kind + body
            + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF))


def make_gray_png(width: int, height: int, pixels: bytes) -> bytes:
    """A valid 8-bit grayscale PNG, to exercise decoder paths the writer skips."""
    raw = b"".join(b"\x00" + pixels[y * width:(y + 1) * width] for y in range(height))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    return (PNG_SIGNATURE + _chunk(b"IHDR", ihdr)
            + _chunk(b"IDAT", zlib.compress(raw)) + _chunk(b"IEND", b""))


class PNGTests(unittest.TestCase):
    def test_roundtrip_all_filters(self):
        img = new_image(12, 7)
        for y in range(7):
            for x in range(12):
                img.set(x, y, (x * 19) % 256, (y * 37) % 256, (x * y * 11) % 256, 255)
        for ftype in range(5):
            data = encode_png(img, filter_type=ftype)
            back = decode_png(data)
            self.assertEqual((back.width, back.height), (12, 7))
            self.assertEqual(bytes(back.rgba), bytes(img.rgba), f"filter {ftype}")

    def test_alpha_preserved(self):
        img = new_image(3, 2, (10, 20, 30, 128))
        back = decode_png(encode_png(img))
        self.assertEqual(back.get(2, 1), (10, 20, 30, 128))

    def test_grayscale_png(self):
        data = make_gray_png(2, 2, bytes((0, 85, 170, 255)))
        img = decode_png(data)
        self.assertEqual(img.get(0, 0), (0, 0, 0, 255))
        self.assertEqual(img.get(1, 1), (255, 255, 255, 255))

    def test_palette_with_transparency(self):
        ihdr = struct.pack(">IIBBBBB", 2, 2, 8, 3, 0, 0, 0)
        raw = b"\x00\x00\x01" + b"\x00\x01\x00"
        data = (PNG_SIGNATURE + _chunk(b"IHDR", ihdr)
                + _chunk(b"PLTE", bytes((255, 0, 0, 0, 255, 0)))
                + _chunk(b"tRNS", bytes((0,)))
                + _chunk(b"IDAT", zlib.compress(raw))
                + _chunk(b"IEND", b""))
        img = decode_png(data)
        self.assertEqual(img.get(0, 0), (255, 0, 0, 0))
        self.assertEqual(img.get(1, 0), (0, 255, 0, 255))

    def test_rgb_and_gray_alpha(self):
        def make(ctype: int, rows: bytes) -> bytes:
            ihdr = struct.pack(">IIBBBBB", 2, 1, 8, ctype, 0, 0, 0)
            return (PNG_SIGNATURE + _chunk(b"IHDR", ihdr)
                    + _chunk(b"IDAT", zlib.compress(b"\x00" + rows))
                    + _chunk(b"IEND", b""))
        rgb = decode_png(make(2, bytes((255, 0, 0, 0, 255, 0))))
        self.assertEqual(rgb.get(1, 0), (0, 255, 0, 255))
        ga = decode_png(make(4, bytes((100, 128, 200, 255))))
        self.assertEqual(ga.get(0, 0), (100, 100, 100, 128))

    def test_interlaced_rejected(self):
        ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 1)
        data = (PNG_SIGNATURE + _chunk(b"IHDR", ihdr)
                + _chunk(b"IDAT", zlib.compress(b"\x00\x00"))
                + _chunk(b"IEND", b""))
        with self.assertRaises(Exception):
            decode_png(data)

    def test_rejects_non_png(self):
        with self.assertRaises(Exception):
            decode_png(b"GIF89a not a png")


class RenderTests(unittest.TestCase):
    def setUp(self):
        self.img = new_image(24, 12, (40, 80, 120, 255))
        # Bright block in the middle so levels span the ramp.
        for y in range(3, 9):
            for x in range(6, 18):
                self.img.set(x, y, 240, 230, 200, 255)

    def test_dimensions_respect_cell_aspect(self):
        frame = render_image(self.img, 30)
        self.assertEqual(frame.width, 30)
        self.assertEqual(frame.height, round(30 * (12 / 24) * 0.5))

    def test_characters_come_from_charset(self):
        for name, ramp in CHARSETS.items():
            frame = render_image(self.img, 20, charset=name)
            used = {c.char for row in frame.rows for c in row}
            self.assertTrue(used <= set(ramp), (name, used - set(ramp)))

    def test_braille_density_and_size(self):
        frame = render_braille(self.img, 20, color=False)
        self.assertEqual((frame.width, frame.height), (20, 5))
        used = {c.char for row in frame.rows for c in row}
        self.assertTrue(all(c == " " or 0x2800 <= ord(c) <= 0x28FF for c in used))
        self.assertTrue(any(ord(c) > 0x2800 for c in used))

    def test_half_block_is_two_samples_tall(self):
        frame = render_image(self.img, 20, half=True, color=True)
        self.assertEqual((frame.width, frame.height), (20, 5))
        self.assertTrue(any(c.char == "▀" for row in frame.rows for c in row))

    def test_luma_order(self):
        self.assertGreater(luma(0, 255, 0), luma(255, 0, 0))
        self.assertGreater(luma(255, 255, 255), luma(0, 0, 0))

    def test_dither_preserves_range_and_average(self):
        vals = [[x / 19 for x in range(20)] for _ in range(10)]
        out = dither(vals, 9)
        self.assertTrue(all(0 <= v <= 9 for row in out for v in row))
        before = sum(sum(r) for r in vals) / 200
        after = sum(sum(r) for r in out) / 200 / 9
        self.assertAlmostEqual(before, after, delta=0.02)

    def test_transparent_image_stays_blank(self):
        img = new_image(10, 10, (255, 0, 0, 0))
        frame = render_image(img, 10, autolevel=False, color=True)
        self.assertEqual(frame.text().strip(), "")

    def test_invert(self):
        a = render_image(self.img, 20)
        b = render_image(self.img, 20, invert=True)
        self.assertNotEqual(a.text(), b.text())


class SceneTests(unittest.TestCase):
    def test_donut_is_deterministic_and_nonempty(self):
        a = render_donut(40, 16, t=0.6)
        b = render_donut(40, 16, t=0.6)
        self.assertEqual(a.text(), b.text())
        self.assertGreater(len(a.text().strip()), 50)

    def test_mandel_points(self):
        _, inside = _mandel(0.0, 0.0, 80)
        self.assertTrue(inside)
        val, inside = _mandel(1.5, 0.0, 80)
        self.assertFalse(inside)
        self.assertLess(val, 0.5)

    def test_mandel_frame_dimensions(self):
        frame = render_mandel(40, 16, max_iter=60)
        self.assertEqual((frame.width, frame.height), (40, 16))
        self.assertIn(" ", {c.char for row in frame.rows for c in row})

    def test_landscape_image(self):
        img = make_landscape_image(40, 24)
        self.assertEqual((img.width, img.height), (40, 24))
        self.assertNotEqual(img.get(0, 0), img.get(20, 20))


class OutputTests(unittest.TestCase):
    def test_ansi_trimming_and_reset(self):
        frame = Frame(3, 1, [[Cell("a", fg=(1, 2, 3)), Cell(" "), Cell(" ")]])
        text = to_ansi(frame, "true")
        self.assertIn("\x1b[38;2;1;2;3m", text)
        self.assertTrue(text.endswith("\x1b[0m"))
        self.assertEqual(to_ansi(frame, "none"), "a")

    def test_html_escapes_and_animation(self):
        frame = Frame(2, 1, [[Cell("<", fg=(255, 0, 0)), Cell("&")]])
        page = frame_to_html(frame, "x")
        self.assertIn("&lt;", page)
        self.assertIn("&amp;", page)
        anim = animation_to_html([frame, frame], "y", fps=5)
        self.assertIn("const frames", anim)
        self.assertIn("}, 200);", anim)


if __name__ == "__main__":
    unittest.main()
