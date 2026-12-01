# AI Production Studio

A virtual production studio **staffed entirely by AI agents**: 50 agents in six
departments, agent-only bridges to Blender and DaVinci Resolve, a pipeline that
divides every brief into tasks and assigns them to qualified agents, and the
VFX Forge toolkit doing the actual effects work — all callable through one CLI
and one MCP server.

## The studio org (50 agents)

| Department | Headcount | Responsibilities |
| :--- | :--- | :--- |
| Executive | 6 | Showrunner, producers, coordination, continuity, compliance |
| Story & Design | 8 | Story architecture, 3 screenwriters, storyboards, concepts, art direction |
| 3D | 10 | Supervision, 3 modelers, rigging, 2 animators, layout, look-dev, lighting |
| VFX | 10 | Supervision, 2 sim artists, 2 shader artists, 2 compositors, motion graphics, matchmove, roto |
| Editorial & Post | 8 | Editing, conform, color, 4 sound roles, deliverables QC |
| Technical Operations | 8 | Pipeline TD, 2 VFX Forge tool engineers, render wrangler, data, QA, MCP integrations, docs |

Every agent (`AGT-001` … `AGT-050`) has a callsign, reporting line, authorized
tools, and a mission. The pipeline **only assigns tasks to qualified agents**
and the manifest records exactly who did what.

## How a production runs

```
brief ─▶ script ─▶ storyboard ─▶ previz ─▶ worldbuild ─▶ vfx ─▶ edit ─▶ grade ─▶ sound ─▶ qc ─▶ deliver
         writers   storyboard     shader+motion  Blender      VFX Forge  Resolve  Resolve  cues  QC  manifest
```

```bash
# who works here?
python -m studio.cli roster --summary
python -m studio.cli roster --agent AGT-025

# what would the studio do with this brief?
python -m studio.cli plan --brief "A lighthouse keeper discovers an ocean of stars" --shots 4

# actually make it (writes a full project folder)
python -m studio.cli run --brief "A lighthouse keeper discovers an ocean of stars" --shots 4 --seed 7

# quality dial: draft (fast), good (default), best (24-frame plates, 2x supersampling)
python -m studio.cli run --brief "A dragon awakens beneath a burning city" --shots 6 --seed 42 --quality best
```

Project folder layout:

```
studio_projects/<slug>/
├── 01_script/screenplay.md
├── 02_storyboard/storyboard.json
├── 03_previz/            # VFX Forge shader previz + Lottie title cards per shot
├── 04_3d/                # headless Blender scripts per shot (run with blender -b -P)
├── 05_vfx/               # VFX Forge effect plates + post-processed versions per shot
├── 06_edit/master.edl    # DaVinci Resolve-ready EDL + timeline.json
├── 07_color/grade_recipes.json
├── 08_sound/cue_sheet.json
├── 09_qc/qc_report.json
├── 10_deliver/render_preset.json
└── manifest.json         # every artifact, every task, every assigned agent
```

## Quality pipeline

Every shot moves through a beat structure (`BEAT_SEQUENCE` in
`studio/pipeline.py`) so a production has narrative variety instead of the
same effect repeated: establishing nebula → keyword-matched "hero" effect →
tension/turning-point beats → escalated hero peak at 1.8x intensity →
revelation → calm → final image. The hero effect is chosen from the brief by
keyword (dragon/fire → fire, ocean → caustics, stars → starfield, ...).

The `--quality` dial controls render cost vs. polish:

| Quality | Supersampling | Plate frames | Previz frames |
| :--- | :--- | :--- | :--- |
| `draft` | 1x | 12 | 6 |
| `good` (default) | 2x | 16 | 8 |
| `best` | 2x | 24 | 12 |

Each VFX plate then gets a **finishing pass** (`vfx_forge.video_fx.finish`):
the shot's post effect, the Resolve department's deterministic grade recipe
(lift/gamma/gain/saturation), seeded film grain, and a gentle vignette. The
deliverable `05_vfx/<shot>_post.gif` is a graded, finished image — not a raw
plate.

