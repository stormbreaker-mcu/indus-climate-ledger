"""Video effects backend: applies per-frame effects to GIFs, images, and videos.

Native path (numpy + Pillow) handles .gif, .png, .jpg inputs and writes .gif
or PNG frame sequences. When ffmpeg is installed, .mp4/.webm/.mov inputs are
decoded through a rawvideo pipe and output can be re-encoded to .mp4.
"""

import os
import shutil
import subprocess
from datetime import datetime

import numpy as np
from PIL import Image, ImageFilter

from .paths import check_path
from .registry import ffmpeg_available

VIDEO_EXTS = {".mp4", ".webm", ".mov", ".avi", ".mkv", ".m4v"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp"}
MAX_FRAMES = 600
MAX_SIDE = 1920


def load_frames(path):
    if not os.path.isfile(path):
        raise FileNotFoundError("input not found: %s" % path)
    ext = os.path.splitext(path)[1].lower()
    if ext == ".gif":
        with Image.open(path) as im:
            durations = []
            frames = []
            try:
                while True:
                    durations.append(im.info.get("duration", 83))
                    frames.append(im.convert("RGB").copy())
                    im.seek(im.tell() + 1)
            except EOFError:
                pass
            total = sum(durations) or 1
            fps = max(1, int(round(1000.0 * len(frames) / total)))
            return frames, fps
    if ext in IMAGE_EXTS:
        return [Image.open(path).convert("RGB")], 1
    if ext in VIDEO_EXTS:
        return _decode_video(path)
    raise ValueError("unsupported input '%s'; use .gif, .png/.jpg, or a video file with ffmpeg installed" % ext)


def _decode_video(path):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is required for %s input; install it or supply a .gif instead" % os.path.splitext(path)[1])
    probe = subprocess.run(
        [shutil.which("ffprobe") or "ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height,r_frame_rate,nb_frames", "-of", "default=noprint_wrappers=1", path],
        capture_output=True, text=True)
    info = {}
    for line in probe.stdout.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            info[k.strip()] = v.strip()
    width = int(info.get("width", 0) or 0)
    height = int(info.get("height", 0) or 0)
    if not width or not height:
        raise RuntimeError("could not probe video dimensions for %s" % path)
    rate = info.get("r_frame_rate", "12/1")
    try:
        num, den = rate.split("/")
        fps = max(1, int(round(float(num) / float(den or 1))))
    except ValueError:
        fps = 12
    proc = subprocess.Popen(
        [ffmpeg, "-loglevel", "error", "-i", path, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    frame_bytes = width * height * 3
    frames = []
    while len(frames) < MAX_FRAMES:
        buf = proc.stdout.read(frame_bytes)
        if len(buf) < frame_bytes:
            break
        frames.append(np.frombuffer(buf, dtype=np.uint8).reshape(height, width, 3))
    proc.stdout.close()
    proc.wait()
    if not frames:
        raise RuntimeError("ffmpeg produced no frames for %s" % path)
    return frames, fps


def _to_u8(a):
    return np.clip(a, 0, 255).astype(np.uint8)


def _rgb_to_hsv(rgb):
    rgbf = rgb.astype(np.float64) / 255.0
    r, g, b = rgbf[..., 0], rgbf[..., 1], rgbf[..., 2]
    maxc = np.max(rgbf, axis=-1)
    minc = np.min(rgbf, axis=-1)
    v = maxc
    delta = maxc - minc
    s = np.where(maxc > 0, delta / np.maximum(maxc, 1e-12), 0)
    rc = np.where(delta > 0, (maxc - r) / np.maximum(delta, 1e-12), 0)
    gc = np.where(delta > 0, (maxc - g) / np.maximum(delta, 1e-12), 0)
    bc = np.where(delta > 0, (maxc - b) / np.maximum(delta, 1e-12), 0)
    h = np.where(maxc == r, bc - gc, np.where(maxc == g, 2.0 + rc - bc, 4.0 + gc - rc))
    h = (h / 6.0) % 1.0
    h = np.where(delta == 0, 0.0, h)
    return h, s, v


def _hsv_to_rgb(h, s, v):
    i = np.floor(h * 6.0)
    f = h * 6.0 - i
    p = v * (1.0 - s)
    q = v * (1.0 - s * f)
    t = v * (1.0 - s * (1.0 - f))
    i = i.astype(int) % 6
    r = np.choose(i, [v, q, p, p, t, v])
    g = np.choose(i, [t, v, v, q, p, p])
    b = np.choose(i, [p, p, t, v, v, q])
    return np.stack([r, g, b], axis=-1) * 255.0


class _EffectState:
    def __init__(self):
        self.accumulator = None


def apply_effect(name, frame_u8, index, strength, seed, state):
    if name == "glow":
        img = Image.fromarray(frame_u8)
        radius = max(1.0, 5.0 * strength)
        blurred = np.asarray(img.filter(ImageFilter.GaussianBlur(radius)), dtype=np.float64)
        base = frame_u8.astype(np.float64)
        out = 255.0 - (255.0 - base) * (255.0 - blurred * 0.9) / 255.0
        return _to_u8(out)

    if name == "chromatic_aberration":
        shift = max(1, int(round(strength)))
        out = frame_u8.astype(np.float64).copy()
        out[..., 0] = np.roll(frame_u8[..., 0], shift, axis=1)
        out[..., 2] = np.roll(frame_u8[..., 2], -shift, axis=1)
        return _to_u8(out)

    if name == "vhs":
        rng = np.random.default_rng(seed + index)
        out = frame_u8.astype(np.float64).copy()
        off = max(1, int(round(2 * strength)))
        out[..., 0] = np.roll(out[..., 0], off, axis=1)
        out[..., 2] = np.roll(out[..., 2], -off, axis=1)
        wob = int(round(3 * strength * np.sin(index * 0.7)))
        out = np.roll(out, wob, axis=0)
        scan = (np.arange(out.shape[0]) % 3 == 0)[:, None, None]
        out = np.where(scan, out * 0.7, out)
        out = out + rng.normal(0, 9 * strength, out.shape)
        return _to_u8(out)

    if name == "echo_trails":
        decay = 0.55 + 0.3 * min(strength, 2.0) / 2.0
        f = frame_u8.astype(np.float64)
        if state.accumulator is None:
            state.accumulator = f.copy()
        else:
            state.accumulator = state.accumulator * decay + f * (1.0 - decay)
        return _to_u8(state.accumulator)

    if name == "pixelate":
        h, w = frame_u8.shape[:2]
        block = max(2, int(round(2 + 18 * strength)))
        small = Image.fromarray(frame_u8).resize((max(1, w // block), max(1, h // block)), Image.NEAREST)
        return np.asarray(small.resize((w, h), Image.NEAREST))

    if name == "vignette":
        h, w = frame_u8.shape[:2]
        ys = np.linspace(-1, 1, h)[:, None]
        xs = np.linspace(-1, 1, w)[None, :]
        d = np.sqrt(xs * xs + ys * ys) / np.sqrt(2.0)
        mask = 1.0 - strength * 0.8 * np.clip(d, 0, 1) ** 2.2
        return _to_u8(frame_u8.astype(np.float64) * mask[..., None])

    if name == "hue_rotate":
        h, s, v = _rgb_to_hsv(frame_u8)
        h = (h + (strength % 1.0)) % 1.0
        return _to_u8(_hsv_to_rgb(h, s, v))

    if name == "film_grain":
        rng = np.random.default_rng(seed + index * 7919)
        noise = rng.normal(0, 22 * strength, frame_u8.shape)
        return _to_u8(frame_u8.astype(np.float64) + noise)

    raise ValueError("unknown video effect '%s'" % name)


def _encode_gif(frames, fps, path):
    imgs = [Image.fromarray(f, mode="RGB") for f in frames]
    imgs[0].save(path, save_all=True, append_images=imgs[1:], duration=int(1000 / fps), loop=0, optimize=True)


def _encode_mp4(frames, fps, path):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is not installed; write .gif or PNG frames instead")
    h, w = frames[0].shape[:2]
    proc = subprocess.Popen(
        [ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
         "-s", "%dx%d" % (w, h), "-r", str(fps), "-i", "-",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", path],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    for f in frames:
        proc.stdin.write(np.ascontiguousarray(f).tobytes())
    proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", "replace")
    proc.stderr.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg failed: %s" % err.strip())


def _default_out(effect, ext):
    os.makedirs("vfx_out", exist_ok=True)
    return os.path.abspath(os.path.join("vfx_out", "%s_%s%s" % (effect, datetime.now().strftime("%Y%m%d_%H%M%S_%f"), ext)))


def grade_frames(frames, recipe):
    lift = np.asarray(recipe.get("lift", [0.0, 0.0, 0.0]), dtype=np.float64)
    gamma = np.asarray(recipe.get("gamma", [1.0, 1.0, 1.0]), dtype=np.float64)
    gain = np.asarray(recipe.get("gain", [1.0, 1.0, 1.0]), dtype=np.float64)
    saturation = float(recipe.get("saturation", 1.0))
    blend = float(recipe.get("strength", 1.0))
    out = []
    for f in frames:
        original = (f if isinstance(f, np.ndarray) else np.asarray(f, dtype=np.uint8)).astype(np.float64) / 255.0
        rgb = np.clip(lift + gain * original, 0.0, 1.0)
        rgb = np.power(rgb, 1.0 / np.maximum(gamma, 1e-6))
        luma = (0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2])[..., None]
        rgb = np.clip(luma + (rgb - luma) * saturation, 0.0, 1.0)
        rgb = original * (1.0 - blend) + rgb * blend
        out.append(_to_u8(rgb * 255.0))
    return out


def finish(input_path, post_effect, recipe=None, strength=1.0, seed=0, out=None, grain=0.18, vignette=0.22):
    input_path = check_path(input_path, "input path")
    frames, fps = load_frames(input_path)
    if len(frames) > MAX_FRAMES:
        frames = frames[:MAX_FRAMES]
    arrs = [f if isinstance(f, np.ndarray) else np.asarray(f, dtype=np.uint8) for f in frames]
    if arrs[0].shape[0] > MAX_SIDE or arrs[0].shape[1] > MAX_SIDE:
        scale = MAX_SIDE / max(arrs[0].shape[0], arrs[0].shape[1])
        new_size = (int(arrs[0].shape[1] * scale), int(arrs[0].shape[0] * scale))
        arrs = [np.asarray(Image.fromarray(a).resize(new_size, Image.LANCZOS)) for a in arrs]
    steps = []
    if post_effect:
        from .registry import EFFECTS
        if post_effect not in EFFECTS["video"]:
            raise ValueError("unknown video effect '%s'; expected one of %s" % (post_effect, ", ".join(sorted(EFFECTS["video"]))))
        state = _EffectState()
        arrs = [apply_effect(post_effect, a, i, float(strength), int(seed), state) for i, a in enumerate(arrs)]
        steps.append("post:%s" % post_effect)
    if recipe:
        arrs = grade_frames(arrs, recipe)
        steps.append("grade:%s" % recipe.get("look", "custom"))
    if grain and grain > 0:
        for i in range(len(arrs)):
            rng = np.random.default_rng(seed * 31 + i * 7919 + 4241)
            arrs[i] = _to_u8(arrs[i].astype(np.float64) + rng.normal(0, 9.0 * float(grain), arrs[i].shape))
        steps.append("grain")
    if vignette and vignette > 0:
        h, w = arrs[0].shape[:2]
        ys = np.linspace(-1, 1, h)[:, None]
        xs = np.linspace(-1, 1, w)[None, :]
        d = np.clip(np.sqrt(xs * xs + ys * ys) / np.sqrt(2.0), 0, 1)
        mask = (1.0 - float(vignette) * 0.8 * d ** 2.2)[..., None]
        arrs = [_to_u8(a.astype(np.float64) * mask) for a in arrs]
        steps.append("vignette")
    out_path, ext, frames_out = _save(arrs, fps, out, "finish")
    return {
        "backend": "video",
        "effect": post_effect or "none",
        "finish": steps,
        "input": os.path.abspath(input_path),
        "path": out_path,
        "format": ext,
        "frames": len(frames_out),
        "fps": fps,
        "bytes": _size(out_path, ext),
        "ffmpeg": ffmpeg_available(),
    }


def _save(out_frames, fps, out, effect):
    out = check_path(out, "output path")
    if out:
        out = os.path.abspath(out)
        if out.endswith(os.sep) or os.path.isdir(out):
            ext = "frames"
        else:
            ext = os.path.splitext(out)[1].lower().lstrip(".")
            if ext not in ("gif", "mp4", "m4v", "mov", "webm", "png", "jpg", "jpeg"):
                ext = "frames"
    else:
        ext = "gif"
        out = _default_out(effect, ".gif")
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    if ext == "gif":
        _encode_gif(out_frames, fps, out)
    elif ext in ("mp4", "m4v", "mov", "webm"):
        _encode_mp4(out_frames, fps, out)
    elif ext in ("png", "jpg", "jpeg", "frames"):
        os.makedirs(out, exist_ok=True)
        for i, f in enumerate(out_frames):
            Image.fromarray(f, mode="RGB").save(os.path.join(out, "frame_%04d.png" % i))
    else:
        raise ValueError("unsupported output extension '.%s'; use .gif, .mp4, or a directory for PNG frames" % ext)
    return out, ext, out_frames


def _size(out, ext):
    if ext in ("png", "jpg", "jpeg", "frames"):
        return sum(os.path.getsize(os.path.join(out, n)) for n in os.listdir(out))
    return os.path.getsize(out)


def apply(input_path, effect, strength=1.0, seed=0, out=None):
    from .registry import EFFECTS
    input_path = check_path(input_path, "input path")
    if effect not in EFFECTS["video"]:
        raise ValueError("unknown video effect '%s'; expected one of %s" % (effect, ", ".join(sorted(EFFECTS["video"]))))
    frames, fps = load_frames(input_path)
    if len(frames) > MAX_FRAMES:
        frames = frames[:MAX_FRAMES]
    arrs = [f if isinstance(f, np.ndarray) else np.asarray(f, dtype=np.uint8) for f in frames]
    if arrs[0].shape[0] > MAX_SIDE or arrs[0].shape[1] > MAX_SIDE:
        scale = MAX_SIDE / max(arrs[0].shape[0], arrs[0].shape[1])
        new_size = (int(arrs[0].shape[1] * scale), int(arrs[0].shape[0] * scale))
        arrs = [np.asarray(Image.fromarray(a).resize(new_size, Image.LANCZOS)) for a in arrs]
    state = _EffectState()
    out_frames = [apply_effect(effect, a, i, float(strength), int(seed), state) for i, a in enumerate(arrs)]
    out_path, ext, out_frames = _save(out_frames, fps, out, effect)

    return {
        "backend": "video",
        "effect": effect,
        "input": os.path.abspath(input_path),
        "path": out_path,
        "format": ext,
        "frames": len(out_frames),
        "fps": fps,
        "bytes": _size(out_path, ext),
        "ffmpeg": ffmpeg_available(),
    }
