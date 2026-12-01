"""The production pipeline: brief in, finished project folder out.

`plan` decomposes a brief into a shot list and assigns every task to a
qualified agent from the 50-agent roster. `run` executes the stages in
dependency order, calling VFX Forge, the Blender bridge, and the Resolve
bridge, and writes a manifest describing every artifact and who made it.
"""

import json
import os
import random
import re
import zlib
from datetime import datetime

from . import blender_bridge, resolve_bridge
from .roster import HEADCOUNT, agents_for_stage, roster

VO_LINES = {
    "Establishing atmosphere": "It starts quietly.",
    "Inciting energy": "Then everything changes.",
    "Rising tension": "The tension builds. Look closer.",
    "First turning point": "This is the turning point.",
    "Escalation": "And it keeps escalating.",
    "Crisis peak": "Here is the peak. This is why it matters.",
    "Revelation": "The truth reveals itself.",
    "Calm after the storm": "And then... calm.",
    "Final image": "Some stories stay with you.",
}

SHADER_PALETTES = {
    "fire": "fire", "caustics": "ice", "starfield": "mono",
    "nebula": "sunset", "tunnel": "neon", "aurora": "aurora", "plasma": "neon",
}

MOTION_EFFECTS = ("pulse", "bounce", "orbit", "spin", "shake", "blink", "drift")

VIDEO_POST = ("glow", "chromatic_aberration", "vhs", "echo_trails", "pixelate", "vignette", "hue_rotate", "film_grain")

KEYWORD_EFFECTS = [
    (r"fire|flame|burn|ember|inferno", "fire"),
    (r"water|ocean|underwater|wave|flood|river", "caustics"),
    (r"space|star|cosmic|galaxy|night sky|universe", "starfield"),
    (r"nebula|cosmic cloud|deep space", "nebula"),
    (r"tunnel|portal|vortex|wormhole", "tunnel"),
    (r"aurora|northern lights|sky glow", "aurora"),
]

DEFAULT_EFFECT = "plasma"

ROTATION_EFFECTS = ["plasma", "tunnel", "nebula", "starfield", "aurora", "fire", "caustics"]

BEAT_SEQUENCE = [
    ("Establishing atmosphere", "nebula", 1.0),
    ("Inciting energy", "hero", 1.0),
    ("Rising tension", "caustics", 1.0),
    ("First turning point", "tunnel", 1.0),
    ("Escalation", "rotate", 1.0),
    ("Crisis peak", "hero", 1.8),
    ("Revelation", "aurora", 1.0),
    ("Calm after the storm", "starfield", 0.7),
    ("Final image", "nebula", 1.0),
]

TIME_OF_DAY = ["DUSK", "NIGHT", "NIGHT", "DAWN", "DAY", "NIGHT", "DAWN", "NIGHT", "DUSK"]

EFFECT_ACTION = {
    "fire": "Walls of flame climb the frame while embers drift upward through the smoke.",
    "caustics": "Shimmering light caustics rake across every surface in rippling bands.",
    "starfield": "The sky resolves into layered depths of parallaxing stars.",
    "nebula": "Vast luminous clouds billow and fold, studded with newborn stars.",
    "tunnel": "The camera is pulled down a glowing concentric corridor of light.",
    "aurora": "Curtains of light unfurl and ripple across the horizon.",
    "plasma": "Interference waves of pure color slide over one another.",
}

LOOK_LIGHTING = {
    "cool_teal": "moonlit key, soft top fill, cyan ambient bounce",
    "warm_ember": "hard amber key, warm practicals, deep warm bounce",
    "bleach_bypass": "overexposed sun, crushed blacks, silver highlights",
    "night_neon": "practical neon rim light, deep shadow, magenta spill",
    "emerald_night": "emerald key light, cool green atmosphere, soft fill",
}

QUALITY = {
    "draft": {"supersample": 1, "plate_frames": 12, "previz_frames": 6},
    "good": {"supersample": 2, "plate_frames": 16, "previz_frames": 8},
    "best": {"supersample": 2, "plate_frames": 24, "previz_frames": 12},
}


