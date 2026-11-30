"""Motion-graphics backend: emits Lottie JSON, animated SVG, or self-contained HTML.

Effects are defined once as keyframe models, then serialized to every format.
"""

import colorsys
import math
import os
import random
from datetime import datetime

from .paths import check_path
from .registry import LIMITS

EASING_IN = {"i": {"x": [0.5], "y": [1]}, "o": {"x": [0.5], "y": [0]}}
LINEAR = {"i": {"x": [0.5], "y": [0.5]}, "o": {"x": [0.5], "y": [0.5]}}


def _hex_to_rgb01(hexcolor):
    hexcolor = hexcolor.lstrip("#")
    if len(hexcolor) != 6:
        raise ValueError("color must be #RRGGBB, got '%s'" % hexcolor)
    return tuple(int(hexcolor[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def _kf(t, values, easing=None):
    kf = {"t": t, "s": values}
    kf.update(easing or LINEAR)
    return kf


def _animated(props):
    return {"a": 1, "k": props}


def _static(value):
    return {"a": 0, "k": value}


def _shape_layer(name, frames, shape_items, transform):
    ks = {
        "o": transform.get("o", _static(100)),
        "r": transform.get("r", _static(0)),
        "p": transform.get("p", _static([0, 0, 0])),
        "a": _static([0, 0, 0]),
        "s": transform.get("s", _static([100, 100, 100])),
    }
    return {
        "ddd": 0, "ind": transform["ind"], "ty": 4, "nm": name, "sr": 1,
        "ks": ks, "ao": 0,
        "shapes": [{
            "ty": "gr", "nm": name + "_group",
            "it": shape_items + [{
                "ty": "tr", "p": _static([0, 0]), "a": _static([0, 0]),
                "s": _static([100, 100]), "r": _static(0), "o": _static(100),
                "sk": _static(0), "sa": _static(0),
            }],
        }],
        "ip": transform.get("ip", 0), "op": transform.get("op", frames),
        "st": 0, "bm": 0,
    }


def _fill_layer(color):
    r, g, b = _hex_to_rgb01(color)
    return {"ty": "fl", "c": _static([r, g, b, 1.0]), "o": _static(100), "r": 1}


def _ellipse(w, h, pos=None):
    return {"ty": "el", "p": _static(pos or [0, 0]), "s": _static([w, h])}


def _rect(w, h, radius=0):
    return {"ty": "rc", "p": _static([0, 0]), "s": _static([w, h]), "r": _static(radius)}


def _ellipse_layer(ind, name, color, size, pos, opacity=None, scale=None, frames=None):
    return _shape_layer(
        name, frames or 1,
        [_ellipse(size, size), _fill_layer(color)],
        {"ind": ind, "p": pos, "o": opacity or _static(100), "s": scale or _static([100, 100, 100])},
    )


def _text_layer(ind, text, frames, width, color, font_size, ip, op):
    r, g, b = _hex_to_rgb01(color)
    return {
        "ddd": 0, "ind": ind, "ty": 5, "nm": "text", "sr": 1,
        "ks": {"o": _static(100), "r": _static(0), "p": _static([width / 2, 0, 0]),
               "a": _static([0, 0, 0]), "s": _static([100, 100, 100])},
        "ao": 0,
        "t": {
            "d": {"k": [{
                "s": {"s": font_size, "f": "RobotoMono-Regular", "t": text, "j": 2,
                      "tr": 0, "lh": int(font_size * 1.4), "ls": 0, "fc": [r, g, b]},
                "t": 0,
            }]},
            "p": {},
        },
        "ip": ip, "op": op, "st": 0, "bm": 0,
    }


def _loop_keyframes(frames, pairs, easing=None):
    return [_kf(t, v, easing) for t, v in pairs] + [_kf(frames, pairs[0][1], easing)]


def build_layers(effect, w, h, frames, color, background, count, seed, extra):
    rng = random.Random(seed)
    cx, cy = w / 2, h / 2
    layers = []

    if effect == "pulse":
        size = min(w, h) * 0.35
        scale_pairs = [(0, [100, 100, 100]), (frames / 2, [140, 140, 100]), (frames, [100, 100, 100])]
        op_pairs = [(0, [100]), (frames / 2, [55]), (frames, [100])]
        layers.append(_ellipse_layer(1, "pulse", color, size, _static([cx, cy, 0]),
                                     opacity=_animated(_loop_keyframes(frames, op_pairs)),
                                     scale=_animated(_loop_keyframes(frames, scale_pairs)), frames=frames))
        layers.append(_shape_layer("halo", frames, [_ellipse(size * 1.9, size * 1.9), _fill_layer(background)],
                                   {"ind": 2, "p": _static([cx, cy, 0]), "o": _static(25)}))

    elif effect == "bounce":
        size = min(w, h) * 0.16
        floor = h * 0.82
        peak = h * 0.18
        pos_pairs = [(0, [cx, floor, 0]), (frames / 2, [cx, peak, 0]), (frames, [cx, floor, 0])]
        squash_pairs = [(0, [118, 82, 100]), (int(frames * 0.15), [100, 100, 100]),
                        (frames / 2, [92, 108, 100]), (int(frames * 0.85), [100, 100, 100]), (frames, [118, 82, 100])]
        layers.append(_ellipse_layer(1, "ball", color, size * 2, _animated(_loop_keyframes(frames, pos_pairs, EASING_IN)),
                                     scale=_animated(_loop_keyframes(frames, squash_pairs)), frames=frames))
        layers.append(_shape_layer("ground", frames, [_rect(w * 0.7, 4, 2), _fill_layer(color)],
                                   {"ind": 2, "p": _static([cx, floor + size + 8, 0]), "o": _static(60)}))

    elif effect == "orbit":
        size = min(w, h) * 0.05
        rx, ry = w * 0.32, h * 0.32
        steps = max(count, 8)
        pos_pairs = []
        for s in range(steps + 1):
            ang = 2 * math.pi * s / steps
            pos_pairs.append((frames * s / steps, [cx + rx * math.cos(ang), cy + ry * math.sin(ang), 0]))
        for i in range(max(1, count // 2)):
            ang = 2 * math.pi * i / max(1, count // 2)
            px, py = cx + rx * math.cos(ang), cy + ry * math.sin(ang)
            layers.append(_shape_layer("trail_%d" % i, frames, [_ellipse(size * 0.6, size * 0.6), _fill_layer(color)],
                                       {"ind": i + 2, "p": _static([px, py, 0]), "o": _static(30)}))
        layers.append(_ellipse_layer(1, "orbiter", color, size * 2, _animated(_loop_keyframes(frames, pos_pairs)), frames=frames))
        layers.append(_shape_layer("core", frames, [_ellipse(size, size), _fill_layer(background)],
                                   {"ind": 0, "p": _static([cx, cy, 0]), "o": _static(100)}))

    elif effect == "spin":
        bar_w, bar_h = w * 0.55, h * 0.08
        rot_pairs = [(0, [0]), (frames, [360])]
        layers.append(_shape_layer("bar", frames, [_rect(bar_w, bar_h, bar_h / 2), _fill_layer(color)],
                                   {"ind": 1, "p": _static([cx, cy, 0]), "r": _animated(_loop_keyframes(frames, rot_pairs, LINEAR))}))

    elif effect == "shake":
        size = min(w, h) * 0.3
        pos_pairs = []
        for s in range(8):
            pos_pairs.append((frames * s / 8, [cx + rng.uniform(-w * 0.06, w * 0.06),
                                               cy + rng.uniform(-h * 0.06, h * 0.06), 0]))
        layers.append(_ellipse_layer(1, "jitter", color, size, _animated(_loop_keyframes(frames, pos_pairs)), frames=frames))

    elif effect == "blink":
        size = min(w, h) * 0.35
        op_pairs = [(0, [100]), (frames / 2, [5]), (frames, [100])]
        layers.append(_ellipse_layer(1, "blinker", color, size, _static([cx, cy, 0]),
                                     opacity=_animated(_loop_keyframes(frames, op_pairs)), frames=frames))

    elif effect == "drift":
        r_base = min(w, h) * 0.03
        for i in range(count):
            px = rng.uniform(w * 0.08, w * 0.92)
            start_y = h * rng.uniform(0.85, 1.0)
            rise = h * rng.uniform(0.5, 0.9)
            delay = int(frames * i / max(1, count))
            span = max(int(frames * 0.6), frames - delay, 2)
            end_y = start_y - rise
            end_x = px + rng.uniform(-w * 0.08, w * 0.08)
            pos_pairs = [(0, [px, start_y, 0]), (span, [end_x, end_y, 0])]
            op_pairs = [(0, [0]), (int(span * 0.2), [90]), (span, [0])]
            layer = _ellipse_layer(i + 1, "particle_%d" % i, color, r_base * 2,
                                   _animated(_loop_keyframes(span, pos_pairs)),
                                   opacity=_animated(_loop_keyframes(span, op_pairs)),
                                   frames=span)
            layer["ip"] = delay
            layer["op"] = frames
            layers.append(layer)

    elif effect == "typewriter":
        text = str(extra.get("text", "Hello, World!"))
        font_size = int(extra.get("font_size", 48))
        reveal = max(1, frames)
        for i in range(1, len(text) + 1):
            ip = int(reveal * (i - 1) / len(text))
            op = int(reveal * i / len(text)) if i < len(text) else frames
            op = max(op, ip + 1)
            layers.append(_text_layer(i, text[:i], frames, w, color, font_size, ip, op))
    else:
        raise ValueError("unknown motion effect '%s'" % effect)

    return layers


def build_lottie(effect, w, h, duration_ms, fps, color, background, count, seed, extra):
    frames = max(2, int(round(duration_ms * fps / 1000)))
    layers = build_layers(effect, w, h, frames, color, background, count, seed, extra)
    r, g, b = _hex_to_rgb01(background)
    return {
        "v": "5.7.4", "fr": fps, "ip": 0, "op": frames, "w": int(w), "h": int(h),
        "nm": "vfx_forge_%s" % effect, "ddd": 0, "assets": [], "layers": layers,
        "markers": [], "bg": [r, g, b],
    }


SVG_TEMPLATES = {
    "pulse": '<circle cx="{cx}" cy="{cy}" r="{r}" fill="{color}"><animateTransform attributeName="transform" type="scale" values="1;1.4;1" dur="{dur}s" repeatCount="indefinite" additive="sum"/><animateTransform attributeName="transform" type="translate" values="{cxs} {cys};{o1} {o2};{cxs} {cys}" dur="{dur}s" repeatCount="indefinite" additive="sum"/></circle>',
    "bounce": '<circle cx="{cx}" cy="{y0}" r="{r}" fill="{color}"><animate attributeName="cy" values="{y0};{y1};{y0}" dur="{dur}s" repeatCount="indefinite" calcMode="spline" keySplines="0.3 0 0.7 1;0.3 0 0.7 1"/></circle>',
    "orbit": '{dots}',
    "spin": '<rect x="{x}" y="{y}" width="{bw}" height="{bh}" rx="{rx}" fill="{color}"><animateTransform attributeName="transform" type="rotate" from="0 {cx} {cy}" to="360 {cx} {cy}" dur="{dur}s" repeatCount="indefinite"/></rect>',
    "shake": '<circle cx="{cx}" cy="{cy}" r="{r}" fill="{color}"><animateTransform attributeName="transform" type="translate" values="{vals}" dur="{dur}s" repeatCount="indefinite"/></circle>',
    "blink": '<circle cx="{cx}" cy="{cy}" r="{r}" fill="{color}"><animate attributeName="opacity" values="1;0.05;1" dur="{dur}s" repeatCount="indefinite"/></circle>',
    "drift": '{dots}',
    "typewriter": '<text x="{cx}" y="{cy}" font-family="monospace" font-size="{fs}" fill="{color}" text-anchor="middle">{text}</text>',
}


def build_svg(effect, w, h, duration_ms, color, background, count, seed, extra):
    rng = random.Random(seed)
    cx, cy = w / 2, h / 2
    dur = round(duration_ms / 1000, 2)
    body = ""
    if effect == "pulse":
        r = min(w, h) * 0.175
        body = SVG_TEMPLATES["pulse"].format(cx=cx, cy=cy, cxs=cx, cys=cy, o1=cx * (1 / 1.4 - 1) + cx, o2=cy * (1 / 1.4 - 1) + cy, r=r, color=color, dur=dur)
    elif effect == "bounce":
        r = min(w, h) * 0.08
        body = SVG_TEMPLATES["bounce"].format(cx=cx, y0=h * 0.82, y1=h * 0.18, r=r, color=color, dur=dur)
    elif effect == "orbit":
        dots = []
        size = min(w, h) * 0.025
        rx, ry = w * 0.32, h * 0.32
        n = max(1, count)
        path = "M %s,%s A %s,%s 0 1,1 %s,%s A %s,%s 0 1,1 %s,%s" % (
            cx + rx, cy, rx, ry, cx - rx, cy, rx, ry, cx + rx, cy)
        for i in range(n):
            begin = -round(dur * i / n, 3)
            dots.append(
                '<circle r="%s" fill="%s"><animateMotion dur="%ss" begin="%ss" '
                'repeatCount="indefinite" path="%s"/></circle>' % (size, color, dur, begin, path))
        body = "".join(dots)
    elif effect == "spin":
        bw, bh = w * 0.55, h * 0.08
        body = SVG_TEMPLATES["spin"].format(x=cx - bw / 2, y=cy - bh / 2, bw=bw, bh=bh, rx=bh / 2, color=color, cx=cx, cy=cy, dur=dur)
    elif effect == "shake":
        r = min(w, h) * 0.15
        vals = ";".join("%s %s" % (rng.uniform(-w * 0.03, w * 0.03), rng.uniform(-h * 0.03, h * 0.03)) for _ in range(8))
        body = SVG_TEMPLATES["shake"].format(cx=cx, cy=cy, r=r, color=color, vals=vals, dur=dur)
    elif effect == "blink":
        r = min(w, h) * 0.175
        body = SVG_TEMPLATES["blink"].format(cx=cx, cy=cy, r=r, color=color, dur=dur)
    elif effect == "drift":
        dots = []
        r = min(w, h) * 0.015
        for i in range(count):
            px = rng.uniform(w * 0.08, w * 0.92)
            delay = round(dur * i / max(1, count), 3)
            dots.append('<circle cx="%s" cy="0" r="%s" fill="%s" opacity="0"><animate attributeName="opacity" values="0;0.9;0" dur="%ss" begin="%ss" repeatCount="indefinite"/><animate attributeName="cy" values="%s;%s" dur="%ss" begin="%ss" repeatCount="indefinite"/></circle>' % (px, r, color, dur, -delay, h, h * 0.1, dur, -delay))
        body = "".join(dots)
    elif effect == "typewriter":
        text = str(extra.get("text", "Hello, World!"))
        fs = int(extra.get("font_size", 48))
        body = SVG_TEMPLATES["typewriter"].format(cx=w / 2, cy=h / 2, fs=fs, color=color, text=text)
    else:
        raise ValueError("unknown motion effect '%s'" % effect)
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="%s" height="%s" viewBox="0 0 %s %s">'
            '<rect width="100%%" height="100%%" fill="%s"/>%s</svg>') % (w, h, w, h, background, body)


def build_html(effect, w, h, duration_ms, color, background, count, seed, extra):
    svg = build_svg(effect, w, h, duration_ms, color, background, count, seed, extra)
    return ("<!DOCTYPE html>\n<html><head><meta charset=\"utf-8\">"
            "<title>VFX Forge: %s</title><style>html,body{margin:0;height:100%%;background:%s;"
            "display:flex;align-items:center;justify-content:center}svg{max-width:96vw;max-height:96vh}</style>"
            "</head><body>%s</body></html>") % (effect, background, svg)


KNOWN_LAYER_TYPES = {4: "shape", 5: "text"}
KNOWN_SHAPE_ITEMS = {"el", "rc", "fl", "tr", "st", "sh", "gr"}


def validate_lottie(data):
    if not isinstance(data, dict):
        raise ValueError("lottie root must be an object")
    for key in ("v", "fr", "ip", "op", "w", "h", "layers"):
        if key not in data:
            raise ValueError("lottie root missing key '%s'" % key)
    if not isinstance(data["fr"], int) or data["fr"] <= 0:
        raise ValueError("lottie 'fr' must be a positive integer")
    if not (0 <= data["ip"] < data["op"]):
        raise ValueError("lottie requires 0 <= ip < op")
    if data["w"] <= 0 or data["h"] <= 0:
        raise ValueError("lottie 'w' and 'h' must be positive")
    if not data["layers"]:
        raise ValueError("lottie has no layers")
    for layer in data["layers"]:
        if layer.get("ty") not in KNOWN_LAYER_TYPES:
            raise ValueError("layer '%s' has unsupported ty=%r" % (layer.get("nm"), layer.get("ty")))
        ks = layer.get("ks", {})
        for prop in ("o", "r", "p", "a", "s"):
            if prop not in ks:
                raise ValueError("layer '%s' transform missing '%s'" % (layer.get("nm"), prop))
        for prop in ("ip", "op"):
            if prop not in layer:
                raise ValueError("layer '%s' missing '%s'" % (layer.get("nm"), prop))
        if layer["ip"] >= layer["op"]:
            raise ValueError("layer '%s' has ip >= op" % layer.get("nm"))
        for shape in layer.get("shapes", []):
            for item in shape.get("it", []):
                if item.get("ty") not in KNOWN_SHAPE_ITEMS:
                    raise ValueError("layer '%s' has unknown shape item ty=%r" % (layer.get("nm"), item.get("ty")))
        transform_props = {"o": 1, "r": 1, "p": 1, "s": 1}
        for prop in transform_props:
            k = ks[prop]
            if k.get("a") == 1:
                frames = k.get("k", [])
                if len(frames) < 2:
                    raise ValueError("layer '%s' animated property '%s' needs >= 2 keyframes" % (layer.get("nm"), prop))
                for kf in frames:
                    if "t" not in kf or "s" not in kf:
                        raise ValueError("layer '%s' property '%s' has malformed keyframe" % (layer.get("nm"), prop))
    return True


def _default_out(effect, ext):
    os.makedirs("vfx_out", exist_ok=True)
    return os.path.abspath(os.path.join("vfx_out", "%s_%s.%s" % (effect, datetime.now().strftime("%Y%m%d_%H%M%S_%f"), ext)))


def generate(effect, **kwargs):
    fmt = kwargs.get("format", "lottie")
    if fmt not in ("lottie", "svg", "html"):
        raise ValueError("format must be one of lottie, svg, html")
    w = int(kwargs.get("width", 512))
    h = int(kwargs.get("height", 512))
    duration_ms = int(kwargs.get("duration_ms", 2000))
    fps = int(kwargs.get("fps", 30))
    if not (LIMITS["duration_ms"][0] <= duration_ms <= LIMITS["duration_ms"][1]):
        raise ValueError("duration_ms out of range")
    color = kwargs.get("color", "#00e5ff")
    background = kwargs.get("background", "#000000")
    count = int(kwargs.get("count", 6))
    seed = int(kwargs.get("seed", 0))
    extra = {k: v for k, v in {"text": kwargs.get("text"), "font_size": kwargs.get("font_size")}.items() if v is not None}
    if fmt == "lottie":
        data = build_lottie(effect, w, h, duration_ms, fps, color, background, count, seed, extra)
        payload = None
    else:
        data = None
        payload = build_svg(effect, w, h, duration_ms, color, background, count, seed, extra) if fmt == "svg" else build_html(effect, w, h, duration_ms, color, background, count, seed, extra)
    if fmt == "lottie":
        validate_lottie(data)
    out = check_path(kwargs.get("out"), "output path")
    ext = {"lottie": "json", "svg": "svg", "html": "html"}[fmt]
    if out:
        out = os.path.abspath(out)
    else:
        out = _default_out(effect, ext)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    if fmt == "lottie":
        import json
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
    else:
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(payload)
    result = {
        "backend": "motion",
        "effect": effect,
        "format": fmt,
        "path": out,
        "bytes": os.path.getsize(out),
        "width": w, "height": h,
        "duration_ms": duration_ms,
        "fps": fps,
        "layers": len(data["layers"]) if fmt == "lottie" else None,
    }
    if fmt == "lottie" and os.path.getsize(out) <= 65536:
        result["animation"] = data
    return result
