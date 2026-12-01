"""VFX Forge: a VFX toolkit designed to be driven by AI agents.

Three backends:
  - shader: procedural shader scenes rendered to PNG / GIF / HTML / MP4
  - motion: motion graphics emitted as Lottie JSON, animated SVG, or HTML
  - video:  effects applied to GIFs, image sequences, and (with ffmpeg) videos

Every function returns plain JSON-serializable dicts so agents can consume
results without extra parsing logic. See vfx_forge/README.md.
"""

__version__ = "0.1.0"
