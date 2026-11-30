"""Tests for VFX Forge. Run with: python -m unittest tests.test_vfx_forge -v"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.chdir(tempfile.mkdtemp(prefix="vfx_forge_test_"))

from vfx_forge import cli, motion, registry, shaders, video_fx  # noqa: E402


class TestRegistry(unittest.TestCase):
    def test_catalog_has_all_backends(self):
        catalog = registry.list_effects()
        self.assertEqual(set(catalog), {"shader", "motion", "video"})
        self.assertGreaterEqual(len(catalog["shader"]), 7)
        self.assertGreaterEqual(len(catalog["motion"]), 8)
        self.assertGreaterEqual(len(catalog["video"]), 8)

    def test_describe_effect_params_have_schema_fields(self):
        spec = registry.describe_effect("shader", "fire")
        for p in spec["params"]:
            self.assertIn("name", p)
            self.assertIn("type", p)
            self.assertIn("default", p)
            self.assertIn("description", p)

    def test_unknown_effect_raises_with_catalog(self):
        with self.assertRaises(ValueError) as ctx:
            registry.describe_effect("shader", "laser")
        self.assertIn("plasma", str(ctx.exception))

    def test_validate_rejects_out_of_range(self):
        with self.assertRaises(ValueError):
            registry.validate_params("shader", "plasma", {"width": 99999})

    def test_validate_rejects_unknown_param(self):
        with self.assertRaises(ValueError):
            registry.validate_params("video", "glow", {"wiggle": 1})


class TestShaderBackend(unittest.TestCase):
    def test_render_single_frame_png(self):
        result = shaders.render("plasma", width=48, height=48, frames=1, seed=3)
        self.assertEqual(result["format"], "png")
        self.assertTrue(os.path.isfile(result["path"]))
        self.assertGreater(result["bytes"], 0)

    def test_render_animated_gif(self):
        result = shaders.render("fire", width=48, height=48, frames=4, fps=8, seed=1)
        self.assertEqual(result["format"], "gif")
        self.assertEqual(result["frames"], 4)

    def test_render_html_preview(self):
        result = shaders.render("nebula", width=32, height=32, frames=3, fps=4, out="neb.html")
        text = open(result["path"], encoding="utf-8").read()
        self.assertIn("<html", text)
        self.assertIn("data:image/png;base64,", text)

    def test_render_zip_frames(self):
        import zipfile
        result = shaders.render("tunnel", width=32, height=32, frames=3, out="f.zip")
        with zipfile.ZipFile(result["path"]) as zf:
            self.assertEqual(len(zf.namelist()), 3)

    def test_all_shader_effects_render(self):
        for effect in registry.EFFECTS["shader"]:
            result = shaders.render(effect, width=32, height=32, frames=2, fps=4, seed=5)
            self.assertTrue(os.path.isfile(result["path"]), effect)

    def test_deterministic_same_seed(self):
        import numpy as np
        a, _ = shaders.render_frames("plasma", 24, 24, 2, 4, 42, None, 1.0)
        b, _ = shaders.render_frames("plasma", 24, 24, 2, 4, 42, None, 1.0)
        self.assertTrue((a[0] == b[0]).all())

    def test_png_multiframe_rejected(self):
        with self.assertRaises(ValueError):
            shaders.render("plasma", width=32, height=32, frames=4, out="x.png")


class TestMotionBackend(unittest.TestCase):
    def test_lottie_structure(self):
        result = motion.generate("bounce", width=128, height=128, duration_ms=600, fps=12)
        data = json.load(open(result["path"]))
        self.assertEqual(data["w"], 128)
        self.assertEqual(data["op"], 7)
        self.assertTrue(data["layers"])

    def test_small_lottie_inlined(self):
        result = motion.generate("pulse", width=64, height=64)
        self.assertIn("animation", result)

    def test_all_motion_effects_all_formats(self):
        for effect in registry.EFFECTS["motion"]:
            for fmt in ("lottie", "svg", "html"):
                result = motion.generate(effect, width=64, height=64, duration_ms=400, fps=10, count=3, format=fmt)
                self.assertTrue(os.path.isfile(result["path"]), (effect, fmt))

    def test_typewriter_reveals_text(self):
        result = motion.generate("typewriter", text="ABC", width=200, height=80, duration_ms=300, fps=10)
        data = json.load(open(result["path"]))
        self.assertEqual(len(data["layers"]), 3)
        texts = [l["t"]["d"]["k"][0]["s"]["t"] for l in data["layers"]]
        self.assertEqual(texts, ["A", "AB", "ABC"])

    def test_invalid_color_rejected(self):
        with self.assertRaises(ValueError):
            motion.generate("pulse", color="red")


class TestVideoBackend(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.outdir = tempfile.mkdtemp()
        cls.source = shaders.render("plasma", width=48, height=48, frames=6, fps=8, seed=2)["path"]

    def test_gif_in_gif_out_for_all_effects(self):
        for effect in registry.EFFECTS["video"]:
            result = video_fx.apply(self.source, effect, strength=1.0, seed=4)
            self.assertEqual(result["format"], "gif", effect)
            self.assertEqual(result["frames"], 6, effect)
            self.assertTrue(os.path.isfile(result["path"]))

    def test_still_image_input(self):
        still = shaders.render("plasma", width=32, height=32, frames=1, seed=1)["path"]
        result = video_fx.apply(still, "vignette", strength=2.0)
        self.assertEqual(result["frames"], 1)

    def test_frames_directory_output(self):
        result = video_fx.apply(self.source, "pixelate", strength=2.0, out=os.path.join(self.outdir, "fr"))
        self.assertEqual(result["format"], "frames")
        self.assertEqual(len(os.listdir(result["path"])), 6)

    def test_mp4_output_requires_ffmpeg(self):
        import shutil
        if shutil.which("ffmpeg"):
            self.skipTest("ffmpeg installed")
        with self.assertRaises(RuntimeError):
            video_fx.apply(self.source, "glow", out="x.mp4")

    def test_video_input_requires_ffmpeg(self):
        import shutil
        if shutil.which("ffmpeg"):
            self.skipTest("ffmpeg installed")
        fake = os.path.join(self.outdir, "movie.mp4")
        open(fake, "wb").close()
        with self.assertRaises(RuntimeError):
            video_fx.apply(fake, "glow")


class TestPathContainment(unittest.TestCase):
    def setUp(self):
        self.old = os.environ.get("VFX_FORGE_WORKSPACE")
        self.ws = tempfile.mkdtemp()
        os.environ["VFX_FORGE_WORKSPACE"] = self.ws

    def tearDown(self):
        if self.old is None:
            os.environ.pop("VFX_FORGE_WORKSPACE", None)
        else:
            os.environ["VFX_FORGE_WORKSPACE"] = self.old

    def test_shader_out_confined(self):
        with self.assertRaises(ValueError):
            shaders.render("plasma", width=16, height=16, frames=1, out="/etc/passwd_evil.png")

    def test_video_input_confined(self):
        with self.assertRaises(ValueError):
            video_fx.apply("/etc/hosts", "glow")

    def test_within_workspace_allowed(self):
        out = os.path.join(self.ws, "ok.png")
        result = shaders.render("plasma", width=16, height=16, frames=1, out=out)
        self.assertTrue(os.path.isfile(result["path"]))

    def test_unset_disables_containment(self):
        os.environ.pop("VFX_FORGE_WORKSPACE")
        result = shaders.render("plasma", width=16, height=16, frames=1, out="anywhere.png")
        self.assertTrue(os.path.isfile(result["path"]))


class TestLottieValidation(unittest.TestCase):
    def test_all_effects_pass_validation(self):
        for effect in registry.EFFECTS["motion"]:
            result = motion.generate(effect, width=64, height=64, duration_ms=400, fps=10, count=3)
            data = json.load(open(result["path"]))
            self.assertTrue(motion.validate_lottie(data), effect)

    def test_corrupted_animation_rejected(self):
        with self.assertRaises(ValueError):
            motion.validate_lottie({"v": "5.7.4", "fr": 30, "ip": 0, "op": 10,
                                    "w": 64, "h": 64, "layers": []})

    def test_bad_keyframe_rejected(self):
        bad = {"v": "5.7.4", "fr": 30, "ip": 0, "op": 10, "w": 64, "h": 64, "layers": [{
            "ty": 4, "nm": "x", "ip": 0, "op": 10,
            "ks": {"o": {"a": 0, "k": 100}, "r": {"a": 0, "k": 0},
                   "p": {"a": 1, "k": [{"t": 0}]}, "a": {"a": 0, "k": [0, 0, 0]},
                   "s": {"a": 0, "k": [100, 100, 100]}},
            "shapes": []}]}
        with self.assertRaises(ValueError):
            motion.validate_lottie(bad)


class TestCli(unittest.TestCase):
    def test_list_is_json_envelope(self):
        payload, code = cli.run(["list"])
        self.assertEqual(code, 0)
        self.assertTrue(payload["ok"])
        self.assertIn("shader", payload["result"])

    def test_info_envelope(self):
        payload, code = cli.run(["info", "--backend", "video", "--effect", "vhs"])
        self.assertEqual(code, 0)
        names = [p["name"] for p in payload["result"]["params"]]
        self.assertIn("strength", names)

    def test_schema_envelope(self):
        payload, code = cli.run(["schema", "--backend", "shader"])
        self.assertEqual(code, 0)
        self.assertIn("properties", payload["result"])

    def test_shader_command(self):
        payload, code = cli.run(["shader", "--effect", "aurora", "--width", "32",
                                 "--height", "32", "--frames", "2", "--fps", "4", "--seed", "3"])
        self.assertEqual(code, 0)
        self.assertEqual(payload["result"]["effect"], "aurora")

    def test_motion_command(self):
        payload, code = cli.run(["motion", "--effect", "spin", "--width", "64",
                                 "--height", "64", "--duration-ms", "300", "--fps", "10"])
        self.assertEqual(code, 0)
        self.assertEqual(payload["result"]["format"], "lottie")

    def test_error_envelope_shape(self):
        payload, code = cli.run(["shader", "--effect", "does_not_exist"])
        self.assertEqual(code, 1)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["type"], "ValueError")
        self.assertIn("message", payload["error"])

    def test_json_output_is_parseable(self):
        import io
        from contextlib import redirect_stdout
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli.main(["list", "--backend", "motion"])
        parsed = json.loads(buf.getvalue())
        self.assertEqual(code, 0)
        self.assertEqual(list(parsed["result"]), ["motion"])


if __name__ == "__main__":
    unittest.main()