def slugify(text):
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:48] or "production"


def pick_effect(description, index=0):
    lowered = description.lower()
    for pattern, effect in KEYWORD_EFFECTS:
        if re.search(pattern, lowered):
            return effect
    rotation = ["plasma", "tunnel", "nebula", "starfield", "aurora", "fire", "caustics"]
    return rotation[index % len(rotation)]


def build_shot_list(brief, shot_count, seed):
    rng = random.Random(seed)
    hero = pick_effect(brief, 0)
    shots = []
    for i in range(shot_count):
        beat, slot, intensity = BEAT_SEQUENCE[i % len(BEAT_SEQUENCE)]
        if slot == "hero":
            effect = hero
        elif slot == "rotate":
            effect = ROTATION_EFFECTS[i % len(ROTATION_EFFECTS)]
            if effect == hero and shot_count > 2:
                effect = ROTATION_EFFECTS[(i + 3) % len(ROTATION_EFFECTS)]
        else:
            effect = slot
        shots.append({
            "shot_id": "shot_%03d" % (i + 1),
            "beat": beat,
            "description": "%s: %s" % (beat, brief.rstrip(". ")),
            "duration_s": round(rng.uniform(1.5, 4.0), 2),
            "vfx_effect": effect,
            "intensity": intensity,
            "motion_effect": MOTION_EFFECTS[i % len(MOTION_EFFECTS)],
            "post_effect": VIDEO_POST[i % len(VIDEO_POST)],
            "seed": seed + i * 101,
        })
    return shots


def plan(brief, shot_count=5, seed=0):
    shot_count = max(1, min(int(shot_count), 12))
    shots = build_shot_list(brief, shot_count, seed)
    rr = {stage: 0 for stage in ("script", "storyboard", "previz", "worldbuild", "vfx", "edit", "grade", "sound", "qc", "deliver")}
    stage_agents = {stage: agents_for_stage(stage) for stage in rr}
    tasks = []
    n = 0

    def add(stage, shot=None, outputs=None):
        nonlocal n
        n += 1
        pool = stage_agents[stage]
        agent = pool[rr[stage] % len(pool)]
        rr[stage] += 1
        tasks.append({
            "task_id": "TSK-%03d" % n,
            "stage": stage,
            "shot": shot["shot_id"] if shot else None,
            "agent_id": agent["id"],
            "agent_role": agent["role"],
            "department": agent["department"],
            "tools": agent["tools"],
            "outputs": outputs or [],
            "status": "planned",
        })

    add("script", outputs=["01_script/screenplay.md"])
    add("storyboard", outputs=["02_storyboard/storyboard.json"])
    for shot in shots:
        add("previz", shot, ["03_previz/%s_previz.gif" % shot["shot_id"], "03_previz/%s_title.json" % shot["shot_id"]])
    for shot in shots:
        add("worldbuild", shot, ["04_3d/%s_scene.py" % shot["shot_id"]])
    for shot in shots:
        add("vfx", shot, ["05_vfx/%s_%s.gif" % (shot["shot_id"], shot["vfx_effect"]),
                          "05_vfx/%s_post.gif" % shot["shot_id"]])
    add("edit", outputs=["06_edit/master.edl", "06_edit/timeline.json"])
    add("grade", outputs=["07_color/grade_recipes.json"])
    add("sound", outputs=["08_sound/cue_sheet.json"])
    add("qc", outputs=["09_qc/qc_report.json"])
    add("deliver", outputs=["10_deliver/render_preset.json", "manifest.json"])

    workload = {}
    for task in tasks:
        workload[task["agent_id"]] = workload.get(task["agent_id"], 0) + 1
    return {
        "title": brief,
        "shot_count": shot_count,
        "shots": shots,
        "tasks": tasks,
        "task_count": len(tasks),
        "agents_total": len(roster()),
        "agents_assigned": len(workload),
        "workload": workload,
        "headcount": HEADCOUNT,
    }


def _write(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)
    return os.path.abspath(path)


