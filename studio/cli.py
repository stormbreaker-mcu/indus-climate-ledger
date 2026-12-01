"""Agent-friendly CLI for the AI Production Studio.

Same contract as VFX Forge: one JSON envelope per invocation, exit code 0 on
success, 1 on error, 2 on usage error.
"""

import argparse
import json
import sys

from . import blender_bridge, pipeline, resolve_bridge
from .roster import get_agent, roster, summary


def _build_parser():
    parser = argparse.ArgumentParser(
        prog="studio",
        description="AI Production Studio: 50 AI agents, Blender/Resolve bridges, and the VFX Forge toolkit as one programmable studio. All output is JSON.")
    sub = parser.add_subparsers(dest="command")

    p_roster = sub.add_parser("roster", help="Show the 50-agent roster.")
    p_roster.add_argument("--agent", help="Show one agent by id or callsign.")
    p_roster.add_argument("--summary", action="store_true", help="Department summary only.")

    p_plan = sub.add_parser("plan", help="Decompose a brief into assigned tasks (no execution).")
    p_plan.add_argument("--brief", required=True)
    p_plan.add_argument("--shots", type=int, default=5)
    p_plan.add_argument("--seed", type=int, default=0)

    p_run = sub.add_parser("run", help="Run the full production pipeline.")
    p_run.add_argument("--brief", required=True)
    p_run.add_argument("--shots", type=int, default=5)
    p_run.add_argument("--seed", type=int, default=0)
    p_run.add_argument("--project-dir")
    p_run.add_argument("--width", type=int, default=480)
    p_run.add_argument("--height", type=int, default=270)
    p_run.add_argument("--quality", choices=["draft", "good", "best"], default="good")
    p_run.add_argument("--vo-file", help="Narration: one line per shot, plain text.")
    p_run.add_argument("--hook-stamp", help="Date stamp burned into shot 1, e.g. 'SEPTEMBER 1, 1859'.")

    p_bl = sub.add_parser("blender", help="Generate (and optionally run) a headless Blender scene script for one shot.")
    p_bl.add_argument("--shot-id", required=True)
    p_bl.add_argument("--description", default="Establishing shot")
    p_bl.add_argument("--duration", type=float, default=2.0)
    p_bl.add_argument("--seed", type=int, default=0)
    p_bl.add_argument("--project-dir", required=True)
    p_bl.add_argument("--execute", action="store_true")

    p_rs = sub.add_parser("resolve", help="Build a DaVinci Resolve timeline (EDL + grade recipes + render preset).")
    p_rs.add_argument("--title", required=True)
    p_rs.add_argument("--shots-json", required=True, help="JSON list of shots: [{shot_id, description, duration_s, vfx_effect}]")
    p_rs.add_argument("--seed", type=int, default=0)
    p_rs.add_argument("--project-dir", required=True)

    sub.add_parser("serve", help="Run the combined MCP server (studio + VFX Forge tools) over stdio.")
    return parser


def run(argv=None):
    try:
        return _run(argv)
    except Exception as exc:
        if argv is None:
            argv = sys.argv[1:]
        return {"ok": False, "command": argv[0] if argv else None,
                "error": {"type": type(exc).__name__, "message": str(exc)}}, 1


def _run(argv=None):
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        return {"ok": False, "command": None,
                "error": {"type": "UsageError", "message": "no command given; run `studio --help`"}}, 2

    if args.command == "roster":
        if args.agent:
            return {"ok": True, "command": "roster", "result": get_agent(args.agent)}, 0
        if args.summary:
            return {"ok": True, "command": "roster", "result": summary()}, 0
        return {"ok": True, "command": "roster", "result": {"summary": summary(), "agents": roster()}}, 0

    if args.command == "plan":
        return {"ok": True, "command": "plan", "result": pipeline.plan(args.brief, args.shots, args.seed)}, 0

    if args.command == "run":
        vo_lines = None
        if getattr(args, "vo_file", None):
            with open(args.vo_file, encoding="utf-8") as fh:
                vo_lines = [line.strip() for line in fh if line.strip()]
        result = pipeline.run(args.brief, args.shots, args.seed, args.project_dir, args.width, args.height,
                              args.quality, vo_lines, getattr(args, "hook_stamp", None))
        return {"ok": True, "command": "run", "result": result}, 0

    if args.command == "blender":
        import os
        os.makedirs(args.project_dir, exist_ok=True)
        shot = {"shot_id": args.shot_id, "description": args.description,
                "duration_s": args.duration, "seed": args.seed}
        result = blender_bridge.build_for_shot(shot, args.project_dir, execute=args.execute)
        return {"ok": True, "command": "blender", "result": result}, 0

    if args.command == "resolve":
        import os
        shots = json.loads(args.shots_json)
        for i, s in enumerate(shots):
            s.setdefault("vfx_effect", pipeline.pick_effect(s.get("description", ""), i))
        os.makedirs(args.project_dir, exist_ok=True)
        result = resolve_bridge.write_artifacts(shots, args.title, args.project_dir, seed=args.seed)
        return {"ok": True, "command": "resolve", "result": result}, 0

    if args.command == "serve":
        from .mcp_server import serve
        serve()
        return {"ok": True, "command": "serve", "result": {"status": "stopped"}}, 0

    return {"ok": False, "command": args.command,
            "error": {"type": "UsageError", "message": "unhandled command"}}, 2


def main(argv=None):
    try:
        payload, code = run(argv)
    except SystemExit:
        raise
    except Exception as exc:
        if argv is None:
            argv = sys.argv[1:]
        payload = {"ok": False, "command": argv[0] if argv else None,
                   "error": {"type": type(exc).__name__, "message": str(exc)}}
        code = 1
    sys.stdout.write(json.dumps(payload, indent=2, default=str) + "\n")
    return code


if __name__ == "__main__":
    sys.exit(main())
