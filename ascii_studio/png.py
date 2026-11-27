"""Minimal PNG codec, stdlib only.

Supports the subset that matters for this project and for most screenshots:
8 bits per channel, non-interlaced, colour types 0/2/3/4/6.  The decoder is
deliberately strict (fail fast) instead of silently producing garbage.
"""

from __future__ import annotations

import struct
import zlib

from .image import Image, rgba_bytes

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class PNGError(ValueError):
    """Raised when a file is not a PNG this decoder can handle."""


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def _unfilter(raw: bytes, width: int, height: int, channels: int) -> bytearray:
    bpp = channels
    stride = width * channels
    out = bytearray(height * stride)
    pos = 0
    prev = bytearray(stride)
    for y in range(height):
        if pos >= len(raw):
            raise PNGError("truncated image data")
        ftype = raw[pos]
        pos += 1
        line = bytearray(raw[pos:pos + stride])
        if len(line) != stride:
            raise PNGError("truncated scanline")
        pos += stride
        if ftype == 1:      # Sub
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 0xFF
        elif ftype == 2:    # Up
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif ftype == 3:    # Average
            for i in range(stride):
                left = line[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif ftype == 4:    # Paeth
            for i in range(stride):
                left = line[i - bpp] if i >= bpp else 0
                upleft = prev[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + _paeth(left, prev[i], upleft)) & 0xFF
        elif ftype != 0:
            raise PNGError(f"unknown filter type {ftype}")
        out[y * stride:(y + 1) * stride] = line
        prev = line
    return out


def decode_png(data: bytes) -> Image:
    """Decode PNG bytes into an RGBA :class:`Image`."""
    if not data.startswith(PNG_SIGNATURE):
        raise PNGError("not a PNG file")
    pos = len(PNG_SIGNATURE)
    width = height = None
    depth = ctype = interlace = None
    palette = b""
    trns = b""
    idat = bytearray()
    while pos < len(data):
        if pos + 8 > len(data):
            raise PNGError("truncated chunk header")
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        kind = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + length]
        if len(body) != length:
            raise PNGError("truncated chunk body")
        pos += 12 + length  # length + type + body + crc
        if kind == b"IHDR":
            width, height, depth, ctype, comp, filt, interlace = struct.unpack(">IIBBBBB", body)
            if depth != 8:
                raise PNGError(f"unsupported bit depth {depth} (only 8)")
            if comp != 0 or filt != 0:
                raise PNGError("unsupported compression/filter method")
            if interlace != 0:
                raise PNGError("interlaced PNG is not supported")
        elif kind == b"PLTE":
            palette = body
        elif kind == b"tRNS":
            trns = body
        elif kind == b"IDAT":
            idat += body
        elif kind == b"IEND":
            break
    if width is None or height is None:
        raise PNGError("missing IHDR")
    if not idat:
        raise PNGError("missing IDAT")

    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(ctype)
    if channels is None:
        raise PNGError(f"unsupported colour type {ctype}")
    try:
        raw = zlib.decompress(bytes(idat))
    except zlib.error as exc:
        raise PNGError(f"bad zlib stream: {exc}") from exc
    pixels = _unfilter(raw, width, height, channels)

    rgba = bytearray(width * height * 4)
    for i in range(width * height):
        o = i * channels
        if ctype == 0:
            g = pixels[o]
            rgba[i * 4:i * 4 + 4] = bytes((g, g, g, 255))
        elif ctype == 2:
            r, g, b = pixels[o:o + 3]
            rgba[i * 4:i * 4 + 4] = bytes((r, g, b, 255))
        elif ctype == 3:
            idx = pixels[o]
            if idx * 3 + 3 > len(palette):
                raise PNGError("palette index out of range")
            r, g, b = palette[idx * 3:idx * 3 + 3]
            a = trns[idx] if idx < len(trns) else 255
            rgba[i * 4:i * 4 + 4] = bytes((r, g, b, a))
        elif ctype == 4:
            g, a = pixels[o:o + 2]
            rgba[i * 4:i * 4 + 4] = bytes((g, g, g, a))
        else:  # ctype == 6
            r, g, b, a = pixels[o:o + 4]
            rgba[i * 4:i * 4 + 4] = bytes((r, g, b, a))
    return Image(width, height, rgba)


def _filter_rows(rgba: bytes, width: int, height: int, ftype: int) -> bytes:
    bpp = 4
    stride = width * bpp
    out = bytearray()
    prev = bytearray(stride)
    for y in range(height):
        line = rgba[y * stride:(y + 1) * stride]
        out.append(ftype)
        enc = bytearray(line)
        for i in range(stride):
            left = line[i - bpp] if i >= bpp else 0
            up = prev[i]
            upleft = prev[i - bpp] if i >= bpp else 0
            if ftype == 1:
                pred = left
            elif ftype == 2:
                pred = up
            elif ftype == 3:
                pred = (left + up) >> 1
            elif ftype == 4:
                pred = _paeth(left, up, upleft)
            else:
                pred = 0
            enc[i] = (line[i] - pred) & 0xFF
        out += enc
        prev = bytearray(line)
    return bytes(out)


def encode_png(image: Image, filter_type: int = 0) -> bytes:
    """Encode an image as RGBA PNG. ``filter_type`` 0..4 is mainly for tests."""
    if filter_type not in (0, 1, 2, 3, 4):
        raise PNGError("filter_type must be 0..4")
    raw = _filter_rows(rgba_bytes(image), image.width, image.height, filter_type)

    def chunk(kind: bytes, body: bytes) -> bytes:
        return (struct.pack(">I", len(body)) + kind + body
                + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", image.width, image.height, 8, 6, 0, 0, 0)
    return (PNG_SIGNATURE + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