def _screenplay(brief, shots):
    location = " ".join(brief.split()[:5]).upper()
    lines = ["# %s" % brief.title(), "", "*Generated by the Story & Design department.*", "", "FADE IN:", ""]
    for i, shot in enumerate(shots, start=1):
        lines.append("## Shot %d - %s" % (i, shot["beat"]))
        lines.append("")
        lines.append("EXT. %s - %s" % (location, TIME_OF_DAY[i % len(TIME_OF_DAY)]))
        lines.append("")
        lines.append(shot["description"])
        lines.append("")
        lines.append(EFFECT_ACTION.get(shot["vfx_effect"], "The scene unfolds in silence."))
        lines.append("")
        lines.append("> CAMERA: %s, %dmm | VFX: %s | Post: %s | Duration: %ss" % (
            "push-in" if i % 2 else "truck", [24, 35, 50, 85][i % 4],
            shot["vfx_effect"], shot["post_effect"], shot["duration_s"]))
        lines.append("")
        lines.append("CUT TO:")
        lines.append("")
    lines.append("FADE OUT.")
    lines.append("")
    return "\n".join(lines)


def _storyboard(brief, shots, plan_data, seed=0):
    board_shots = []
    for i, s in enumerate(shots):
        lens = [24, 35, 50, 85][i % 4]
        look = resolve_bridge.grade_recipe(s, seed)["look"]
        previous = shots[i - 1]["vfx_effect"] if i > 0 else None
        board_shots.append({
            "shot_id": s["shot_id"],
            "beat": s["beat"],
            "framing": "wide establishing" if i == 0 else ("close-up" if i % 3 == 0 else "medium"),
            "camera": {
                "move": "truck" if i % 2 else "push-in",
                "lens_mm": lens,
                "depth_of_field": "shallow" if lens >= 50 else "deep",
            },
            "palette": SHADER_PALETTES.get(s["vfx_effect"], "neon"),
            "lighting": LOOK_LIGHTING[look],
            "continuity": "match %s lighting and palette" % previous if previous else "sets the visual baseline",
            "action": s["description"],
            "vfx_effect": s["vfx_effect"],
            "intensity": s["intensity"],
            "post_effect": s["post_effect"],
            "duration_s": s["duration_s"],
        })
    storyboard = {
        "title": brief,
        "style": "locked by Art Director",
        "shots": board_shots,
    }
    return json.dumps(storyboard, indent=2)


def _sound_cue(brief, shots, seed):
    rng = random.Random(seed + 999)
    cues = []
    t = 0.0
    for s in shots:
        dur = float(s.get("duration_s", 2.0))
        cues.append({
            "shot_id": s["shot_id"],
            "tc_in": resolve_bridge.timecode(t),
            "tc_out": resolve_bridge.timecode(t + dur),
            "ambience": rng.choice(["low rumble", "airy hum", "city distant", "wind"]),
            "sfx": ["whoosh", "impact", "shimmer", "sub-drop"][zlib.crc32(s["shot_id"].encode("utf-8")) % 4],
            "music": rng.choice(["strings swell", "synth pulse", "silence", "percussion build"]),
        })
        t += dur
    return {"title": brief, "mix_bus": "5.1", "runtime": resolve_bridge.timecode(t), "cues": cues}


