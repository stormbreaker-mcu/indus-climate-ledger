"""Agent-friendly CLI for VFX Forge.

Every command prints a single JSON object on stdout:
  {"ok": true, "command": ..., "result": ...}      on success
  {"ok": false, "command": ..., "error": {"type", "message"}}  on failure

Use `vfx list`, `vfx info`, and `vfx schema` for machine-readable discovery.
"""

import argparse
import json
import sys
import traceback

from . import __version__
from . import motion as motion_backend
from . import shaders as shader_backend
from . import video_fx as video_backend
from .registry import BACKENDS, EFFECTS, describe_effect, filter_known, list_effects, validate_params


def _build_parser():
    parser = argparse.ArgumentParser(
        prog="vfx",
        description="VFX Forge: agent-facing toolkit for shader scenes, motion graphics, and video effects. All output is JSON.")
    parser.add_argument("--version", action="version", version="vfx-forge %s" % __version__)
    sub = parser.add_subparsers(dest="command")

    p_list = sub.add_parser("list", help="List all effects (JSON catalog).")
    p_list.add_argument("--backend", choices=BACKENDS, default=None, help="Restrict to one backend.")

    p_info = sub.add_parser("info", help="Describe one effect: parameters, types, defaults, ranges.")
    p_info.add_argument("--backend", choices=BACKENDS, required=True)
    p_info.add_argument("--effect", required=True)

    p_schema = sub.add_parser("schema", help="Print the JSON schema of a backend's call arguments (for LLM tool-use).")
    p_schema.add_argument("--backend", choices=BACKENDS, required=True)

    p_shader = sub.add_parser("shader", help="Render a procedural shader scene.")
    _add_shader_args(p_shader)

    p_motion = sub.add_parser("motion", help="Generate motion graphics (Lottie/SVG/HTML).")
    _add_motion_args(p_motion)

    p_video = sub.add_parser("video", help="Apply an effect to a GIF, image, or video.")
    _add_video_args(p_video)

    p_serve = sub.add_parser("serve", help="Run the MCP server (stdio) exposing VFX Forge tools to agents.")
    return parser


def _add_shader_args(p):
    p.add_argument("--effect", required=True)
    p.add_argument("--width", type=int)
    p.add_argument("--height", type=int)
    p.add_argument("--frames", type=int)
    p.add_argument("--fps", type=int)
    p.add_argument("--seed", type=int)
    p.add_argument("--speed", type=float)
    p.add_argument("--palette")
    p.add_argument("--intensity", type=float)
    p.add_argument("--density", type=float)
    p.add_argument("--supersample", type=int, choices=[1, 2])
    p.add_argument("--dither", dest="dither", action="store_true", default=None)
    p.add_argument("--no-dither", dest="dither", action="store_false")
    p.add_argument("--out")


def _add_motion_args(p):
    p.add_argument("--effect", required=True)
    p.add_argument("--width", type=int)
    p.add_argument("--height", type=int)
    p.add_argument("--duration-ms", type=int, dest="duration_ms")
    p.add_argument("--fps", type=int)
    p.add_argument("--color")
    p.add_argument("--background")
    p.add_argument("--count", type=int)
    p.add_argument("--seed", type=int)
    p.add_argument("--format", choices=["lottie", "svg", "html"], dest="format")
    p.add_argument("--text")
    p.add_argument("--font-size", type=int, dest="font_size")
    p.add_argument("--out")


def _add_video_args(p):
    p.add_argument("--input", required=True)
    p.add_argument("--effect", required=True)
    p.add_argument("--strength", type=float)
    p.add_argument("--seed", type=int)
    p.add_argument("--out")


def _schema(backend):
    spec = describe_effect(backend, sorted(EFFECTS[backend])[0])
    props = {}
    required = []
    for p in spec["params"]:
        prop = {"type": p["type"], "description": p["description"], "default": p["default"]}
        if "enum" in p:
            prop["enum"] = p["enum"]
        if "minimum" in p:
            prop["minimum"] = p["minimum"]
        if "maximum" in p:
            prop["maximum"] = p["maximum"]
        props[p["name"]] = prop
        if p["default"] is None:
            required.append(p["name"])
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "vfx_%s arguments" % backend,
        "type": "object",
        "properties": props,
        "required": required,
        "note": "Per-effect parameter names are validated at call time; run `vfx info` for effect-specific extras.",
    }


def run(argv=None):
    try:
        return _run(argv)
    except SystemExit:
        raise
    except Exception as exc:
        if argv is None:
            argv = sys.argv[1:]
        command = argv[0] if argv else None
        payload = {
            "ok": False,
            "command": command,
            "error": {"type": type(exc).__name__, "message": str(exc)},
        }
        if os_environ_debug():
            payload["error"]["traceback"] = traceback.format_exc()
        return payload, 1


def _run(argv=None):
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return {"ok": False, "command": None, "error": {"type": "UsageError", "message": "no command given; run `vfx --help`"}}, 2

    if args.command == "list":
        return {"ok": True, "command": "list", "result": list_effects(args.backend)}, 0

    if args.command == "info":
        return {"ok": True, "command": "info", "result": describe_effect(args.backend, args.effect)}, 0

    if args.command == "schema":
        return {"ok": True, "command": "schema", "result": _schema(args.backend)}, 0

    if args.command == "shader":
        given = filter_known("shader", args.effect, {
            "width": args.width, "height": args.height, "frames": args.frames,
            "fps": args.fps, "seed": args.seed, "speed": args.speed,
            "palette": args.palette, "intensity": args.intensity,
            "density": args.density, "supersample": args.supersample,
            "dither": args.dither, "out": args.out,
        })
        params = validate_params("shader", args.effect, given)
        return {"ok": True, "command": "shader", "result": shader_backend.render(args.effect, **params)}, 0

    if args.command == "motion":
        given = filter_known("motion", args.effect, {
            "width": args.width, "height": args.height, "duration_ms": args.duration_ms,
            "fps": args.fps, "color": args.color, "background": args.background,
            "count": args.count, "seed": args.seed, "format": args.format,
            "text": args.text, "font_size": args.font_size, "out": args.out,
        })
        params = validate_params("motion", args.effect, given)
        return {"ok": True, "command": "motion", "result": motion_backend.generate(args.effect, **params)}, 0

    if args.command == "video":
        params = validate_params("video", args.effect, {
            "input": args.input, "strength": args.strength, "seed": args.seed, "out": args.out,
        })
        params.pop("input", None)
        input_path = args.input
        return {"ok": True, "command": "video", "result": video_backend.apply(input_path, args.effect, **params)}, 0

    if args.command == "serve":
        from .mcp_server import serve
        serve()
        return {"ok": True, "command": "serve", "result": {"status": "stopped"}}, 0

    return {"ok": False, "command": args.command, "error": {"type": "UsageError", "message": "unhandled command"}}, 2


def main(argv=None):
    payload, code = run(argv)
    sys.stdout.write(json.dumps(payload, indent=2) + "\n")
    return code


def os_environ_debug():
    import os
    return os.environ.get("VFX_FORGE_DEBUG") == "1"


if __name__ == "__main__":
    sys.exit(main())
