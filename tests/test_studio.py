"""Tests for the AI Production Studio. Run with: python -m unittest tests.test_studio -v"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.chdir(tempfile.mkdtemp(prefix="studio_test_"))

from studio import blender_bridge, cli, pipeline, resolve_bridge  # noqa: E402
from studio import roster as roster_mod  # noqa: E402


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
        shots = pipeline.build_shot_list("a dragon breathes fire over the sea", 1, 0)
        self.assertEqual(shots[0]["vfx_effect"], "fire")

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

    def test_run_is_deterministic(self):
        d1 = tempfile.mkdtemp()
        d2 = tempfile.mkdtemp()
        r1 = pipeline.run("two suns over a glass city", shot_count=2, seed=4, project_dir=d1)
        r2 = pipeline.run("two suns over a glass city", shot_count=2, seed=4, project_dir=d2)
        m1 = json.load(open(r1["manifest"]))
        m2 = json.load(open(r2["manifest"]))
        self.assertEqual(m1["workload"], m2["workload"])
        self.assertEqual([t["agent_id"] for t in m1["tasks"]], [t["agent_id"] for t in m2["tasks"]])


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
