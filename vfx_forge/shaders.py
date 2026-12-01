"""Procedural shader backend: renders animated scenes per-pixel with numpy.

Output formats: .png (single frame), .gif (animation), .mp4 (when ffmpeg is
available), .html (self-contained browser preview), .zip (PNG frame sequence).
"""

import base64
import io
import os
import shutil
import subprocess
import zipfile
from datetime import datetime

import numpy as np
from PIL import Image

from .paths import check_path
from .registry import LIMITS, PALETTES, ffmpeg_available

MAX_SIDE = LIMITS["width"][1]


def _clamp01(v):
    return np.clip(v, 0.0, 1.0)


def _hash01(xi, yi, seed):
    s = np.sin(xi * 127.1 + yi * 311.7 + seed * 74.7) * 43758.5453123
    return s - np.floor(s)


def _noise2(x, y, seed):
    xi = np.floor(x)
    yi = np.floor(y)
    xf = x - xi
    yf = y - yi
    u = xf * xf * (3.0 - 2.0 * xf)
    v = yf * yf * (3.0 - 2.0 * yf)
    n00 = _hash01(xi, yi, seed)
    n10 = _hash01(xi + 1.0, yi, seed)
    n01 = _hash01(xi, yi + 1.0, seed)
    n11 = _hash01(xi + 1.0, yi + 1.0, seed)
    return n00 + u * (n10 - n00) + v * (n01 - n00) + u * v * (n00 - n10 - n01 + n11)


def _fbm(x, y, seed, octaves=4):
    total = np.zeros_like(x, dtype=np.float64)
    amp = 0.5
    freq = 1.0
    norm = 0.0
    for _ in range(octaves):
        total = total + amp * _noise2(x * freq, y * freq, seed)
        norm += amp
        amp *= 0.5
        freq *= 2.03
    return total / norm


def _palette(name, t):
    stops = PALETTES.get(name, PALETTES["neon"])
    pos = np.array([s[0] for s in stops])
    cols = np.array([s[1] for s in stops], dtype=np.float64)
    t = np.clip(t, 0.0, 1.0)
    out = np.zeros(t.shape + (3,), dtype=np.float64)
    for i in range(len(stops) - 1):
        lo, hi = pos[i], pos[i + 1]
        span = max(hi - lo, 1e-9)
        w = np.clip((t - lo) / span, 0.0, 1.0)
        seg = w * w * (3.0 - 2.0 * w)
        c0, c1 = cols[i], cols[i + 1]
        active = (t >= lo) & (t <= hi)
        for ch in range(3):
            out[..., ch] = np.where(active, c0[ch] + seg * (c1[ch] - c0[ch]), out[..., ch])
    return out


def _grid(width, height):
    aspect = width / height
    xs = np.linspace(-aspect, aspect, width, dtype=np.float64)[None, :]
    ys = np.linspace(1.0, -1.0, height, dtype=np.float64)[:, None]
    return xs, ys


def _plasma(xs, ys, t, seed, params):
    q = _fbm(xs * 1.5 + t * 0.15, ys * 1.5, seed, 3)
    v = (
        np.sin(xs * 3.0 + 2.0 * q + t)
        + np.sin(ys * 3.0 - t * 1.3)
        + np.sin((xs + ys) * 2.5 + t * 0.7 + 3.0 * q)
        + 2.0 * _fbm(xs * 1.5 + seed, ys * 1.5, seed + 1, 3)
    )
    return _clamp01(0.5 + 0.11 * v)


def _fire(xs, ys, t, seed, params):
    intensity = float(params.get("intensity", 1.0))
    h = (1.0 - ys) * 0.5
    warp = _fbm(xs * 2.0, ys * 2.0 - t * 0.5, seed + 3, 3)
    n = _fbm(xs * 3.0 + 1.6 * warp, ys * 2.2 - t * 1.8, seed, 5)
    flame = h * intensity * 1.5 - np.abs(xs) * 0.3 + n * 0.85 - 0.5
    body = _clamp01(flame) ** 1.3
    embers = _clamp01(_fbm(xs * 9.0, ys * 9.0 - t * 3.0, seed + 9, 3) - 0.72) * 2.5 * h
    return _clamp01(body + embers * 0.6)


def _caustics(xs, ys, t, seed, params):
    q = _fbm(xs * 3.0, ys * 3.0 - t * 0.6, seed, 4)
    v = _fbm(xs * 3.0 + 2.0 * q, ys * 3.0 + t * 0.4, seed + 7, 4)
    ridges = (1.0 - np.abs(2.0 * v - 1.0)) ** 6.0
    depth = 0.35 + 0.65 * _clamp01((ys + 1.0) * 0.5 + 0.2)
    return _clamp01(ridges * 1.6 * depth)


