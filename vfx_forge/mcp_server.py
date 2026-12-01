"""MCP server exposing VFX Forge as agent tools over stdio.

Run with: python -m vfx_forge.cli serve   (or: python -m vfx_forge.mcp_server)

Requires the `mcp` package (see vfx_forge/requirements.txt). Tools return
JSON strings identical in shape to the CLI envelope. `register` is also used
by studio.mcp_server to combine VFX Forge tools with the studio tools.
"""

import json
import sys

from . import motion as motion_backend
from . import registry as _registry
from . import shaders as shader_backend
from . import video_fx as video_backend
from .registry import filter_known, validate_params


def _envelope(result):
    return json.dumps({"ok": True, "result": result})


def _envelope_error(exc):
    return json.dumps({"ok": False, "error": {"type": type(exc).__name__, "message": str(exc)}})


def _tool(fn):
    try:
        return _envelope(fn())
    except Exception as exc:
        return _envelope_error(exc)


def load_server_class():
    try:
        from mcp.server.mcpserver import MCPServer
        return MCPServer
    except ImportError:
        pass
    try:
        from mcp.server.fastmcp import FastMCP as MCPServer
        return MCPServer
    except ImportError:
        sys.stderr.write(
            "The `mcp` package is required for `vfx serve`. Install it with:\n"
            "  pip install -r vfx_forge/requirements.txt\n")
        raise


def register(mcp):
    @mcp.tool()
    def list_effects(backend: str = "") -> str:
        """List every available VFX effect grouped by backend (shader, motion, video). Optionally filter by backend."""
        return _tool(lambda: _registry.list_effects(backend or None))

    @mcp.tool()
    def describe_effect(backend: str, effect: str) -> str:
        """Get the full parameter contract (names, types, defaults, ranges, enums) for one effect."""
        return _tool(lambda: _registry.describe_effect(backend, effect))

    @mcp.tool()
    def render_shader(effect: str, width: int = 480, height: int = 480, frames: int = 24,
                      fps: int = 12, seed: int = 0, speed: float = 1.0, palette: str = "",
                      intensity: float = 0.0, density: float = 0.0, out: str = "") -> str:
        """Render a procedural shader scene (plasma, fire, caustics, starfield, nebula, tunnel, aurora) to .png/.gif/.mp4/.html/.zip and return the output path."""
        def call():
            given = {"width": width, "height": height, "frames": frames, "fps": fps,
                     "seed": seed, "speed": speed, "palette": palette or None, "out": out or None}
            if intensity:
                given["intensity"] = intensity
            if density:
                given["density"] = density
            params = validate_params("shader", effect, filter_known("shader", effect, given))
            return shader_backend.render(effect, **params)
        return _tool(call)

    @mcp.tool()
    def generate_motion(effect: str, width: int = 512, height: int = 512, duration_ms: int = 2000,
                        fps: int = 30, color: str = "#00e5ff", background: str = "#000000",
                        count: int = 6, seed: int = 0, fmt: str = "lottie", text: str = "",
                        font_size: int = 0, out: str = "") -> str:
        """Generate motion graphics (pulse, bounce, orbit, spin, shake, blink, drift, typewriter) as Lottie JSON, animated SVG, or HTML; small Lottie JSON is also inlined in the result."""
        def call():
            given = {"width": width, "height": height, "duration_ms": duration_ms, "fps": fps,
                     "color": color, "background": background, "count": count, "seed": seed,
                     "format": fmt, "out": out or None}
            if text:
                given["text"] = text
            if font_size:
                given["font_size"] = font_size
            params = validate_params("motion", effect, filter_known("motion", effect, given))
            return motion_backend.generate(effect, **params)
        return _tool(call)

    @mcp.tool()
    def apply_video(input_path: str, effect: str, strength: float = 1.0, seed: int = 0, out: str = "") -> str:
        """Apply an effect (glow, chromatic_aberration, vhs, echo_trails, pixelate, vignette, hue_rotate, film_grain) to a .gif/.png/.jpg or, with ffmpeg, a video file; returns the output path."""
        def call():
            params = validate_params("video", effect, filter_known("video", effect, {
                "strength": strength, "seed": seed, "out": out or None,
            }))
            params.pop("input", None)
            return video_backend.apply(input_path, effect, **params)
        return _tool(call)

    return mcp


def build_server():
    server_cls = load_server_class()
    mcp = server_cls("vfx-forge", instructions=(
        "VFX Forge: generate visual effects. Start with list_effects() to discover "
        "the catalog, describe_effect() for parameter contracts, then call "
        "render_shader / generate_motion / apply_video. All file outputs are written "
        "to disk and their absolute paths are returned in the result."))
    return register(mcp)


def serve():
    build_server().run()


if __name__ == "__main__":
    serve()
