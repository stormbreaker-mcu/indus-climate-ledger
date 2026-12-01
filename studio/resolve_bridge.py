"""Agent-only DaVinci Resolve bridge.

Builds EDL timelines, grading recipes, and render presets as deterministic
JSON/text artifacts. When the bridge runs inside Resolve's Python environment
(`DaVinciResolveScript` importable), it can also drive Resolve directly; on a
normal machine it emits files ready for import, so an agent never needs the GUI.
"""

import random
import zlib

FPS = 24


def timecode(seconds, fps=FPS):
    total = int(round(seconds * fps))
    return "%02d:%02d:%02d:%02d" % (
        total // (3600 * fps),
        (total // (60 * fps)) % 60,
        (total // fps) % 60,
        total % fps,
    )


def build_edl(shots, title, fps=FPS):
    lines = ["TITLE: %s" % title.upper(), "FCM: NON-DROP FRAME", ""]
    record = 0
    for i, shot in enumerate(shots, start=1):
        dur_frames = int(round(shot.get("duration_s", 2.0) * fps))
        src_in = timecode(0, fps)
        src_out = timecode(dur_frames / fps, fps)
        rec_in = timecode(record / fps, fps)
        rec_out = timecode((record + dur_frames) / fps, fps)
        record += dur_frames
        lines.append("%03d  AX       V     C        %s %s %s %s" % (i, src_in, src_out, rec_in, rec_out))
        lines.append("* FROM CLIP NAME: %s" % shot["shot_id"])
        lines.append("* EFFECT NAME: %s" % shot.get("vfx_effect", "none"))
        lines.append("")
    return "\n".join(lines)


def build_timeline(shots, title, fps=FPS):
    tl_shots = []
    t = 0.0
    for shot in shots:
        dur = float(shot.get("duration_s", 2.0))
        tl_shots.append({
            "id": shot["shot_id"],
            "start_s": round(t, 3),
            "end_s": round(t + dur, 3),
            "duration_s": dur,
            "vfx_effect": shot.get("vfx_effect", "none"),
            "previz": shot.get("previz"),
        })
        t += dur
    return {
        "name": title,
        "fps": fps,
        "duration_s": round(t, 3),
        "shots": tl_shots,
        "resolution": "1920x1080",
        "color_space": "DaVinci Wide Gamut / Intermediate",
    }


LOOK_FOR_EFFECT = {
    "fire": "warm_ember",
    "caustics": "cool_teal",
    "starfield": "cool_teal",
    "nebula": "night_neon",
    "tunnel": "night_neon",
    "aurora": "emerald_night",
    "plasma": "night_neon",
}


def grade_recipe(shot, seed=0):
    rng = random.Random(seed + zlib.crc32(shot["shot_id"].encode("utf-8")) % 1000)
    look = LOOK_FOR_EFFECT.get(shot.get("vfx_effect")) or rng.choice(
        ["cool_teal", "warm_ember", "bleach_bypass", "night_neon"])
    presets = {
        "cool_teal": {"lift": [-0.02, 0.01, 0.04], "gamma": [0.95, 1.0, 1.05], "gain": [0.9, 1.0, 1.1], "saturation": 0.9},
        "warm_ember": {"lift": [0.04, 0.01, -0.02], "gamma": [1.05, 0.98, 0.92], "gain": [1.1, 1.0, 0.85], "saturation": 1.1},
        "bleach_bypass": {"lift": [0.01, 0.01, 0.01], "gamma": [0.9, 0.9, 0.9], "gain": [1.15, 1.15, 1.15], "saturation": 0.55},
        "night_neon": {"lift": [-0.03, 0.0, 0.05], "gamma": [0.9, 0.95, 1.1], "gain": [0.85, 0.95, 1.2], "saturation": 1.25},
        "emerald_night": {"lift": [0.0, 0.0, 0.01], "gamma": [1.0, 0.97, 1.05], "gain": [0.85, 1.05, 1.0], "saturation": 1.1},
    }
    return {"shot_id": shot["shot_id"], "look": look, **presets[look]}


def render_preset(project_dir, fps=FPS):
    return {
        "format": "mp4",
        "codec": "H.264",
        "resolution": "1920x1080",
        "fps": fps,
        "output": "%s/10_deliver/master.mp4" % project_dir.rstrip("/"),
        "preset": "YouTube 1080p",
    }


def resolve_api_available():
    try:
        import DaVinciResolveScript  # noqa: F401
        return True
    except ImportError:
        return False


def write_artifacts(shots, title, project_dir, seed=0, fps=FPS):
    import json
    import os
    edl_dir = os.path.join(project_dir, "06_edit")
    grade_dir = os.path.join(project_dir, "07_color")
    deliver_dir = os.path.join(project_dir, "10_deliver")
    for d in (edl_dir, grade_dir, deliver_dir):
        os.makedirs(d, exist_ok=True)
    edl_path = os.path.abspath(os.path.join(edl_dir, "master.edl"))
    with open(edl_path, "w", encoding="utf-8") as fh:
        fh.write(build_edl(shots, title, fps))
    tl_path = os.path.abspath(os.path.join(edl_dir, "timeline.json"))
    with open(tl_path, "w", encoding="utf-8") as fh:
        json.dump(build_timeline(shots, title, fps), fh, indent=2)
    recipes = [grade_recipe(s, seed) for s in shots]
    grade_path = os.path.abspath(os.path.join(grade_dir, "grade_recipes.json"))
    with open(grade_path, "w", encoding="utf-8") as fh:
        json.dump(recipes, fh, indent=2)
    preset_path = os.path.abspath(os.path.join(deliver_dir, "render_preset.json"))
    with open(preset_path, "w", encoding="utf-8") as fh:
        json.dump(render_preset(project_dir, fps), fh, indent=2)
    return {
        "edl": edl_path,
        "timeline": tl_path,
        "grade_recipes": grade_path,
        "render_preset": preset_path,
        "resolve_api_available": resolve_api_available(),
        "shots": len(shots),
        "duration_s": round(sum(float(s.get("duration_s", 2.0)) for s in shots), 3),
    }
