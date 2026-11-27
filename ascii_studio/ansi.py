"""ANSI / HTML output for rendered frames."""

from __future__ import annotations

import html
import json
import sys

from .render import Frame

RESET = "\x1b[0m"

PALETTE_16 = [
    ((0, 0, 0), 30), ((128, 0, 0), 31), ((0, 128, 0), 32), ((128, 128, 0), 33),
    ((0, 0, 128), 34), ((128, 0, 128), 35), ((0, 128, 128), 36), ((192, 192, 192), 37),
    ((128, 128, 128), 90), ((255, 0, 0), 91), ((0, 255, 0), 92), ((255, 255, 0), 93),
    ((0, 0, 255), 94), ((255, 0, 255), 95), ((0, 255, 255), 96), ((255, 255, 255), 97),
]


def resolve_color_mode(mode: str) -> str:
    """Map ``auto`` to truecolor on a TTY and to plain text otherwise."""
    if mode == "auto":
        return "true" if sys.stdout.isatty() else "none"
    if mode not in ("true", "256", "16", "none"):
        raise ValueError(f"unknown colour mode {mode!r}")
    return mode


def _to_256(rgb: tuple[int, int, int]) -> int:
    r, g, b = (max(0, min(255, v)) for v in rgb)
    if abs(r - g) < 10 and abs(g - b) < 10:
        gray = round((r + g + b) / 3)
        if gray < 8:
            return 16
        if gray > 238:
            return 231
        return 232 + round((gray - 8) / 247 * 23)

    def q(v: int) -> int:
        return 0 if v < 48 else 1 if v < 115 else 2 if v < 155 else 3 if v < 195 else 4 if v < 235 else 5

    return 16 + 36 * q(r) + 6 * q(g) + q(b)


def _to_16(rgb: tuple[int, int, int]) -> int:
    best = min(PALETTE_16, key=lambda item: sum((a - b) ** 2 for a, b in zip(item[0], rgb)))
    return best[1]


def fg_escape(rgb: tuple[int, int, int], mode: str) -> str:
    if mode == "true":
        return f"\x1b[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m"
    if mode == "256":
        return f"\x1b[38;5;{_to_256(rgb)}m"
    if mode == "16":
        return f"\x1b[{_to_16(rgb)}m"
    return ""


def bg_escape(rgb: tuple[int, int, int], mode: str) -> str:
    if mode == "true":
        return f"\x1b[48;2;{rgb[0]};{rgb[1]};{rgb[2]}m"
    if mode == "256":
        return f"\x1b[48;5;{_to_256(rgb)}m"
    if mode == "16":
        return f"\x1b[{_to_16(rgb) + 10}m"
    return ""


def to_ansi(frame: Frame, mode: str = "true") -> str:
    """Render with ANSI escapes. Escapes are emitted only on colour changes."""
    if mode == "none":
        return frame.text()
    lines: list[str] = []
    for row in frame.rows:
        parts: list[str] = []
        cur_fg: tuple[int, int, int] | None = None
        cur_bg: tuple[int, int, int] | None = None
        for cell in row:
            if cell.fg is not None and cell.fg != cur_fg:
                parts.append(fg_escape(cell.fg, mode))
                cur_fg = cell.fg
            if cell.bg is not None and cell.bg != cur_bg:
                parts.append(bg_escape(cell.bg, mode))
                cur_bg = cell.bg
            parts.append(cell.char)
        line = "".join(parts).rstrip()
        if line:
            lines.append(line + RESET)
    return "\n".join(lines)


def _span_runs(row) -> str:
    """Group adjacent cells with identical styling into HTML spans."""
    out: list[str] = []
    run_text: list[str] = []
    run_key: tuple | None = None

    def flush() -> None:
        if not run_text:
            return
        text = html.escape("".join(run_text))
        if run_key == (None, None):
            out.append(text)
        else:
            fg, bg = run_key
            style = ""
            if fg is not None:
                style += f"color:#{fg[0]:02x}{fg[1]:02x}{fg[2]:02x};"
            if bg is not None:
                style += f"background:#{bg[0]:02x}{bg[1]:02x}{bg[2]:02x};"
            out.append(f'<span style="{style}">{text}</span>')
        run_text.clear()

    for cell in row:
        key = (cell.fg, cell.bg)
        if key != run_key:
            flush()
            run_key = key
        run_text.append(cell.char)
    flush()
    return "".join(out)


def frame_to_html_rows(frame: Frame) -> str:
    return "".join(_span_runs(row).rstrip() + "\n" for row in frame.rows)


_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
  html, body {{ margin: 0; padding: 0; background: #07090f; }}
  body {{ min-height: 100vh; display: flex; flex-direction: column;
          align-items: center; justify-content: center; gap: 14px;
          padding: 16px; box-sizing: border-box; }}
  .screen {{ background: #07090f; padding: 18px 22px; border-radius: 6px;
             box-shadow: 0 0 0 1px #1b2233, 0 24px 60px rgba(0,0,0,.55);
             max-width: 100%; overflow-x: auto; }}
  pre {{ margin: 0; color: #c9d1d9; white-space: pre; letter-spacing: 0;
         font-family: "DejaVu Sans Mono", "Cascadia Mono", "SFMono-Regular", Menlo, monospace;
         font-size: {font_size}px; line-height: 1.0; }}
  .caption {{ color: #5d6b85; font: 12px/1.4 "DejaVu Sans Mono", monospace;
              letter-spacing: .08em; text-transform: uppercase; }}
  .caption b {{ color: #8fa4c8; font-weight: 600; }}
</style>
</head>
<body>
<div class="screen"><pre id="screen">{body}</pre></div>
<div class="caption">{caption}</div>
{script}
</body>
</html>
"""


def frame_to_html(frame: Frame, title: str = "ASCII Studio",
                  caption: str = "", font_size: int = 12) -> str:
    body = frame_to_html_rows(frame)
    caption_html = caption or f"{frame.width}×{frame.height} cells"
    return _PAGE.format(title=html.escape(title), body=body,
                        caption=caption_html, font_size=font_size, script="")


def animation_to_html(frames: list[Frame], title: str = "ASCII Studio",
                      fps: float = 12.0, caption: str = "",
                      font_size: int = 12) -> str:
    """Self-contained HTML player: all frames are embedded as strings."""
    if not frames:
        raise ValueError("no frames")
    fps = max(0.5, min(60.0, fps))
    payload = json.dumps([frame_to_html_rows(f) for f in frames])
    caption_html = caption or f"{frames[0].width}×{frames[0].height} cells · {len(frames)} frames · click to pause"
    script = f"""<script>
const frames = {payload};
const el = document.getElementById('screen');
let i = 0, playing = true;
el.innerHTML = frames[0];
setInterval(() => {{
  if (!playing) return;
  i = (i + 1) % frames.length;
  el.innerHTML = frames[i];
}}, {int(round(1000 / fps))});
el.addEventListener('click', () => {{ playing = !playing; }});
</script>"""
    return _PAGE.format(title=html.escape(title), body=frame_to_html_rows(frames[0]),
                        caption=caption_html, font_size=font_size, script=script)