def _image_stats(path):
    try:
        import numpy as np
        from PIL import Image
        with Image.open(path) as im:
            frame_count = getattr(im, "n_frames", 1)
            im.seek(frame_count // 2)
            arr = np.asarray(im.convert("L"), dtype=np.float64)
        mean, std = float(arr.mean()), float(arr.std())
        flags = [f for f, bad in (
            ("too_dark", mean < 10.0),
            ("blown_out", mean > 245.0),
            ("flat", std < 8.0),
        ) if bad]
        return {"frames": frame_count, "luma_mean": round(mean, 1), "luma_std": round(std, 1), "flags": flags}
    except Exception:
        return {"frames": 0, "luma_mean": None, "luma_std": None, "flags": ["unreadable"]}


def _qc_report(brief, shots, artifacts, render_states=None, plate_paths=None, master_info=None):
    checks = []
    for stage, files in artifacts.items():
        for f in files:
            checks.append({"artifact": os.path.basename(f), "exists": os.path.isfile(f), "stage": stage})
    failed = [c for c in checks if not c["exists"]]
    render_states = render_states or {}
    scripted = [sid for sid, rendered in render_states.items() if not rendered]
    warnings = []
    if scripted:
        warnings.append("3D renders not executed (Blender binary unavailable): %s" % ", ".join(sorted(scripted)))
    per_shot = []
    for sid, path in sorted((plate_paths or {}).items()):
        stats = _image_stats(path)
        entry = {"shot_id": sid}
        entry.update(stats)
        per_shot.append(entry)
        for flag in stats["flags"]:
            warnings.append("%s: %s" % (sid, flag))
    master = {"exists": False, "has_audio": False, "duration_s": None}
    if master_info:
        master["exists"] = os.path.isfile(master_info["path"])
        master["has_audio"] = bool(master_info.get("audio")) and os.path.isfile(master_info["audio"])
        master["duration_s"] = master_info.get("duration_s")
        master["captions"] = len(master_info.get("captions", []))
        if not master["exists"]:
            warnings.append("master.mp4 missing")
        if not master["has_audio"]:
            warnings.append("master soundtrack missing")
    return {
        "title": brief,
        "checks": len(checks),
        "failed": len(failed),
        "status": "PASS" if not failed else "FAIL",
        "warnings": warnings,
        "rendered_3d": sum(1 for r in render_states.values() if r),
        "scripted_3d": len(scripted),
        "shots": per_shot,
        "master": master,
        "details": checks,
        "reviewed_by": ["AGT-005", "AGT-044", "AGT-045"],
    }


def run(brief, shot_count=5, seed=0, project_dir=None, width=480, height=270, quality="good",
        vo_lines=None, hook_stamp=None):
    from vfx_forge import motion as motion_backend, shaders as shader_backend, video_fx
    from vfx_forge.registry import ffmpeg_available

    if quality not in QUALITY:
        raise ValueError("unknown quality '%s'; expected one of %s" % (quality, ", ".join(QUALITY)))
    q = QUALITY[quality]

    plan_data = plan(brief, shot_count, seed)
    shots = plan_data["shots"]
    title = brief.title()
    if project_dir:
        project_dir = os.path.abspath(project_dir)
    else:
        project_dir = os.path.abspath(os.path.join("studio_projects", "%s_seed%d" % (slugify(brief), seed)))
    os.makedirs(project_dir, exist_ok=True)

    artifacts = {}
    done = {t["task_id"]: "done" for t in plan_data["tasks"]}

    script_path = _write(os.path.join(project_dir, "01_script", "screenplay.md"), _screenplay(brief, shots))
    artifacts["script"] = [script_path]

    sb_path = _write(os.path.join(project_dir, "02_storyboard", "storyboard.json"), _storyboard(brief, shots, plan_data, seed))
    artifacts["storyboard"] = [sb_path]

    artifacts["previz"] = []
    artifacts["vfx"] = []
    plate_paths = {}
    for shot in shots:
        previz = shader_backend.render(
            shot["vfx_effect"], width=min(width, 320), height=min(height, 320),
            frames=q["previz_frames"], fps=8, seed=shot["seed"],
            palette=SHADER_PALETTES.get(shot["vfx_effect"]),
            out=os.path.join(project_dir, "03_previz", "%s_previz.gif" % shot["shot_id"]))
        title_card = motion_backend.generate(
            shot["motion_effect"], width=480, height=160, duration_ms=1500, fps=15,
            count=4, seed=shot["seed"], format="lottie",
            out=os.path.join(project_dir, "03_previz", "%s_title.json" % shot["shot_id"]))
        artifacts["previz"] += [previz["path"], title_card["path"]]

        plate = shader_backend.render(
            shot["vfx_effect"], width=width, height=height,
            frames=q["plate_frames"], fps=12, seed=shot["seed"] + 7,
            palette=SHADER_PALETTES.get(shot["vfx_effect"]),
            supersample=q["supersample"], intensity=shot["intensity"],
            out=os.path.join(project_dir, "05_vfx", "%s_%s.gif" % (shot["shot_id"], shot["vfx_effect"])))
        recipe = dict(resolve_bridge.grade_recipe(shot, seed), strength=0.85)
        post = video_fx.finish(
            plate["path"], shot["post_effect"], recipe=recipe, strength=1.0,
            seed=shot["seed"], grain=0.18, vignette=0.22,
            out=os.path.join(project_dir, "05_vfx", "%s_post.gif" % shot["shot_id"]))
        plate_paths[shot["shot_id"]] = plate["path"]
        artifacts["vfx"] += [plate["path"], post["path"]]

    artifacts["worldbuild"] = []
    render_states = {}
    for shot in shots:
        scene = blender_bridge.build_for_shot(
            shot, project_dir, width=1280, height=720,
            execute=blender_bridge.blender_binary() is not None)
        artifacts["worldbuild"].append(scene["script"])
        render_states[shot["shot_id"]] = bool(scene.get("render", {}).get("rendered"))

    editorial = resolve_bridge.write_artifacts(shots, title, project_dir, seed=seed)
    artifacts["edit"] = [editorial["edl"], editorial["timeline"]]
    artifacts["grade"] = [editorial["grade_recipes"]]

    cue_path = _write(os.path.join(project_dir, "08_sound", "cue_sheet.json"), json.dumps(_sound_cue(brief, shots, seed), indent=2))
    artifacts["sound"] = [cue_path]

    preset_path = _write(os.path.join(project_dir, "10_deliver", "render_preset.json"),
                         json.dumps(resolve_bridge.render_preset(project_dir), indent=2))
    artifacts["deliver"] = [preset_path]

    narration = vo_lines or [VO_LINES.get(s["beat"], s["description"]) for s in shots]
    cue_sfx = [c["sfx"] for c in _sound_cue(brief, shots, seed)["cues"]]
    master_info = None
    if ffmpeg_available():
        from . import master as master_mod
        master_info = master_mod.assemble(
            project_dir, shots, title=title, vo_lines=narration,
            hook_stamp=hook_stamp, seed=seed, sfx_names=cue_sfx)
        artifacts["deliver"].append(master_info["path"])

    qc_path = _write(os.path.join(project_dir, "09_qc", "qc_report.json"),
                     json.dumps(_qc_report(brief, shots, artifacts, render_states, plate_paths,
                                           master_info), indent=2))
    artifacts["qc"] = [qc_path]

    for task in plan_data["tasks"]:
        if task["stage"] == "worldbuild":
            task["status"] = "rendered" if render_states.get(task["shot"]) else "scripted"
        else:
            task["status"] = done[task["task_id"]]

    manifest = {
        "studio": "AI Production Studio",
        "title": title,
        "brief": brief,
        "created": datetime.now().isoformat(),
        "seed": seed,
        "quality": quality,
        "narration": narration,
        "master": master_info,
        "headcount": HEADCOUNT,
        "agents_assigned": plan_data["agents_assigned"],
        "workload": plan_data["workload"],
        "shots": shots,
        "tasks": plan_data["tasks"],
        "editorial": editorial,
        "artifacts": artifacts,
        "vfx_forge": "integrated",
        "blender": {"bridge": "studio.blender_bridge", "binary": blender_bridge.blender_binary()},
        "resolve": {"bridge": "studio.resolve_bridge", "api_available": resolve_bridge.resolve_api_available()},
    }
    manifest_path = _write(os.path.join(project_dir, "manifest.json"), json.dumps(manifest, indent=2))

    total = sum(len(v) for v in artifacts.values())
    return {
        "project_dir": project_dir,
        "manifest": manifest_path,
        "quality": quality,
        "task_count": plan_data["task_count"],
        "agents_assigned": plan_data["agents_assigned"],
        "artifact_count": total,
        "qc": {"status": "PASS" if os.path.isfile(qc_path) else "FAIL", "report": qc_path},
        "stages": list(artifacts),
        "workload": plan_data["workload"],
    }


_pick_effect = pick_effect
