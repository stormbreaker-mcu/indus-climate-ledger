"""Central effect registry and shared parameter/schema helpers.

Every effect is described as a JSON-serializable dict so agents can discover
the full catalog (`vfx list`) and per-effect parameter contracts (`vfx info`).
"""

import shutil

BACKENDS = ("shader", "motion", "video")

PALETTES = {
    "fire": [(0.0, (0, 0, 0)), (0.35, (120, 10, 5)), (0.6, (230, 80, 10)), (0.85, (255, 190, 40)), (1.0, (255, 250, 220))],
    "ice": [(0.0, (2, 6, 24)), (0.4, (10, 60, 130)), (0.75, (80, 190, 235)), (1.0, (240, 252, 255))],
    "neon": [(0.0, (5, 0, 20)), (0.35, (120, 0, 160)), (0.65, (255, 0, 140)), (0.85, (0, 230, 255)), (1.0, (255, 255, 255))],
    "aurora": [(0.0, (0, 4, 12)), (0.3, (0, 80, 70)), (0.55, (0, 210, 150)), (0.8, (90, 240, 190)), (1.0, (220, 255, 245))],
    "sunset": [(0.0, (10, 5, 30)), (0.35, (120, 20, 90)), (0.6, (235, 70, 60)), (0.85, (255, 160, 60)), (1.0, (255, 235, 180))],
    "mono": [(0.0, (0, 0, 0)), (1.0, (255, 255, 255))],
}

LIMITS = {
    "width": (8, 1920),
    "height": (8, 1920),
    "frames": (1, 600),
    "fps": (1, 60),
    "duration_ms": (100, 60000),
    "count": (1, 64),
}


def ffmpeg_exe():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        return None


def ffmpeg_available():
    return ffmpeg_exe() is not None


def param(name, ptype, default, description, minimum=None, maximum=None, enum=None):
    p = {"name": name, "type": ptype, "default": default, "description": description}
    if minimum is not None:
        p["minimum"] = minimum
    if maximum is not None:
        p["maximum"] = maximum
    if enum is not None:
        p["enum"] = enum
    return p


def _shader_out_param():
    return param("out", "string", None, "Output file path. Extension decides format: .png (single frame), .gif (animation), .mp4 (needs ffmpeg), .html (self-contained browser preview), or .zip (frame sequence). Defaults to ./vfx_out/<effect>_<id>.<gif>")


def _common_render_params(extra=None):
    params = [
        param("effect", "string", None, "Effect name from `vfx list`."),
        param("width", "integer", 480, "Output width in pixels.", *LIMITS["width"]),
        param("height", "integer", 480, "Output height in pixels.", *LIMITS["height"]),
        param("frames", "integer", 24, "Number of frames to render (1 = still image).", *LIMITS["frames"]),
        param("fps", "integer", 12, "Playback frame rate.", *LIMITS["fps"]),
        param("seed", "integer", 0, "Deterministic random seed."),
        param("speed", "number", 1.0, "Animation speed multiplier.", 0.1, 10.0),
        param("palette", "string", None, "Color palette name.", enum=sorted(PALETTES)),
        param("supersample", "integer", 1, "Anti-aliasing quality: 2 renders at 2x resolution and downsamples.", 1, 2),
        param("dither", "boolean", True, "Dither output to prevent color banding."),
    ]
    if extra:
        params.extend(extra)
    params.append(_shader_out_param())
    return params


def _motion_params(extra=None):
    params = [
        param("effect", "string", None, "Effect name from `vfx list`."),
        param("width", "integer", 512, "Canvas width in px.", *LIMITS["width"]),
        param("height", "integer", 512, "Canvas height in px.", *LIMITS["height"]),
        param("duration_ms", "integer", 2000, "Loop duration in milliseconds.", *LIMITS["duration_ms"]),
        param("fps", "integer", 30, "Animation frame rate.", *LIMITS["fps"]),
        param("color", "string", "#00e5ff", "Primary color as #RRGGBB."),
        param("background", "string", "#000000", "Background color as #RRGGBB."),
        param("count", "integer", 6, "Element count (orbit dots, particles).", *LIMITS["count"]),
        param("seed", "integer", 0, "Deterministic random seed."),
        param("format", "string", "lottie", "Output format.", enum=["lottie", "svg", "html"]),
        param("out", "string", None, "Output file path. Defaults to ./vfx_out/<effect>_<id>.<json|svg|html>."),
    ]
    if extra:
        params.extend(extra)
    return params


def _video_params():
    return [
        param("input", "string", None, "Input media: .gif, .png/.jpg, or video (.mp4/.webm/.mov) when ffmpeg is installed."),
        param("effect", "string", None, "Effect name from `vfx list`."),
        param("strength", "number", 1.0, "Effect intensity.", 0.0, 10.0),
        param("seed", "integer", 0, "Deterministic random seed."),
        param("out", "string", None, "Output file path: .gif, .mp4 (needs ffmpeg), or directory path ending with / for PNG frames. Defaults to ./vfx_out/<effect>_<id>.gif"),
    ]


def list_effects(backend=None):
    if backend and backend not in BACKENDS:
        raise ValueError("unknown backend '%s'; expected one of %s" % (backend, ", ".join(BACKENDS)))
    result = {}
    for bk, effects in EFFECTS.items():
        if backend and bk != backend:
            continue
        result[bk] = {name: meta["description"] for name, meta in effects.items()}
    return result


