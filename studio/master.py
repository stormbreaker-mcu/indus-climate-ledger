"""Master assembly: plates + scene art + captions + soundtrack -> one MP4.

Fixes the three assembly defects of the first cut: animation speed (each
source frame is shown for exactly out_fps/src_fps output frames instead of an
uneven modulo), loop repetition (ping-pong cycling instead of a hard loop
point), and silence (muxes the soundtrack from studio.audio).
"""

import os
import subprocess

import numpy as np
from PIL import Image

from vfx_forge.registry import ffmpeg_exe

from . import audio as studio_audio
from . import compositor

OUT_FPS = 24
PLATE_FPS = 12


def pingpong_index(slot, n):
    if n <= 1:
        return 0
    period = 2 * (n - 1)
    k = slot % period
    return k if k < n else period - k


def frame_source_index(out_frame, n_src, out_fps=OUT_FPS, src_fps=PLATE_FPS):
    return pingpong_index(out_frame * src_fps // out_fps, n_src)


def load_shot_plates(project_dir, shots):
    plates = {}
    for shot in shots:
        path = os.path.join(project_dir, "05_vfx", "%s_post.gif" % shot["shot_id"])
        frames = []
        with Image.open(path) as im:
            for i in range(getattr(im, "n_frames", 1)):
                im.seek(i)
                frames.append(np.asarray(im.convert("RGB")))
        plates[shot["shot_id"]] = frames
    return plates


def assemble(project_dir, shots, out=None, title="The Short", end_card_s=2.0,
             vo_lines=None, hook_stamp=None, cta="FOLLOW FOR MORE",
             end_subtitle="THE STORY CONTINUES", seed=0, width=None, height=None,
             sfx_names=None):
    exe = ffmpeg_exe()
    if not exe:
        raise RuntimeError("ffmpeg is required for master assembly; install it or `pip install imageio-ffmpeg`")
    plates = load_shot_plates(project_dir, shots)
    first = next(iter(plates.values()))
    h, w = first[0].shape[:2]
    if width:
        w = width
    if height:
        h = height
    w -= w % 2
    h -= h % 2

    total_frames = sum(int(round(s["duration_s"] * OUT_FPS)) for s in shots)
    total_frames += int(round(end_card_s * OUT_FPS))
    soundtrack, sr = studio_audio.build_soundtrack(
        shots, vo_lines=vo_lines, end_card_s=end_card_s, seed=seed,
        sfx_names=sfx_names)
    total_s = total_frames / OUT_FPS
    n_audio = int(round(total_s * sr))
    if len(soundtrack) < n_audio:
        soundtrack = np.pad(soundtrack, (0, n_audio - len(soundtrack)))
    soundtrack = soundtrack[:n_audio]
    audio_path = os.path.join(project_dir, "08_sound", "master_audio.wav")
    os.makedirs(os.path.dirname(audio_path), exist_ok=True)
    studio_audio.write_wav(audio_path, soundtrack, sr)

    out = out or os.path.join(project_dir, "10_deliver", "master.mp4")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    proc = subprocess.Popen(
        [exe, "-y", "-loglevel", "error",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (w, h), "-r", str(OUT_FPS), "-i", "-",
         "-i", audio_path,
         "-c:v", "libx264", "-preset", "medium", "-crf", "21",
         "-pix_fmt", "yuv420p", "-movflags", "+faststart",
         "-c:a", "aac", "-b:a", "128k", "-shortest", out],
        stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    rng = np.random.default_rng(seed + 4242)
    captions = []
    t_cursor = 0.0
    for i, shot in enumerate(shots):
        src = plates[shot["shot_id"]]
        n_out = int(round(shot["duration_s"] * OUT_FPS))
        line = vo_lines[i] if vo_lines and i < len(vo_lines) else shot["description"]
        stamp = hook_stamp if i == 0 else None
        captions.append({"shot_id": shot["shot_id"], "caption": line, "tc_in": t_cursor})
        for j in range(n_out):
            src_idx = frame_source_index(j, len(src))
            frame = Image.fromarray(src[src_idx])
            t_frac = j / max(1, n_out - 1)
            frame = compositor.scene_overlay(frame, shot["vfx_effect"], t_frac, rng,
                                             intensity=shot.get("intensity", 1.0))
            if shot.get("intensity", 1.0) >= 1.8:
                frame = compositor.radial_burst(frame, strength=min(1.0, (t_frac - 0.2) * 2))
            frame = compositor.draw_caption(frame, line, progress=t_frac, top_stamp=stamp)
            arr = np.asarray(frame).astype(np.float64)
            arr += rng.normal(0, 0.6, arr.shape)
            proc.stdin.write(np.ascontiguousarray(np.clip(arr, 0, 255).astype(np.uint8)).tobytes())
        t_cursor += shot["duration_s"]

    end_frames = int(round(end_card_s * OUT_FPS))
    for j in range(end_frames):
        frame = compositor.end_card(title, end_subtitle, cta, w, h, j / max(1, end_frames - 1))
        proc.stdin.write(np.ascontiguousarray(np.asarray(frame)).tobytes())

    proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", "replace")
    proc.stderr.close()
    if proc.wait() != 0:
        raise RuntimeError("ffmpeg master encode failed: %s" % err.strip())

    return {
        "path": os.path.abspath(out),
        "audio": audio_path,
        "narration": vo_lines or [],
        "captions": captions,
        "frames": total_frames,
        "fps": OUT_FPS,
        "duration_s": round(total_s, 3),
        "end_card_s": end_card_s,
        "bytes": os.path.getsize(out),
        "loop_mode": "pingpong@%dfps->%dfps" % (PLATE_FPS, OUT_FPS),
    }
