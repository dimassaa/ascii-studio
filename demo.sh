#!/usr/bin/env bash
# Regenerate every demo artifact in out/. Requires only Python 3.11+.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p out

echo "== procedural source image"
python3 -m ascii_studio demo --out out/landscape.png

echo "== image renderers"
python3 -m ascii_studio image out/landscape.png -w 100 --mono \
  --out out/landscape_mono.txt --html out/landscape_mono.html
python3 -m ascii_studio image out/landscape.png -w 100 --color true \
  --out out/landscape_color.ansi
python3 -m ascii_studio image out/landscape.png -w 100 --half \
  --out out/landscape_half.txt --html out/landscape_half.html
python3 -m ascii_studio image out/landscape.png -w 100 --braille \
  --out out/landscape_braille.txt --html out/landscape_braille.html

echo "== public-domain photograph (NASA Apollo 17, see assets/README.md)"
python3 -m ascii_studio image assets/earth.png -w 90 --half \
  --out out/earth_half.txt --html out/earth_half.html
python3 -m ascii_studio image assets/earth.png -w 90 --mono \
  --out out/earth_mono.txt --html out/earth_mono.html

echo "== 3D torus"
python3 -m ascii_studio donut -w 100 --ss 2 \
  --out out/donut_still.txt --html out/donut_still.html
python3 -m ascii_studio donut -w 100 --frames 24 --fps 12 \
  --out out/donut_frames --html out/donut.html

echo "== Mandelbrot"
python3 -m ascii_studio mandel -w 100 --mono \
  --out out/mandel.txt --html out/mandel_mono.html
python3 -m ascii_studio mandel -w 100 --half \
  --out out/mandel_half.txt --html out/mandel_half.html
python3 -m ascii_studio mandel -w 100 --half --frames 20 --fps 8 \
  --out out/mandel_frames --html out/mandel_zoom.html

echo "== tests"
python3 -m ascii_studio test

echo
echo "done. open out/landscape_half.html, out/donut.html, out/mandel_zoom.html"