def describe_effect(backend, name):
    if backend not in BACKENDS:
        raise ValueError("unknown backend '%s'; expected one of %s" % (backend, ", ".join(BACKENDS)))
    if name not in EFFECTS[backend]:
        raise ValueError("unknown %s effect '%s'; expected one of %s" % (backend, name, ", ".join(EFFECTS[backend])))
    entry = EFFECTS[backend][name]
    return {
        "backend": backend,
        "effect": name,
        "description": entry["description"],
        "params": entry["params"],
    }


def filter_known(backend, effect, given):
    if effect not in EFFECTS[backend]:
        raise ValueError("unknown %s effect '%s'; expected one of %s" % (backend, effect, ", ".join(EFFECTS[backend])))
    known = {p["name"] for p in EFFECTS[backend][effect]["params"]}
    return {k: v for k, v in given.items() if k in known}


def validate_params(backend, name, given):
    spec = describe_effect(backend, name)
    known = {p["name"]: p for p in spec["params"]}
    unknown = sorted(set(given) - set(known))
    if unknown:
        raise ValueError("unknown parameter(s) for %s/%s: %s" % (backend, name, ", ".join(unknown)))
    cleaned = {}
    for pname, p in known.items():
        if pname in given and given[pname] is not None:
            cleaned[pname] = given[pname]
        else:
            cleaned[pname] = p["default"]
    for pname, p in known.items():
        val = cleaned[pname]
        if val is None:
            continue
        if p["type"] == "integer":
            val = int(val)
        elif p["type"] == "number":
            val = float(val)
        elif p["type"] == "boolean":
            if isinstance(val, str):
                low = val.strip().lower()
                val = low not in ("0", "false", "no", "off", "")
            else:
                val = bool(val)
        elif p["type"] == "string":
            val = str(val)
        if "enum" in p and val not in p["enum"]:
            raise ValueError("parameter '%s' must be one of %s, got '%s'" % (pname, ", ".join(map(str, p["enum"])), val))
        if "minimum" in p and val < p["minimum"]:
            raise ValueError("parameter '%s' must be >= %s, got %s" % (pname, p["minimum"], val))
        if "maximum" in p and val > p["maximum"]:
            raise ValueError("parameter '%s' must be <= %s, got %s" % (pname, p["maximum"], val))
        cleaned[pname] = val
    cleaned.pop("effect", None)
    return cleaned


EFFECTS = {
    "shader": {
        "plasma": {
            "description": "Classic flowing plasma field of interference waves.",
            "params": _common_render_params(),
        },
        "fire": {
            "description": "Turbulent fire rising from the bottom edge.",
            "params": _common_render_params([
                param("intensity", "number", 1.0, "Flame height/intensity multiplier.", 0.2, 3.0),
            ]),
        },
        "caustics": {
            "description": "Underwater light caustics on a rippled surface.",
            "params": _common_render_params(),
        },
        "starfield": {
            "description": "Twinkling stars in layered depth planes.",
            "params": _common_render_params([
                param("density", "number", 1.0, "Star density multiplier.", 0.1, 5.0),
            ]),
        },
        "nebula": {
            "description": "Domain-warped fractal nebula clouds.",
            "params": _common_render_params(),
        },
        "tunnel": {
            "description": "Hypnotic concentric tunnel rings with noise warp.",
            "params": _common_render_params(),
        },
        "aurora": {
            "description": "Banding aurora curtains across a dark sky.",
            "params": _common_render_params(),
        },
    },
    "motion": {
        "pulse": {
            "description": "A shape that scales up and down rhythmically.",
            "params": _motion_params(),
        },
        "bounce": {
            "description": "A ball bouncing with squash and stretch.",
            "params": _motion_params(),
        },
        "orbit": {
            "description": "Dots orbiting a center point with a trail.",
            "params": _motion_params(),
        },
        "spin": {
            "description": "A rounded bar spinning around its center.",
            "params": _motion_params(),
        },
        "shake": {
            "description": "A shape jittering chaotically (seeded).",
            "params": _motion_params(),
        },
        "blink": {
            "description": "A shape fading in and out.",
            "params": _motion_params(),
        },
        "drift": {
            "description": "A field of particles drifting upward and fading.",
            "params": _motion_params(),
        },
        "typewriter": {
            "description": "Text revealed character by character.",
            "params": _motion_params([
                param("text", "string", "Hello, World!", "Text to reveal."),
                param("font_size", "integer", 48, "Font size in px.", 8, 400),
            ]),
        },
    },
    "video": {
        "glow": {
            "description": "Soft bloom/glow blended over bright areas.",
            "params": _video_params(),
        },
        "chromatic_aberration": {
            "description": "RGB channel separation for a lens-fringe look.",
            "params": _video_params(),
        },
        "vhs": {
            "description": "Analog tape artifacts: scanlines, wobble, channel noise.",
            "params": _video_params(),
        },
        "echo_trails": {
            "description": "Decaying motion trails accumulated over previous frames.",
            "params": _video_params(),
        },
        "pixelate": {
            "description": "Mosaic pixelation of the whole frame.",
            "params": _video_params(),
        },
        "vignette": {
            "description": "Darkened rounded-frame vignette.",
            "params": _video_params(),
        },
        "hue_rotate": {
            "description": "Rotates all hues by a configurable angle.",
            "params": _video_params(),
        },
        "film_grain": {
            "description": "Seeded per-frame gaussian grain.",
            "params": _video_params(),
        },
    },
}
