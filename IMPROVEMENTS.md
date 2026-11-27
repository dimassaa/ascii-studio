# Improvements backlog

Non-critical issues found during the build, in rough priority order. None of
these block the shipped demo.

1. **Font-metric glyph matching.** Chars are chosen by a density ramp, not by
   comparing rendered glyph bitmaps. A 5×7 atlas + local error minimisation
   would sharpen photos noticeably.
2. **Colour-quantised HTML.** HTML always writes 24-bit colours; `--color 256`
   and `16` only affect ANSI. Mapping the HTML palette too would make the two
   outputs consistent.
3. **Live animation cleanup.** `--frames 0` restores the cursor on Ctrl+C, but
   not on SIGTERM. A signal handler or context manager would be safer.
4. **Mandelbrot cost.** No supersampling and no perturbation theory; deep zooms
   are limited by float64 and get slow as `--iter` grows. Periodicity checking
   and 2×2 supersampling for stills are easy wins.
5. **Torus banding.** The 10-level classic ramp produces visible contour bands
   on smooth shading. Applying Floyd–Steinberg in scene space (or a 70-level
   ramp) would smooth it at the cost of a noisier look.
6. **Large HTML files.** Animation frames are embedded as JSON strings; a
   60-frame 120×50 scene is already a few MB. Gzip or a JS-side delta encoding
   would help.
7. **PNG coverage.** No interlaced, 16-bit, or tRNS-for-RGB support. Adding
   16-bit downconversion and Adam7 is straightforward but was out of scope.
8. **Image input ergonomics.** JPEG requires Pillow. A tiny baseline JPEG
   decoder is possible but is a project of its own.
9. **Tests.** No golden-file test for rendered output and no performance
   regression guard; CLI coverage is smoke-level only.
10. **Landscape generator.** The moon reflection is a simple vertical mirror;
    a blurred, ripple-modulated reflection would look more convincing.

See the "Verified / not done" section of `README.md` for what is covered.
