"""Images as numpy arrays for the character tools (contract 28), with no hard dependency.

read_rgba(path) -> uint8 [h, w, 4]: Pillow when it is installed (any format), else ffmpeg (any
format: PNG, JPEG, WebP — what people download from ChatGPT), else the standard-library PNG reader
of tools/rig_library.py (8-bit PNGs). write_png(path, rgba) writes an RGBA PNG with zlib only.
The tests use the standard-library paths, so they need neither Pillow nor ffmpeg.
"""
import json
import os
import shutil
import struct
import subprocess
import zlib

import numpy as np

import rig_library as rl


class ImageError(ValueError):
    """An image that cannot be read (the message says which and why, in plain words)."""


def _pillow():
    try:
        from PIL import Image  # noqa: F401
        return Image
    except ImportError:
        return None


def _ffmpeg_read(path):
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        return None
    try:
        probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                                "-of", "json", path], capture_output=True, text=True, timeout=60)
        st = json.loads(probe.stdout or "{}").get("streams") or []
        if not st:
            return None
        w, h = int(st[0]["width"]), int(st[0]["height"])
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgba", "-"],
                             capture_output=True, timeout=120).stdout
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        return None
    if len(raw) != w * h * 4:
        return None
    return np.frombuffer(raw, np.uint8).reshape(h, w, 4).copy()


def read_rgba(path):
    """Any picture -> uint8 RGBA [h, w, 4] (opaque pictures get alpha 255)."""
    if not os.path.isfile(path):
        raise ImageError(f"{os.path.basename(path)} is missing")
    Image = _pillow()
    if Image is not None:
        try:
            with Image.open(path) as im:
                return np.asarray(im.convert("RGBA")).copy()
        except Exception as e:  # noqa: BLE001 — Pillow raises many kinds
            raise ImageError(f"{os.path.basename(path)} is not a picture this tool can read ({type(e).__name__})")
    with open(path, "rb") as fh:
        is_png = fh.read(8) == b"\x89PNG\r\n\x1a\n"
    if not is_png:
        arr = _ffmpeg_read(path)
        if arr is None:
            raise ImageError(f"{os.path.basename(path)}: only PNG pictures can be read here (install Pillow or ffmpeg for JPEG and WebP)")
        return arr
    try:
        w, h, ctype, _bpp, rows, (amap, plte) = rl._png_rows(path)
    except rl.RigError as e:
        arr = _ffmpeg_read(path)
        if arr is None:
            raise ImageError(str(e))
        return arr
    buf = np.frombuffer(b"".join(bytes(r) for r in rows), np.uint8)
    if ctype == 6:
        return buf.reshape(h, w, 4).copy()
    if ctype == 2:
        rgb = buf.reshape(h, w, 3)
        return np.concatenate([rgb, np.full((h, w, 1), 255, np.uint8)], axis=2)
    if ctype == 0:
        g = buf.reshape(h, w, 1)
        return np.concatenate([g, g, g, np.full((h, w, 1), 255, np.uint8)], axis=2)
    if ctype == 4:
        ga = buf.reshape(h, w, 2)
        return np.concatenate([ga[..., :1]] * 3 + [ga[..., 1:]], axis=2)
    pal = np.frombuffer(plte, np.uint8).reshape(-1, 3)
    idx = buf.reshape(h, w)
    alpha = np.frombuffer(amap, np.uint8)[idx][..., None]
    return np.concatenate([pal[idx], alpha], axis=2)


def write_png(path, rgba):
    """uint8 or float (0-1) RGBA [h, w, 4] -> an RGBA PNG (zlib, no Pillow)."""
    a = np.asarray(rgba)
    if a.dtype != np.uint8:
        a = np.clip(np.round(a * 255.0), 0, 255).astype(np.uint8)
    if a.ndim != 3 or a.shape[2] != 4:
        raise ImageError("write_png takes an RGBA array [h, w, 4]")
    h, w = a.shape[:2]
    raw = b"".join(b"\x00" + a[y].tobytes() for y in range(h))

    def chunk(typ, body):
        return struct.pack(">I", len(body)) + typ + body + struct.pack(">I", zlib.crc32(typ + body) & 0xFFFFFFFF)

    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) \
        + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data)
    return path


def flatten_on_white(rgba):
    """RGBA uint8 -> RGB uint8 over white (a transparent upload reads as a white sheet)."""
    a = rgba[..., 3:4].astype(np.float64) / 255.0
    rgb = rgba[..., :3].astype(np.float64) * a + 255.0 * (1 - a)
    return np.clip(np.round(rgb), 0, 255).astype(np.uint8)