def _starfield(xs, ys, t, seed, params):
    density = float(params.get("density", 1.0))
    sky = np.full_like(xs, 0.02)
    rng = np.random.default_rng(seed + 1)
    n_stars = int(160 * density)
    sx = rng.uniform(-1.0, 1.0, n_stars)
    sy = rng.uniform(-1.0, 1.0, n_stars)
    depth = rng.uniform(0.3, 1.0, n_stars)
    phase = rng.uniform(0.0, 2.0 * np.pi, n_stars)
    size = rng.uniform(0.0008, 0.004, n_stars)
    chunk = 32
    for start in range(0, n_stars, chunk):
        end = min(start + chunk, n_stars)
        dx = xs[..., None] - sx[None, None, start:end]
        dy = ys[..., None] - sy[None, None, start:end]
        d2 = dx * dx + dy * dy
        denom = size[None, None, start:end] * depth[None, None, start:end] ** 2
        tw = 0.55 + 0.45 * np.sin(t * (1.0 + depth[None, None, start:end]) + phase[None, None, start:end])
        glow = np.exp(-d2 / denom) * tw * depth[None, None, start:end]
        sky = np.maximum(sky, glow.max(axis=2))
    return _clamp01(sky)


def _nebula(xs, ys, t, seed, params):
    q = _fbm(xs * 2.0, ys * 2.0, seed, 5)
    r = _fbm(xs * 2.0 + 1.7 * q + 0.3 * t, ys * 2.0 + 1.7 * q - 0.2 * t, seed + 31, 5)
    stars = _clamp01(_fbm(xs * 24.0, ys * 24.0, seed + 77, 2) - 0.88) * 6.0
    return _clamp01(0.72 * r + 0.22 * q + stars * (1.0 - 0.5 * r))


def _tunnel(xs, ys, t, seed, params):
    r = np.sqrt(xs * xs + ys * ys) + 1e-6
    warp = 3.0 * _fbm(xs * 2.0, ys * 2.0, seed, 3)
    v = 0.5 + 0.5 * np.sin(9.0 * r - t * 3.0 + warp)
    depth = _clamp01(r * 1.6)
    fog = np.exp(-1.2 * _clamp01(r - 0.35))
    return _clamp01(v * depth * (0.55 + 0.45 * fog) + 0.25 * fog)


def _aurora(xs, ys, t, seed, params):
    stars = _clamp01(_fbm(xs * 30.0, ys * 30.0, seed + 21, 2) - 0.9) * 2.2
    band = 0.0
    for k in range(3):
        w = 1.5 * _fbm(xs * 1.2 + t * 0.25 + k * 0.35, np.zeros_like(xs) + k * 3.1, seed + k, 4) - 0.25
        center = w * 0.7 - 0.15 + k * 0.12
        band = band + np.exp(-((ys - center) ** 2) / (0.02 + 0.015 * (k + 1)))
    shimmer = 0.6 + 0.4 * _fbm(xs * 2.0 - t * 0.5, ys, seed + 11, 3)
    return _clamp01(band * shimmer * 0.55 + stars)


EVALUATORS = {
    "plasma": _plasma,
    "fire": _fire,
    "caustics": _caustics,
    "starfield": _starfield,
    "nebula": _nebula,
    "tunnel": _tunnel,
    "aurora": _aurora,
}

DEFAULT_PALETTE = {
    "plasma": "neon",
    "fire": "fire",
    "caustics": "ice",
    "starfield": "mono",
    "nebula": "sunset",
    "tunnel": "neon",
    "aurora": "aurora",
}


def render_frames(effect, width, height, frames, fps, seed, palette, speed, extra=None):
    if effect not in EVALUATORS:
        raise ValueError("unknown shader effect '%s'; expected one of %s" % (effect, ", ".join(sorted(EVALUATORS))))
    width = max(8, min(int(width), MAX_SIDE))
    height = max(8, min(int(height), MAX_SIDE))
    frames = max(1, min(int(frames), LIMITS["frames"][1]))
    fps = max(1, min(int(fps), LIMITS["fps"][1]))
    palette = palette or DEFAULT_PALETTE.get(effect, "neon")
    if palette not in PALETTES:
        raise ValueError("unknown palette '%s'; expected one of %s" % (palette, ", ".join(sorted(PALETTES))))
    extra = dict(extra or {})
    ss = max(1, min(int(extra.get("supersample") or 1), 2))
    dither = extra.get("dither", True) not in (False, 0, "0", None)
    fn = EVALUATORS[effect]
    xs, ys = _grid(width * ss, height * ss)
    rng = np.random.default_rng(seed + 12345)
    out = []
    for i in range(frames):
        t = (i / fps) * float(speed)
        field = _clamp01(fn(xs, ys, t, seed, extra))
        field = field + 0.18 * (field * field * (3.0 - 2.0 * field) - field)
        rgb = _palette(palette, _clamp01(field))
        if dither:
            rgb = rgb + rng.uniform(-0.5, 0.5, rgb.shape)
        frame = np.clip(rgb, 0, 255).astype(np.uint8)
        if ss > 1:
            frame = np.asarray(Image.fromarray(frame).resize((width, height), Image.LANCZOS))
        out.append(frame)
    return out, {"width": width, "height": height, "frames": frames, "fps": fps,
                 "palette": palette, "supersample": ss, "dither": dither}


