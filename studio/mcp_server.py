"""Combined MCP server for the AI Production Studio.

Exposes the 50-agent studio (roster, planning, pipeline) AND the full VFX
Forge toolkit over one stdio MCP connection, so an agent drives the whole
studio through a single integration.

Run with: python -m studio.cli serve   (or: python -m studio.mcp_server)
"""

import json
import sys

from vfx_forge import mcp_server as vfx_mcp

from . import blender_bridge, pipeline, resolve_bridge
from .roster import get_agent, roster, summary


def _envelope(result):
    return json.dumps({"ok": True, "result": result}, default=str)


def _tool(fn):
    try:
        return _envelope(fn())
    except Exception as exc:
        return json.dumps({"ok": False, "error": {"type": type(exc).__name__, "message": str(exc)}})


def register(mcp):
    vfx_mcp.register(mcp)

    @mcp.tool()
    def studio_roster() -> str:
        """List all 50 AI agents of the production studio with department, role, reporting line, tools, and mission."""
        return _tool(lambda: {"summary": summary(), "agents": roster()})

    @mcp.tool()
    def studio_agent(agent_id: str) -> str:
        """Get one studio agent by id (e.g. AGT-001) or callsign, including its authorized tools."""
        return _tool(lambda: get_agent(agent_id))

    @mcp.tool()
    def studio_plan(brief: str, shot_count: int = 5, seed: int = 0) -> str:
        """Decompose a production brief into a shot list and assign every task across the 50-agent roster without executing it. Returns tasks with assigned agent ids."""
        return _tool(lambda: pipeline.plan(brief, shot_count, seed))

    @mcp.tool()
    def studio_run(brief: str, shot_count: int = 5, seed: int = 0, project_dir: str = "",
                   width: int = 480, height: int = 270, quality: str = "good") -> str:
        """Run the full production: script, storyboard, previz, Blender 3D scripts, VFX Forge effects, Resolve timeline/grade, sound cues, QC, and delivery manifest. Quality: draft, good, or best. Returns the project manifest path."""
        def call():
            return pipeline.run(brief, shot_count, seed, project_dir or None, width, height, quality)
        return _tool(call)

    @mcp.tool()
    def studio_blender_script(shot_id: str, description: str, duration_s: float = 2.0,
                              seed: int = 0, project_dir: str = "", execute: bool = False) -> str:
        """Generate a deterministic headless Blender (bpy) scene script for one shot; executes it when a blender binary exists and execute=True."""
        def call():
            shot = {"shot_id": shot_id, "description": description,
                    "duration_s": duration_s, "seed": seed}
            directory = project_dir or "."
            import os
            os.makedirs(directory, exist_ok=True)
            return blender_bridge.build_for_shot(shot, directory, execute=execute)
        return _tool(call)

    @mcp.tool()
    def studio_resolve_timeline(shots: str, title: str, seed: int = 0, project_dir: str = "") -> str:
        """Build a DaVinci Resolve-ready timeline for a JSON list of shots [{shot_id, description, duration_s, vfx_effect}]: writes master.edl, timeline.json, grade recipes, and a render preset."""
        def call():
            parsed = json.loads(shots)
            for i, s in enumerate(parsed):
                s.setdefault("vfx_effect", pipeline.pick_effect(s.get("description", ""), i))
            directory = project_dir or "."
            import os
            os.makedirs(directory, exist_ok=True)
            return resolve_bridge.write_artifacts(parsed, title, directory, seed=seed)
        return _tool(call)

    return mcp


def build_server():
    server_cls = vfx_mcp.load_server_class()
    mcp = server_cls("ai-production-studio", instructions=(
        "AI Production Studio: 50 AI agents organized as a real studio (roster, "
        "departments, reporting lines) that plan and run productions end-to-end. "
        "Start with studio_roster() and studio_plan(); execute with studio_run(). "
        "The same server also exposes all VFX Forge tools (list_effects, "
        "render_shader, generate_motion, apply_video) plus studio_blender_script "
        "and studio_resolve_timeline for direct DCC control. All outputs are "
        "written to disk with absolute paths in the result."))
    return register(mcp)


def serve():
    build_server().run()


if __name__ == "__main__":
    serve()
