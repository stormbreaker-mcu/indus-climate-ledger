"""Agent-only Blender bridge.

Generates deterministic, reviewable `bpy` Python scripts for scenes, cameras,
lights, and animation, and can execute them headlessly when a Blender binary
is available. No GUI interaction is ever assumed: everything an agent touches
is a script or a JSON contract.
"""

import os
import shutil
import subprocess
from datetime import datetime

import random


def blender_binary():
    return shutil.which("blender")


def scene_script(shot, project_dir, width=1280, height=720, fps=24):
    shot_id = shot["shot_id"]
    seed = int(shot.get("seed", 0))
    rng = random.Random(seed)
    frames = int(shot.get("frames", 48))
    cam_x = round(rng.uniform(-6, 6), 2)
    cam_z = round(rng.uniform(1.5, 4.5), 2)
    sun_energy = round(rng.uniform(2.0, 5.0), 2)
    motif = shot.get("motif", "monolith")
    primitive = rng.choice(["cube", "uv_sphere", "cylinder", "torus"])
    prim_arg = "size=1.2" if primitive == "cube" else "radius=1.2"
    out_path = os.path.abspath(os.path.join(project_dir, "04_3d", "%s_render.png" % shot_id))
    return """import bpy
import math

shot_id = {shot_id!r}
SCENE = bpy.context.scene
try:
    SCENE.render.engine = 'BLENDER_EEVEE_NEXT'
except TypeError:
    SCENE.render.engine = 'BLENDER_EEVEE'
SCENE.render.resolution_x = {width}
SCENE.render.resolution_y = {height}
SCENE.render.fps = {fps}
SCENE.frame_start = 1
SCENE.frame_end = {frames}

bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, -0.01))
ground = bpy.context.active_object
mat = bpy.data.materials.new("ground_mat")
mat.use_nodes = True
bsdf = mat.node_tree.nodes.get("Principled BSDF")
if bsdf:
    bsdf.inputs["Base Color"].default_value = (0.02, 0.02, 0.03, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.85
ground.data.materials.append(mat)

motif = bpy.ops.mesh.primitive_{primitive}_add({prim_arg}, location=({mx}, {my}, 1.2))
monolith = bpy.context.active_object
monolith.name = "motif_{shot_id}"

key = bpy.ops.object.light_add(type='SUN', location=(4, -4, 8))
bpy.context.active_object.data.energy = {sun_energy}
bpy.context.active_object.data.angle = math.radians(12)

rim = bpy.ops.object.light_add(type='AREA', location=(-5, 3, 3))
bpy.context.active_object.data.energy = 220
bpy.context.active_object.data.size = 6

cam = bpy.ops.object.camera_add(location=({cam_x}, -7, {cam_z}), rotation=(math.radians(78), 0, math.radians({cam_rot})))
camera = bpy.context.active_object
camera.name = "cam_{shot_id}"
SCENE.camera = camera

camera.location.keyframe_insert(data_path="location", frame=1)
camera.location.x += {truck}
camera.location.keyframe_insert(data_path="location", frame={frames})

SCENE.render.filepath = {out_path!r}
bpy.ops.render.render(write_still=True)
print("VFX_STUDIO_RENDER_OK", shot_id)
""".format(
        shot_id=shot_id,
        width=width,
        height=height,
        fps=fps,
        frames=frames,
        primitive=primitive,
        prim_arg=prim_arg,
        mx=round(rng.uniform(-3, 3), 2),
        my=round(rng.uniform(-2, 2), 2),
        cam_x=cam_x,
        cam_z=cam_z,
        cam_rot=round(rng.uniform(-30, 30), 1),
        truck=round(rng.uniform(-4, 4), 2),
        sun_energy=sun_energy,
        motif=motif,
        out_path=out_path,
    )


def write_scene_script(shot, project_dir, width=1280, height=720, fps=24):
    out_dir = os.path.join(project_dir, "04_3d")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.abspath(os.path.join(out_dir, "%s_scene.py" % shot["shot_id"]))
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(scene_script(shot, project_dir, width, height, fps))
    return path


def render_headless(script_path, timeout=600):
    binary = blender_binary()
    if not binary:
        return {
            "executed": False,
            "reason": "blender binary not found on PATH; script is ready for `blender -b --factory-startup -P <script>`",
        }
    proc = subprocess.run(
        [binary, "-b", "--factory-startup", "-P", script_path],
        capture_output=True, text=True, timeout=timeout)
    return {
        "executed": True,
        "returncode": proc.returncode,
        "rendered": "VFX_STUDIO_RENDER_OK" in proc.stdout,
        "stderr_tail": proc.stderr[-400:],
    }


def build_for_shot(shot, project_dir, width=1280, height=720, fps=24, execute=False):
    script_path = write_scene_script(shot, project_dir, width, height, fps)
    result = {
        "shot_id": shot["shot_id"],
        "script": script_path,
        "blender_binary": blender_binary(),
        "output_target": os.path.abspath(os.path.join(project_dir, "04_3d", "%s_render.png" % shot["shot_id"])),
    }
    if execute:
        result["render"] = render_headless(script_path)
    return result
