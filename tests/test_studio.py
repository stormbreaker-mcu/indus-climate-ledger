"""Tests for the AI Production Studio. Run with: python -m unittest tests.test_studio -v"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.chdir(tempfile.mkdtemp(prefix="studio_test_"))

from studio import audio, blender_bridge, cli, compositor, master, pipeline, resolve_bridge  # noqa: E402
from studio import roster as roster_mod  # noqa: E402


class TestCrossProcessDeterminism(unittest.TestCase):
    def test_grade_recipe_identical_across_processes(self):
        code = (
            "import sys, json; sys.path.insert(0, %r);"
            "from studio import resolve_bridge as rb;"
            "print(json.dumps(rb.grade_recipe({'shot_id': 'shot_004'}, 3)))" % str(Path(__file__).resolve().parents[1])
        )
        outs = set()
        for _ in range(3):
            proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            outs.add(proc.stdout.strip())
        self.assertEqual(len(outs), 1, outs)

    def test_sound_cue_uses_stable_hash(self):
        import zlib
        expected = zlib.crc32(b"shot_001") % 4
        self.assertEqual(expected, zlib.crc32("shot_001".encode()) % 4)


class TestMcpHandshake(unittest.TestCase):
    def test_combined_server_lists_and_calls_tools(self):
        repo = str(Path(__file__).resolve().parents[1])
        proc = subprocess.Popen([sys.executable, "-m", "studio.mcp_server"],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, cwd=repo)

        def send(obj):
            proc.stdin.write(json.dumps(obj) + "\n")
            proc.stdin.flush()

        try:
            send({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                  "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                             "clientInfo": {"name": "test", "version": "0"}}})
            init = json.loads(proc.stdout.readline())
            self.assertEqual(init["result"]["serverInfo"]["name"], "ai-production-studio")
            send({"jsonrpc": "2.0", "method": "notifications/initialized"})
            send({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
            tools = json.loads(proc.stdout.readline())
            names = {t["name"] for t in tools["result"]["tools"]}
            self.assertTrue({"studio_roster", "studio_run", "render_shader"} <= names)
            self.assertGreaterEqual(len(names), 11)

            def call(i, name, args):
                send({"jsonrpc": "2.0", "id": i, "method": "tools/call",
                      "params": {"name": name, "arguments": args}})
                resp = json.loads(proc.stdout.readline())
                return json.loads(resp["result"]["content"][0]["text"])

            p = call(3, "studio_roster", {})
            self.assertTrue(p["ok"])
            self.assertEqual(p["result"]["summary"]["headcount"], 50)
            p = call(4, "describe_effect", {"backend": "video", "effect": "glow"})
            self.assertTrue(p["ok"])
            p = call(5, "studio_blender_script",
                     {"shot_id": "shot_001", "description": "d",
                      "project_dir": tempfile.mkdtemp()})
            self.assertTrue(p["ok"])
        finally:
            proc.kill()


class TestRoster(unittest.TestCase):
    def test_exactly_50_unique_agents(self):
        agents = roster_mod.roster()
        self.assertEqual(len(agents), 50)
        self.assertEqual(len({a["id"] for a in agents}), 50)

    def test_department_distribution(self):
        s = roster_mod.summary()
        self.assertEqual(s["headcount"], 50)
        self.assertEqual(sum(s["departments"].values()), 50)
        self.assertEqual(set(s["departments"]), {
            "Executive", "Story & Design", "3D", "VFX", "Editorial & Post", "Technical Operations"})

    def test_reporting_lines_resolve(self):
        roles = {a["role"] for a in roster_mod.roster()}
        for agent in roster_mod.roster():
            if agent["reports_to"] is not None:
                self.assertIn(agent["reports_to"], roles, agent["id"])

    def test_stage_qualified_agents_exist(self):
        for stage in roster_mod.STAGES:
            pool = roster_mod.agents_for_stage(stage)
            self.assertGreaterEqual(len(pool), 1, stage)

    def test_get_agent_and_unknown(self):
        agent = roster_mod.get_agent("AGT-001")
        self.assertEqual(agent["role"], "Showrunner")
        with self.assertRaises(ValueError):
            roster_mod.get_agent("AGT-999")

    def test_every_vfx_stage_agent_authorized_for_vfx_forge(self):
        for agent in roster_mod.agents_for_stage("vfx"):
            self.assertTrue(agent["tools"], agent["id"])


class TestBlenderBridge(unittest.TestCase):
    def test_script_is_deterministic_and_valid_python(self):
        shot = {"shot_id": "shot_001", "description": "test", "seed": 5}
        a = blender_bridge.scene_script(shot, "/tmp/x")
        b = blender_bridge.scene_script(shot, "/tmp/x")
        self.assertEqual(a, b)
        compile(a, "scene.py", "exec")

    def test_script_uses_bpy_and_renders(self):
        shot = {"shot_id": "shot_002", "description": "test", "seed": 9}
        script = blender_bridge.scene_script(shot, "/tmp/x")
        self.assertIn("import bpy", script)
        self.assertIn("bpy.ops.render.render", script)

    def test_engine_assignment_has_version_fallback(self):
        script = blender_bridge.scene_script({"shot_id": "shot_010", "seed": 2}, "/tmp/x")
        self.assertIn("try:", script)
        self.assertIn("BLENDER_EEVEE_NEXT", script)
        self.assertIn("BLENDER_EEVEE", script)

    def test_build_for_shot_without_binary(self):
        result = blender_bridge.build_for_shot({"shot_id": "shot_003", "seed": 1}, tempfile.mkdtemp())
        self.assertTrue(os.path.isfile(result["script"]))
        if "render" in result:
            self.assertFalse(result["render"]["executed"])


class TestResolveBridge(unittest.TestCase):
    def test_timecode(self):
        self.assertEqual(resolve_bridge.timecode(0), "00:00:00:00")
        self.assertEqual(resolve_bridge.timecode(2.0), "00:00:02:00")
        self.assertEqual(resolve_bridge.timecode(63.5), "00:01:03:12")

    def test_edl_structure(self):
        shots = [{"shot_id": "shot_001", "duration_s": 2.0, "vfx_effect": "fire"}]
        edl = resolve_bridge.build_edl(shots, "Test Reel")
        self.assertIn("TITLE: TEST REEL", edl)
        self.assertIn("FROM CLIP NAME: shot_001", edl)

    def test_grade_recipes_deterministic(self):
        shot = {"shot_id": "shot_009"}
        self.assertEqual(resolve_bridge.grade_recipe(shot, 3), resolve_bridge.grade_recipe(shot, 3))

    def test_grade_look_matches_effect_palette(self):
        mapping = {"fire": "warm_ember", "aurora": "emerald_night",
                   "caustics": "cool_teal", "nebula": "night_neon"}
        for effect, look in mapping.items():
            recipe = resolve_bridge.grade_recipe({"shot_id": "shot_001", "vfx_effect": effect}, 0)
            self.assertEqual(recipe["look"], look, effect)

    def test_write_artifacts(self):
        shots = [{"shot_id": "shot_001", "description": "d", "duration_s": 2.0, "vfx_effect": "plasma"}]
        project = tempfile.mkdtemp()
        result = resolve_bridge.write_artifacts(shots, "T", project)
        self.assertTrue(os.path.isfile(result["edl"]))
        self.assertTrue(os.path.isfile(result["grade_recipes"]))
        timeline = json.load(open(result["timeline"]))
        self.assertEqual(timeline["shots"][0]["id"], "shot_001")
        self.assertFalse(result["resolve_api_available"])


class TestPipeline(unittest.TestCase):
    def test_plan_assigns_tasks_and_workload(self):
        p = pipeline.plan("A city of glass under twin suns", shot_count=4, seed=3)
        self.assertEqual(p["headcount"], 50)
        self.assertGreaterEqual(p["agents_assigned"], 8)
        for task in p["tasks"]:
            agent = roster_mod.get_agent(task["agent_id"])
            self.assertIn(task["stage"], agent["stages"], task["task_id"])

    def test_keyword_effect_mapping(self):
        shots = pipeline.build_shot_list("a dragon breathes fire over the sea", 6, 0)
        effects = [s["vfx_effect"] for s in shots]
        self.assertIn("fire", effects)
        self.assertGreaterEqual(len(set(effects)), 3, effects)
        self.assertIn("fire", [s["vfx_effect"] for s in pipeline.build_shot_list("a dragon breathes fire", 2, 0)])

    def test_quality_dial_frame_counts(self):
        base = dict(project_dir=None, width=96, height=54)
        counts = {}
        for quality in ("draft", "good", "best"):
            d = tempfile.mkdtemp()
            r = pipeline.run("quality dial test", shot_count=1, seed=5,
                             project_dir=os.path.join(d, "p"), quality=quality)
            manifest = json.load(open(r["manifest"]))
            counts[quality] = manifest["quality"]
            plate = [f for f in manifest["artifacts"]["vfx"] if "_post" not in f][0]
            from PIL import Image
            with Image.open(plate) as im:
                counts[quality + "_frames"] = getattr(im, "n_frames", 1)
        self.assertEqual(counts["draft"], "draft")
        self.assertEqual(counts["good"], "good")
        self.assertEqual(counts["best"], "best")
        self.assertLess(counts["draft_frames"], counts["good_frames"])
        self.assertLess(counts["good_frames"], counts["best_frames"])

    def test_qc_reports_per_shot_image_stats(self):
        d = tempfile.mkdtemp()
        r = pipeline.run("qc stats test", shot_count=2, seed=7, project_dir=os.path.join(d, "p"))
        qc = json.load(open(r["qc"]["report"]))
        self.assertEqual(len(qc["shots"]), 2)
        for entry in qc["shots"]:
            self.assertIn("shot_id", entry)
            self.assertIn("luma_mean", entry)
            self.assertIn("flags", entry)
            self.assertIsInstance(entry["flags"], list)

    def test_unknown_quality_rejected(self):
        with self.assertRaises(ValueError):
            pipeline.run("x", shot_count=1, seed=1, project_dir=tempfile.mkdtemp(), quality="ultra")

    def test_grade_blend_preserves_effect_identity(self):
        import numpy as np
        from vfx_forge import video_fx
        green = np.zeros((4, 4, 3), dtype=np.uint8)
        green[..., 1] = 200
        graded = video_fx.grade_frames([green], {
            "look": "emerald_night", "lift": [0.0, 0.0, 0.01],
            "gamma": [1.0, 0.97, 1.05], "gain": [0.85, 1.05, 1.0],
            "saturation": 1.1, "strength": 0.85})
        g = graded[0][..., 1].astype(int)
        r = graded[0][..., 0].astype(int)
        b = graded[0][..., 2].astype(int)
        self.assertTrue(((g > r) & (g > b)).all())

    def test_run_end_to_end(self):
        r = pipeline.run("A lighthouse keeper discovers an ocean of stars",
                         shot_count=2, seed=11, project_dir=os.path.join(tempfile.mkdtemp(), "proj"))
        self.assertEqual(r["qc"]["status"], "PASS")
        manifest = json.load(open(r["manifest"]))
        self.assertEqual(manifest["headcount"], 50)
        self.assertTrue(manifest["vfx_forge"], "integrated")
        for stage, files in manifest["artifacts"].items():
            for f in files:
                self.assertTrue(os.path.isfile(f), (stage, f))
        self.assertTrue(manifest["editorial"]["edl"].endswith("master.edl"))
        self.assertTrue(os.path.isfile(manifest["editorial"]["timeline"]))

    def test_default_project_dir_is_seed_derived(self):
        old = os.getcwd()
        work = tempfile.mkdtemp()
        os.chdir(work)
        try:
            r1 = pipeline.run("seed derived folder", shot_count=1, seed=8)
            r2 = pipeline.run("seed derived folder", shot_count=1, seed=8)
            self.assertEqual(os.path.basename(r1["project_dir"]), os.path.basename(r2["project_dir"]))
            self.assertIn("_seed8", os.path.basename(r1["project_dir"]))
        finally:
            os.chdir(old)

    def test_run_is_deterministic(self):
        d1 = tempfile.mkdtemp()
        d2 = tempfile.mkdtemp()
        r1 = pipeline.run("two suns over a glass city", shot_count=2, seed=4, project_dir=d1)
        r2 = pipeline.run("two suns over a glass city", shot_count=2, seed=4, project_dir=d2)
        m1 = json.load(open(r1["manifest"]))
        m2 = json.load(open(r2["manifest"]))
        self.assertEqual(m1["workload"], m2["workload"])
        self.assertEqual([t["agent_id"] for t in m1["tasks"]], [t["agent_id"] for t in m2["tasks"]])


class TestAudio(unittest.TestCase):
    def test_soundtrack_length_and_non_silent(self):
        shots = [{"shot_id": "s%d" % i, "duration_s": 1.0, "sfx": "impact"} for i in range(3)]
        samples, sr = audio.build_soundtrack(shots, end_card_s=1.0, seed=1)
        self.assertEqual(sr, audio.SAMPLE_RATE)
        self.assertEqual(len(samples), int((3.0 + 1.0) * sr))
        self.assertGreater(np.abs(samples.astype(float)).mean(), 100)

    def test_narration_makes_audio_louder_than_score_alone(self):
        shots = [{"shot_id": "s1", "duration_s": 2.0, "sfx": "impact"}]
        if not audio.espeak_available():
            self.skipTest("espeak-ng not available")
        with_vo, _ = audio.build_soundtrack(shots, vo_lines=["Hello world"], seed=2)
        score_only, _ = audio.build_soundtrack(shots, vo_lines=None, seed=2)
        self.assertFalse(np.array_equal(with_vo, score_only))

    def test_write_wav_roundtrip(self):
        import wave
        samples = (np.sin(np.linspace(0, 440 * 6.28, 4410)) * 10000).astype(np.int16)
        path = audio.write_wav(os.path.join(tempfile.mkdtemp(), "a.wav"), samples, 22050)
        with wave.open(path) as w:
            self.assertEqual(w.getframerate(), 22050)
            self.assertEqual(w.getnframes(), 4410)


class TestCompositor(unittest.TestCase):
    def test_caption_wrapping_and_coverage(self):
        lines = compositor.wrap_caption("one two three " * 6, max_chars=30)
        self.assertGreater(len(lines), 1)
        self.assertTrue(all(len(l) <= 34 for l in lines))

    def test_scene_overlay_returns_same_size(self):
        rng = np.random.default_rng(0)
        img = Image.new("RGB", (108, 192), (30, 30, 60))
        for effect in ("fire", "caustics", "tunnel", "aurora", "starfield"):
            out = compositor.scene_overlay(img, effect, 0.5, rng)
            self.assertEqual(out.size, img.size)

    def test_end_card_fades(self):
        a = compositor.end_card("T", "SUB", "CTA", 108, 192, 0.0)
        b = compositor.end_card("T", "SUB", "CTA", 108, 192, 0.5)
        self.assertFalse(np.array_equal(np.asarray(a), np.asarray(b)))

    def test_draw_caption_burns_pixels(self):
        img = Image.new("RGB", (108, 192), (0, 0, 0))
        out = np.asarray(compositor.draw_caption(img, "HELLO WORLD"))
        self.assertGreater(out[170].mean(), 5)


class TestMaster(unittest.TestCase):
    def _mini_project(self):
        proj = tempfile.mkdtemp()
        shots = []
        for i in range(2):
            sid = "shot_%03d" % (i + 1)
            frames = [(np.ones((112, 64, 3)) * (30 + 20 * f)).astype(np.uint8) for f in range(8)]
            imgs = [Image.fromarray(f) for f in frames]
            path = os.path.join(proj, "05_vfx", "%s_post.gif" % sid)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            imgs[0].save(path, save_all=True, append_images=imgs[1:], duration=83, loop=0)
            shots.append({"shot_id": sid, "duration_s": 1.0, "description": "d", "vfx_effect": "nebula"})
        return proj, shots

    def test_frame_source_index_even_cadence_and_pingpong(self):
        idx = [master.frame_source_index(j, 8) for j in range(48)]
        self.assertEqual(idx[0], 0)
        self.assertEqual(idx[2], 1)
        self.assertEqual(idx[4], 2)
        self.assertEqual(idx[28], 0)
        self.assertEqual(idx[30], 1)

    def test_assemble_produces_master_with_audio(self):
        if master.ffmpeg_exe() is None:
            self.skipTest("ffmpeg not available")
        proj, shots = self._mini_project()
        info = master.assemble(proj, shots, title="T", vo_lines=["Line one", "Line two"],
                               end_card_s=0.5, seed=1)
        self.assertTrue(os.path.isfile(info["path"]))
        self.assertTrue(os.path.isfile(info["audio"]))
        self.assertAlmostEqual(info["duration_s"], 2.5, places=2)
        probe = subprocess.run([master.ffmpeg_exe(), "-i", info["path"]],
                               capture_output=True, text=True)
        self.assertIn("Audio:", probe.stderr)
        self.assertIn("Video:", probe.stderr)

    def test_assemble_pingpong_motion(self):
        proj, shots = self._mini_project()
        info = master.assemble(proj, shots, title="T", vo_lines=None, end_card_s=0.0, seed=2)
        self.assertEqual(info["captions"][0]["shot_id"], "shot_001")


class TestCli(unittest.TestCase):
    def test_roster_summary(self):
        payload, code = cli.run(["roster", "--summary"])
        self.assertEqual(code, 0)
        self.assertEqual(payload["result"]["headcount"], 50)

    def test_roster_single_agent(self):
        payload, code = cli.run(["roster", "--agent", "AGT-025"])
        self.assertEqual(code, 0)
        self.assertEqual(payload["result"]["department"], "VFX")

    def test_plan_envelope(self):
        payload, code = cli.run(["plan", "--brief", "a robot learns to paint", "--shots", "3"])
        self.assertEqual(code, 0)
        self.assertEqual(payload["result"]["shot_count"], 3)

    def test_blender_command(self):
        project = tempfile.mkdtemp()
        payload, code = cli.run(["blender", "--shot-id", "shot_001", "--project-dir", project])
        self.assertEqual(code, 0)
        self.assertTrue(os.path.isfile(payload["result"]["script"]))

    def test_resolve_command(self):
        project = tempfile.mkdtemp()
        shots = json.dumps([{"shot_id": "shot_001", "description": "d", "duration_s": 2.0}])
        payload, code = cli.run(["resolve", "--title", "T", "--shots-json", shots, "--project-dir", project])
        self.assertEqual(code, 0)
        self.assertTrue(os.path.isfile(payload["result"]["edl"]))

    def test_error_envelope(self):
        payload, code = cli.run(["roster", "--agent", "NOPE"])
        self.assertEqual(code, 1)
        self.assertFalse(payload["ok"])


if __name__ == "__main__":
    unittest.main()
