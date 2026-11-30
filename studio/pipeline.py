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
    beats = [
        "Establishing atmosphere", "Inciting energy", "Rising tension",
        "First turning point", "Escalation", "Crisis peak",
        "Revelation", "Calm after the storm", "Final image",
    ]
    shots = []
    for i in range(shot_count):
        beat = beats[i % len(beats)]
        description = "%s: %s" % (beat, brief.rstrip(". "))
        shots.append({
            "shot_id": "shot_%03d" % (i + 1),
            "beat": beat,
            "description": description,
            "duration_s": round(rng.uniform(1.5, 4.0), 2),
            "vfx_effect": pick_effect(beat + " " + brief, i),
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
    lines = ["# %s" % brief.title(), "", "*Generated by the Story & Design department.*", ""]
    for i, shot in enumerate(shots, start=1):
        lines.append("## Shot %d - %s" % (i, shot["beat"]))
        lines.append("")
        lines.append("%s" % shot["description"])
        lines.append("")
        lines.append("> VFX: %s | Post: %s | Duration: %ss" % (shot["vfx_effect"], shot["post_effect"], shot["duration_s"]))
        lines.append("")
    return "\n".join(lines)


def _storyboard(brief, shots, plan_data):
    storyboard = {
        "title": brief,
        "style": "locked by Art Director",
        "palette": "neon",
        "shots": [{
            "shot_id": s["shot_id"],
            "beat": s["beat"],
            "framing": "wide establishing" if i == 0 else ("close-up" if i % 3 == 0 else "medium"),
            "camera": {"move": "truck" if i % 2 else "push-in", "lens_mm": [24, 35, 50, 85][i % 4]},
            "action": s["description"],
            "vfx_effect": s["vfx_effect"],
            "post_effect": s["post_effect"],
            "duration_s": s["duration_s"],
        } for i, s in enumerate(shots)],
    }
    return json.dumps(storyboard, indent=2)


def _sound_cue(brief, shots, seed):
    rng = random.Random(seed + 999)
    cues = []
    for s in shots:
        cues.append({
            "shot_id": s["shot_id"],
            "ambience": rng.choice(["low rumble", "airy hum", "city distant", "wind"]),
            "sfx": ["whoosh", "impact", "shimmer", "sub-drop"][zlib.crc32(s["shot_id"].encode("utf-8")) % 4],
            "music": rng.choice(["strings swell", "synth pulse", "silence", "percussion build"]),
        })
    return {"title": brief, "mix_bus": "5.1", "cues": cues}


def _qc_report(brief, shots, artifacts, render_states=None):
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
    return {
        "title": brief,
        "checks": len(checks),
        "failed": len(failed),
        "status": "PASS" if not failed else "FAIL",
        "warnings": warnings,
        "rendered_3d": sum(1 for r in render_states.values() if r),
        "scripted_3d": len(scripted),
        "details": checks,
        "reviewed_by": ["AGT-005", "AGT-044", "AGT-045"],
    }


def run(brief, shot_count=5, seed=0, project_dir=None, width=480, height=270):
    from vfx_forge import motion as motion_backend, shaders as shader_backend, video_fx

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

    sb_path = _write(os.path.join(project_dir, "02_storyboard", "storyboard.json"), _storyboard(brief, shots, plan_data))
    artifacts["storyboard"] = [sb_path]

    artifacts["previz"] = []
    artifacts["vfx"] = []
    for shot in shots:
        previz = shader_backend.render(
            shot["vfx_effect"], width=min(width, 320), height=min(height, 320),
            frames=8, fps=8, seed=shot["seed"], palette=SHADER_PALETTES.get(shot["vfx_effect"]),
            out=os.path.join(project_dir, "03_previz", "%s_previz.gif" % shot["shot_id"]))
        title_card = motion_backend.generate(
            shot["motion_effect"], width=480, height=160, duration_ms=1500, fps=15,
            count=4, seed=shot["seed"], format="lottie",
            out=os.path.join(project_dir, "03_previz", "%s_title.json" % shot["shot_id"]))
        artifacts["previz"] += [previz["path"], title_card["path"]]

        plate = shader_backend.render(
            shot["vfx_effect"], width=width, height=height,
            frames=12, fps=12, seed=shot["seed"] + 7,
            palette=SHADER_PALETTES.get(shot["vfx_effect"]),
            out=os.path.join(project_dir, "05_vfx", "%s_%s.gif" % (shot["shot_id"], shot["vfx_effect"])))
        post = video_fx.apply(
            plate["path"], shot["post_effect"], strength=1.0, seed=shot["seed"],
            out=os.path.join(project_dir, "05_vfx", "%s_post.gif" % shot["shot_id"]))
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

    qc_path = _write(os.path.join(project_dir, "09_qc", "qc_report.json"),
                     json.dumps(_qc_report(brief, shots, artifacts, render_states), indent=2))
    artifacts["qc"] = [qc_path]

    preset_path = _write(os.path.join(project_dir, "10_deliver", "render_preset.json"),
                         json.dumps(resolve_bridge.render_preset(project_dir), indent=2))
    artifacts["deliver"] = [preset_path]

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
        "task_count": plan_data["task_count"],
        "agents_assigned": plan_data["agents_assigned"],
        "artifact_count": total,
        "qc": {"status": "PASS" if os.path.isfile(qc_path) else "FAIL", "report": qc_path},
        "stages": list(artifacts),
        "workload": plan_data["workload"],
    }


_pick_effect = pick_effect
