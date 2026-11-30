# VFX Forge

A visual-effects toolkit built to be **driven by AI agents**, not humans. Every
surface — CLI, Python API, and MCP server — speaks JSON with stable envelopes,
discoverable catalogs, and deterministic seeded output.

## Design contract for agents

1. **Discovery first.** `vfx list` returns the full effect catalog; `vfx info`
   returns the parameter contract (names, types, defaults, ranges, enums) for
   one effect; `vfx schema` returns a JSON Schema of a backend's arguments for
   LLM tool-use definitions.
2. **One JSON envelope.** Every CLI invocation prints exactly one object:

   ```json
   {"ok": true,  "command": "shader", "result": {"path": "/abs/out.gif", ...}}
   {"ok": false, "command": "shader", "error": {"type": "ValueError", "message": "..."}}
   ```

   Exit code is `0` on success, `1` on error, `2` on usage error. Set
   `VFX_FORGE_DEBUG=1` to add a traceback to error envelopes.
3. **Deterministic.** Every effect accepts `seed`; identical inputs produce
   identical output.
4. **Files, not blobs.** Binary output is written to disk; results carry the
   absolute `path`, format, size, and metadata. Small Lottie JSON is also
   inlined under `result.animation` for convenience.

## Backends

| Backend | Command | Effects | Outputs |
| :--- | :--- | :--- | :--- |
| `shader` | `vfx shader` | plasma, fire, caustics, starfield, nebula, tunnel, aurora | `.png`, `.gif`, `.mp4` (ffmpeg), `.html` (self-contained preview), `.zip` (frame sequence) |
| `motion` | `vfx motion` | pulse, bounce, orbit, spin, shake, blink, drift, typewriter | Lottie `.json`, animated `.svg`, `.html` |
| `video` | `vfx video` | glow, chromatic_aberration, vhs, echo_trails, pixelate, vignette, hue_rotate, film_grain | `.gif`, PNG frame dir; `.mp4` output and video inputs require ffmpeg |

## CLI quickstart

```bash
# discover
python -m vfx_forge.cli list
python -m vfx_forge.cli info --backend motion --effect orbit
python -m vfx_forge.cli schema --backend shader

# render a 2s fire loop at full quality (2x supersampling, dithered)
python -m vfx_forge.cli shader --effect fire --width 480 --height 480 \
    --frames 24 --fps 12 --seed 7 --supersample 2 --out fire.gif

# fast draft without dithering
python -m vfx_forge.cli shader --effect nebula --width 320 --height 180 \
    --frames 12 --fps 8 --supersample 1 --no-dither --out draft.gif

# motion graphics as Lottie (drop into any Lottie player)
python -m vfx_forge.cli motion --effect typewriter --text "Hello, World!" \
    --width 640 --height 160 --duration-ms 1500 --format lottie --out intro.json

# post-process an existing GIF
python -m vfx_forge.cli video --input fire.gif --effect vhs --strength 1.2 --out fire_vhs.gif
```

The Python API mirrors this: `video_fx.finish(path, post_effect, recipe={...})`
applies the post effect, a color grade, grain, and a vignette in one pass.
```

## MCP server

Expose the toolkit to any MCP-capable agent (Claude Desktop, IDEs, custom
agents):

```bash
pip install -r vfx_forge/requirements.txt
python -m vfx_forge.cli serve        # JSON-RPC over stdio
```

Example client config:

```json
{
  "mcpServers": {
    "vfx-forge": {
      "command": "python",
      "args": ["-m", "vfx_forge.cli", "serve"],
      "cwd": "/path/to/repo"
    }
  }
}
```

Tools: `list_effects`, `describe_effect`, `render_shader`,
`generate_motion`, `apply_video`. The server works with both `mcp` 1.x and 2.x.

## Render quality

- **Supersampling** (`supersample`, 1 or 2, default 1): at `2` every frame is
  rendered at double resolution and downsampled with a Lanczos filter, which
  removes aliasing on fine detail (stars, embers, caustic ridges).
- **Dithering** (`dither`, default on): a seeded ±0.5/255 noise floor before
  quantization eliminates gradient banding in smooth fields like nebulae and
  tunnels. Dithering is seeded, so output stays deterministic.
- **Tonal S-curve**: a gentle smoothstep blend lifts midtone contrast without
  clipping highlights or crushing blacks.
- Every effect is procedurally detailed (domain-warped fire with embers,
  ridge-sharpened caustics, parallax starfields with a galaxy band, embedded
  stars in nebulae, fog in tunnels, star backgrounds behind aurorae).
- **`vfx video` finishing**: `finish()` composes a full look in one call —
  post effect → CDL-style color grade (lift/gamma/gain/saturation) → seeded
  film grain → gentle vignette. Agents get feature-film finishing semantics
  with one tool call.

## Security & determinism notes

- **Path containment.** Set `VFX_FORGE_WORKSPACE=/some/dir` to confine every
  input and output path of the CLI and MCP tools to that directory tree.
  Unset, paths are unrestricted — appropriate for local, trusted runs only.
- **Determinism.** Rendered artifacts are byte-identical for identical
  parameters and seed. Default output *filenames* are timestamped; pass `--out`
  for fully reproducible file locations.

## Dependencies

- Core (CLI + shader + motion + video): `numpy`, `pillow` (see
  `vfx_forge/requirements.txt`)
- Optional: `mcp` for `vfx serve`, `ffmpeg` binary for `.mp4` and video-file I/O

## Tests

```bash
python -m unittest tests.test_vfx_forge -v
```