def _write_gif(frames, fps, path):
    imgs = [Image.fromarray(f, mode="RGB") for f in frames]
    imgs[0].save(path, save_all=True, append_images=imgs[1:], duration=int(1000 / fps), loop=0, optimize=True)


def _write_mp4(frames, fps, path):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is not installed; use .gif, .png, .zip, or .html output instead")
    proc = subprocess.Popen(
        [ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", "%dx%d" % (frames[0].shape[1], frames[0].shape[0]), "-r", str(fps),
         "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", path],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    for f in frames:
        proc.stdin.write(f.tobytes())
    proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", "replace")
    proc.stderr.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg failed: %s" % err.strip())


def _write_html(frames, fps, path, effect):
    embedded = frames if len(frames) <= 64 else frames[:: int(np.ceil(len(frames) / 64))]
    uris = []
    for f in embedded:
        buf = io.BytesIO()
        Image.fromarray(f, mode="RGB").save(buf, format="PNG", optimize=True)
        uris.append("data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii"))
    delay = int(1000 / fps)
    doc = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>VFX Forge: %s</title>
<style>html,body{margin:0;height:100%%;background:#000;display:flex;align-items:center;justify-content:center}
img{max-width:96vw;max-height:96vh;image-rendering:auto}</style></head>
<body><img id="f" alt="%s"><script>
const frames=%s;let i=0;const el=document.getElementById("f");
(function loop(){el.src=frames[i];i=(i+1)%%frames.length;setTimeout(loop,%d);})();
</script></body></html>""" % (effect, effect, repr(uris), delay)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(doc)


def _write_zip(frames, path):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for i, f in enumerate(frames):
            buf = io.BytesIO()
            Image.fromarray(f, mode="RGB").save(buf, format="PNG")
            zf.writestr("frame_%04d.png" % i, buf.getvalue())


def _default_out(effect):
    os.makedirs("vfx_out", exist_ok=True)
    return os.path.abspath(os.path.join("vfx_out", "%s_%s" % (effect, datetime.now().strftime("%Y%m%d_%H%M%S_%f"))))


def render(effect, **kwargs):
    frames, meta = render_frames(
        effect,
        kwargs.get("width", 480),
        kwargs.get("height", 480),
        kwargs.get("frames", 24),
        kwargs.get("fps", 12),
        kwargs.get("seed", 0),
        kwargs.get("palette"),
        kwargs.get("speed", 1.0),
        {k: v for k, v in kwargs.items() if k in ("intensity", "density", "supersample", "dither")},
    )
    out = check_path(kwargs.get("out"), "output path")
    ext = None
    if out:
        out = os.path.abspath(out)
        base, ext = os.path.splitext(out)
        ext = ext.lower()
        if ext in (".png",) and meta["frames"] > 1:
            raise ValueError("multi-frame shader output needs .gif/.mp4/.html/.zip; use --frames 1 for .png")
    else:
        ext = ".png" if meta["frames"] == 1 else ".gif"
        out = _default_out(effect) + ext
    os.makedirs(os.path.dirname(out), exist_ok=True)
    if ext == ".png":
        Image.fromarray(frames[0], mode="RGB").save(out, optimize=True)
    elif ext == ".gif":
        _write_gif(frames, meta["fps"], out)
    elif ext == ".mp4":
        _write_mp4(frames, meta["fps"], out)
    elif ext == ".html":
        _write_html(frames, meta["fps"], out, effect)
    elif ext == ".zip":
        _write_zip(frames, out)
    else:
        raise ValueError("unsupported shader output extension '%s'; use .png/.gif/.mp4/.html/.zip" % ext)
    size = os.path.getsize(out)
    return {
        "backend": "shader",
        "effect": effect,
        "path": out,
        "format": ext.lstrip("."),
        "bytes": size,
        "duration_ms": int(1000 * meta["frames"] / meta["fps"]),
        **meta,
        "ffmpeg": ffmpeg_available(),
    }
