"""End-to-end CLI smoke tests (subprocess, temp dirs only)."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from ascii_studio.image import new_image
from ascii_studio.png import encode_png

ROOT = Path(__file__).resolve().parent.parent


def run_cli(*args: str, timeout: int = 120) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT)
    return subprocess.run([sys.executable, "-m", "ascii_studio", *args],
                          cwd=ROOT, env=env, capture_output=True, text=True,
                          timeout=timeout)


class CLITests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        img = new_image(16, 8, (30, 60, 90, 255))
        for y in range(2, 6):
            for x in range(4, 12):
                img.set(x, y, 250, 220, 180, 255)
        self.png = self.dir / "in.png"
        self.png.write_bytes(encode_png(img))

    def tearDown(self):
        self.tmp.cleanup()

    def test_help_and_version(self):
        r = run_cli("--help")
        self.assertEqual(r.returncode, 0)
        self.assertIn("image", r.stdout)
        r = run_cli("--version")
        self.assertEqual(r.returncode, 0)

    def test_image_txt_html_and_height(self):
        txt = self.dir / "out.txt"
        page = self.dir / "out.html"
        r = run_cli("image", str(self.png), "-w", "20", "--height", "6",
                    "--mono", "--out", str(txt), "--html", str(page))
        self.assertEqual(r.returncode, 0, r.stderr)
        lines = txt.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 6)
        self.assertTrue(all(len(line) <= 20 for line in lines))
        self.assertIn("<pre", page.read_text(encoding="utf-8"))

    def test_braille_and_half_conflict(self):
        r = run_cli("image", str(self.png), "--braille", "--half")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("cannot be combined", r.stderr)

    def test_donut_export(self):
        frames = self.dir / "frames"
        page = self.dir / "donut.html"
        r = run_cli("donut", "-w", "30", "--frames", "2", "--fps", "8",
                    "--out", str(frames), "--html", str(page))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((frames / "donut_000.txt").exists())
        self.assertTrue((frames / "donut_001.txt").exists())
        self.assertIn("setInterval", page.read_text(encoding="utf-8"))

    def test_mandel_still(self):
        txt = self.dir / "m.txt"
        r = run_cli("mandel", "-w", "40", "--mono", "--iter", "80",
                    "--out", str(txt))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertGreater(len(txt.read_text(encoding="utf-8").strip()), 10)


if __name__ == "__main__":
    unittest.main()