QC measures every finished plate's mid-frame luma mean/std and flags
`too_dark`, `blown_out`, and `flat` shots in `09_qc/qc_report.json` so an
agent can iterate without human eyes.

## Sound, captions, and the master cut

The pipeline no longer stops at finished plates. When ffmpeg is available
(on PATH or via the bundled `imageio-ffmpeg` wheel), `run()` adds a final
**master assembly** stage (`studio/master.py`) that produces
`10_deliver/master.mp4`:

- **Narration** — spoken VO via `studio/audio.py` (espeak-ng TTS through the
  optional `espeakng-loader` wheel; supply your own lines with `--vo-file`,
  one per shot, or use the built-in per-beat narration).
- **Score + SFX** — a deterministic procedural soundtrack (drone chords,
  riser into the crisis peak, cue-sheet SFX per shot) rendered with numpy.
- **Captions** — `studio/compositor.py` burns kinetic captions into the
  lower third, the hook stamp (`--hook-stamp`) into shot 1, and an end card
  with the CTA.
- **Scene art** — beat-matched composition: a sun disc with corona on the
  flare beat, a horizon line on the energy-wave beat, telegraph-pole
  silhouettes on the aurora beat, a radial burst at the crisis peak.
- **Correct motion** — plates are cut ping-pong at an even
  12->24 fps cadence (no double-speed, no judder, no hard loop point).

QC gates the result: `09_qc/qc_report.json` reports `master` status
(exists / has_audio / duration / caption count) and warns when missing.

## "Blender only for AI agents"

`studio/blender_bridge.py` never assumes a human at a GUI. It generates
deterministic, reviewable `bpy` scripts (scene, geometry, lights, animated
camera, render settings) from a shot's JSON contract, and runs them headlessly
via `blender -b --factory-startup -P <script>` when a Blender binary is on
PATH. Without Blender installed, agents still get the complete script plus the
exact command to run it elsewhere.

## "DaVinci Resolve only for AI agents"

`studio/resolve_bridge.py` emits everything an agent needs instead of GUI
interaction: a standards-compliant **EDL**, a timeline JSON, per-shot **grade
recipes** (deterministic lift/gamma/gain/saturation looks), and a render
preset. If the bridge runs inside Resolve's Python environment
(`DaVinciResolveScript` importable), it can drive Resolve directly.

## One MCP server for everything

```bash
pip install -r vfx_forge/requirements.txt
python -m studio.cli serve
```

Exposes 11 tools over stdio: the five VFX Forge tools (`list_effects`,
`describe_effect`, `render_shader`, `generate_motion`, `apply_video`) plus six
studio tools (`studio_roster`, `studio_agent`, `studio_plan`, `studio_run`,
`studio_blender_script`, `studio_resolve_timeline`).

Client config:

```json
{
  "mcpServers": {
    "ai-production-studio": {
      "command": "python",
      "args": ["-m", "studio.cli", "serve"],
      "cwd": "/path/to/repo"
    }
  }
}
```

## Security & determinism notes

- **Path containment.** `VFX_FORGE_WORKSPACE=/some/dir` confines all bridge and
  pipeline file I/O to that tree (applies to every MCP tool as well).
- **Task status honesty.** 3D tasks are marked `rendered` only when a headless
  Blender render actually executed; otherwise `scripted`, and the QC report
  lists this under `warnings`. Check `qc.rendered_3d` / `qc.scripted_3d`.
- **Determinism.** Effects, plans, grade recipes, and cue sheets are fully
  seed-deterministic across processes (stable CRC32 hashing, no salted
  `hash()`). The default project folder is `<slug>_seed<seed>`; the manifest's
  `created` field is the only wall-clock value.

## Tests

```bash
python -m unittest tests.test_studio tests.test_vfx_forge -v
```
