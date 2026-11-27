# ASCII Studio

Turn images and procedural 3D scenes into character art — a small
terminal-graphics pipeline whose framebuffer happens to be text.

It decodes real PNG files with its own codec, shades a raymarched torus,
colourises the Mandelbrot set, and exports both ANSI text and a standalone HTML
preview/animation player. Everything runs on the Python standard library: no
third-party runtime dependencies, no network access at render time, nothing to
install.

## Quick start

```bash
python3 -m ascii_studio demo                     # writes out/landscape.png
python3 -m ascii_studio image out/landscape.png  # print ASCII to the terminal
python3 -m ascii_studio image out/landscape.png --half --html out/land.html
python3 -m ascii_studio donut --frames 24 --html out/donut.html
python3 -m ascii_studio mandel --mono
python3 -m ascii_studio test                     # 26 self-tests
```

Or regenerate every artifact shown below:

```bash
./demo.sh
```

Requires Python 3.11+ (developed on 3.14). Nothing to install.

## What it looks like

`out/landscape_mono.txt` (100×28 cells, shown truncated):

```
                                                                             .
... .. .. .. : .. .. .. .. .. : .. .. .. .. .. .. .. .. .. .. .. .. .. ... ... . .. .. .. .. .. .. .
..::..................................................................:...:...................:.....
::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::::-::-:-::::::::::::::::::::::::::
::::::::::::::::-::::::::::-::::::::::-:::::::::::::::::::::::-:-----==-=-=-==---:::::::::::::::::::
--------------------------------------:------------------------====+=+++++++=====-=-----------------
...
```

Open the HTML files for the intended experience: `out/landscape_half.html`
(truecolor half-block terminal image), `out/donut.html` (24-frame rotating
torus), `out/mandel_zoom.html` (20-frame dive into the set). The HTML player is
self-contained and auto-plays; click to pause.

![half-block landscape rendered in a browser](out/shot_landscape_half.png)

| monochrome characters | braille (2×4 dots) |
|---|---|
| ![mono](out/shot_landscape_mono.png) | ![braille](out/shot_landscape_braille.png) |

The same source through the three image modes: monochrome characters,
2x4-dot braille, and half-block colour (`out/landscape_mono.html`,
`out/landscape_braille.html`, `out/landscape_half.html`).

### A real photograph

![Apollo 17 Earth as half-block terminal art](out/shot_earth_half.png)

`out/earth_half.html` is the Apollo 17 "Blue Marble" (NASA, public domain,
AS17-148-22727) through the PNG decoder and half-block renderer. The source and
licence are recorded in `assets/README.md`; monochrome output is in
`out/earth_mono.html`. This is the only non-generated image in the repository.

## Commands

| command | what it does |
|---|---|
| `image FILE` | PNG (or JPEG/WebP if Pillow is installed) → characters |
| `donut` | raymarched torus, lit with key/fill/rim, soft shadows |
| `mandel` | smooth Mandelbrot; still = full set, animation = seahorse dive |
| `demo` | writes the procedural 320×180 landscape PNG |
| `test` | runs the stdlib `unittest` suite |

Common options: `-w/--width`, `--height`, `--charset classic|detailed|blocks`,
`--color auto|true|256|16|none`, `--mono`, `--out PATH`, `--html PATH`,
`--font-size`. Image-only: `--half`, `--braille`, `--dither fs|none`, `--edges`, `--gamma`,
`--invert`, `--no-autolevel`, `--aspect`. Scene options: `--frames`, `--fps`,
`--ss`, `--center`, `--zoom`, `--iter`, `--prefix`.

`--frames 0` runs a live animation and needs a real TTY; otherwise use
`--frames N` to export. With `--frames N > 1`, `--out` is a directory that
receives `*_000.txt` frames and `--html` names the combined player.

## How the pipeline works

1. **PNG decoder** (`ascii_studio/png.py`) — parses chunks, inflates IDAT,
   reverses all five scanline filters, and expands colour types 0/2/3/4/6 to
   RGBA. Strict on unsupported features (fail fast, no garbage output). The
   encoder exists mainly to test the decoder with every filter type.
2. **Sampling** (`image.py`) — each character cell averages the source pixels
   it covers, with partial-pixel weights, alpha composited over the background.
3. **Tone mapping** (`render.py`) — Rec. 709 luma, 1st/99th percentile
   auto-levels, gamma, Floyd–Steinberg error diffusion over the chosen ramp.
4. **Detail** — an optional Sobel pass replaces cells on strong gradients with
   `- / | \`; `--half` packs two vertical samples into U+2580 (▀) with
   foreground/background colour for 2× vertical resolution; `--braille` samples
   a 2×4 dot matrix per cell (U+2800..U+28FF), i.e. 8× the samples.
5. **Output** (`ansi.py`) — 24-bit / xterm-256 / ANSI-16 escapes with
   run-length colour changes, or standalone HTML with grouped `<span>`s.
6. **Scenes** (`scenes.py`) — a ray/sphere-bounded SDF torus raymarcher with
   central-difference normals and soft shadows; Mandelbrot with smooth
   iteration count and a hand-tuned gradient; a value-noise/fBm landscape.

The terminal cell is assumed to be twice as tall as it is wide (`--aspect 0.5`),
so the vertical field of view and Mandelbrot aspect are corrected accordingly.

## Verified / not done

Working and covered by tests: PNG round-trip for all filter types, grayscale
decoding, alpha, transparency, charset containment, aspect, dithering range,
half-block composition, deterministic donut, Mandelbrot interior/exterior,
HTML escaping, animation player generation.

Not implemented, honestly: JPEG/GIF/WebP/16-bit/interlaced PNG without the
optional Pillow fallback; real font-metric-aware glyph matching; video files;
a TUI. `--frames 0` needs a real TTY, so it was only smoke-tested under
`script`. See `IMPROVEMENTS.md` for the full backlog.

## Layout

```
ascii_studio/   png.py, image.py, render.py, scenes.py, ansi.py, cli.py
tests/          26 unittest cases
tools/preview.py dev-only rasteriser (Pillow) used to eyeball frames
assets/         Apollo 17 photo (NASA, public domain) + provenance
out/            generated demo artifacts (PNG, TXT, ANSI, HTML)
demo.sh         reproduces everything in out/
LICENSE         MIT licence
IMPROVEMENTS.md known non-critical gaps and ideas
```

## Sources and licences

Everything in this repository was written for this project except the Apollo 17
photograph in `assets/` (NASA, public domain; see `assets/README.md`). The
landscape/donut/Mandelbrot imagery is generated by `ascii_studio`.
The optional Pillow fallback is only imported if already installed (Pillow is
HPND-licensed); the core has no dependencies. `tools/preview.py` references the
system DejaVu Sans Mono font at render time and is a development aid only.
Python and its standard library are PSF-licensed. Generated art is yours to use.

## Licence

Released under the MIT Licence; see [LICENSE](LICENSE). Copyright (c) 2026
dimassaa.

The Apollo 17 photograph in `assets/` is NASA public domain and is not covered
by the MIT licence.

