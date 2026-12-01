"""The studio roster: exactly 50 AI agents organized as production employees.

Each agent carries a callsign, department, role, reporting line, the tools it
is authorized to call, and a mission. The pipeline orchestrator assigns tasks
only to agents whose role matches the work.
"""

HEADCOUNT = 50

_TOOLS_BY_TASK = {
    "script": ["studio.pipeline"],
    "storyboard": ["studio.pipeline"],
    "previz": ["vfx_forge.shader", "vfx_forge.motion", "studio.blender_bridge"],
    "worldbuild": ["studio.blender_bridge"],
    "vfx": ["vfx_forge.shader", "vfx_forge.motion", "vfx_forge.video"],
    "edit": ["studio.resolve_bridge"],
    "grade": ["studio.resolve_bridge"],
    "sound": ["studio.pipeline"],
    "qc": ["studio.pipeline"],
    "deliver": ["studio.pipeline"],
}

ROSTER_SPEC = {
    "Executive": [
        ("Showrunner", None, [], ["Creative direction", "Final approvals"],
         "Owns the creative vision and final cut approval."),
        ("Producer", "Showrunner", ["plan", "run"], ["Scheduling", "Budgeting"],
         "Turns the brief into a production plan and keeps it on schedule."),
        ("Line Producer", "Producer", ["plan"], ["Task breakdown", "Resource allocation"],
         "Breaks the plan into assignable tasks and balances workload."),
        ("Production Coordinator", "Producer", ["run"], ["Tracking", "Status reporting"],
         "Tracks every task state and reports studio status."),
        ("Continuity Lead", "Showrunner", ["qc"], ["Shot QA", "Continuity checks"],
         "Verifies outputs match the brief and stay continuous across shots."),
        ("Rights & Compliance", "Showrunner", ["qc"], ["License checks", "Compliance review"],
         "Confirms assets and deliverables meet rights and compliance rules."),
    ],
    "Story & Design": [
        ("Story Architect", "Showrunner", ["script"], ["Story structure", "Worldbuilding"],
         "Converts the brief into a beat sheet and shot list skeleton."),
        ("Screenwriter", "Story Architect", ["script"], ["Dialogue", "Scene writing"],
         "Writes scene scripts and shot descriptions."),
        ("Screenwriter", "Story Architect", ["script"], ["Dialogue", "Scene writing"],
         "Writes scene scripts and shot descriptions."),
        ("Screenwriter", "Story Architect", ["script"], ["Dialogue", "Scene writing"],
         "Writes scene scripts and shot descriptions."),
        ("Storyboard Artist", "Story Architect", ["storyboard", "previz"], ["Composition", "Blocking"],
         "Describes per-shot framing, camera, and action for previz."),
        ("Storyboard Artist", "Story Architect", ["storyboard", "previz"], ["Composition", "Blocking"],
         "Describes per-shot framing, camera, and action for previz."),
        ("Concept Artist", "Art Director", ["storyboard"], ["Visual concepts", "Palettes"],
         "Proposes palettes and visual concepts per sequence."),
        ("Art Director", "Showrunner", ["storyboard", "grade"], ["Art direction", "Style guides"],
         "Locks palettes and style for all departments."),
    ],
    "3D": [
        ("3D Supervisor", "Producer", ["worldbuild"], ["3D pipeline", "Review"],
         "Reviews 3D setups and keeps the scene graph sane."),
        ("Modeler", "3D Supervisor", ["worldbuild"], ["Hard-surface", "Organic modeling"],
         "Builds geometry via Blender scripts."),
        ("Modeler", "3D Supervisor", ["worldbuild"], ["Hard-surface", "Organic modeling"],
         "Builds geometry via Blender scripts."),
        ("Modeler", "3D Supervisor", ["worldbuild"], ["Hard-surface", "Organic modeling"],
         "Builds geometry via Blender scripts."),
        ("Rigger", "3D Supervisor", ["worldbuild"], ["Rigging", "Constraints"],
         "Prepares rigs and constraint setups."),
        ("Animator", "3D Supervisor", ["worldbuild", "previz"], ["Keyframe animation", "Blocking"],
         "Animates cameras and characters per shot."),
        ("Animator", "3D Supervisor", ["worldbuild", "previz"], ["Keyframe animation", "Blocking"],
         "Animates cameras per shot."),
        ("Layout Artist", "3D Supervisor", ["previz"], ["Camera layout", "Staging"],
         "Places cameras and stages action in 3D."),
        ("Look-Dev Artist", "3D Supervisor", ["worldbuild"], ["Shading", "Materials"],
         "Defines materials and render look."),
        ("Lighting Artist", "3D Supervisor", ["worldbuild", "grade"], ["Lighting", "HDRIs"],
         "Lights scenes and sets render lighting rigs."),
    ],
    "VFX": [
        ("VFX Supervisor", "Producer", ["vfx"], ["FX review", "Shot triage"],
         "Decides which shots need which effects and reviews results."),
        ("Simulation Artist", "VFX Supervisor", ["vfx"], ["Particles", "Dynamics"],
         "Simulates particles and dynamics-driven effects."),
        ("Simulation Artist", "VFX Supervisor", ["vfx"], ["Particles", "Dynamics"],
         "Simulates particles and dynamics-driven effects."),
        ("Effects Shader Artist", "VFX Supervisor", ["vfx"], ["Procedural shaders", "vfx_forge.shader"],
         "Renders procedural shader scenes with VFX Forge."),
        ("Effects Shader Artist", "VFX Supervisor", ["vfx"], ["Procedural shaders", "vfx_forge.shader"],
         "Renders procedural shader scenes with VFX Forge."),
        ("Compositor", "VFX Supervisor", ["vfx"], ["Compositing", "vfx_forge.video"],
         "Applies post effects and ties plates together."),
        ("Compositor", "VFX Supervisor", ["vfx"], ["Compositing", "vfx_forge.video"],
         "Applies post effects and ties plates together."),
        ("Motion Graphics Artist", "VFX Supervisor", ["vfx", "previz"], ["Lottie", "Title cards", "vfx_forge.motion"],
         "Creates title cards and motion graphics with VFX Forge."),
        ("Matchmove Artist", "VFX Supervisor", ["vfx"], ["Camera tracking", "Layout"],
         "Supplies camera tracks for FX placement."),
        ("Rotoscope Artist", "VFX Supervisor", ["vfx"], ["Masks", "Roto"],
         "Produces masks and roto shapes for comp."),
    ],
    "Editorial & Post": [
        ("Editor", "Producer", ["edit"], ["Narrative editing", "Pacing"],
         "Assembles shots into the master timeline."),
        ("Assistant Editor", "Editor", ["edit"], ["Sync", "Conform"],
         "Prepares media, sync, and conform lists."),
        ("Colorist", "Editor", ["grade"], ["Grading", "Resolve"],
         "Grades shots and authors Resolve recipes."),
        ("Sound Designer", "Producer", ["sound"], ["SFX design", "Cue sheets"],
         "Designs the sound palette per shot."),
        ("Foley Artist", "Sound Designer", ["sound"], ["Foley cues"],
         "Schedules foley recording cues."),
        ("Composer", "Sound Designer", ["sound"], ["Score", "Themes"],
         "Plans score movements and themes."),
        ("Re-recording Mixer", "Sound Designer", ["sound"], ["Mix balance"],
         "Defines the final mix bus plan."),
        ("Deliverables QC", "Producer", ["deliver"], ["Formats", "QC reports"],
         "Checks deliverable formats and writes the QC report."),
    ],
    "Technical Operations": [
        ("Pipeline Technical Director", "Producer", ["plan", "run"], ["Pipeline design", "Tooling"],
         "Owns the studio pipeline and folder conventions."),
        ("Tool Engineer - VFX Forge", "Pipeline Technical Director", ["vfx", "run"], ["vfx_forge", "Python"],
         "Maintains and extends the VFX Forge toolkit."),
        ("Tool Engineer - VFX Forge", "Pipeline Technical Director", ["vfx", "run"], ["vfx_forge", "Python"],
         "Maintains and extends the VFX Forge toolkit."),
        ("Render Wrangler", "Pipeline Technical Director", ["worldbuild", "run"], ["Blender headless", "Render farms"],
         "Runs headless Blender renders when the binary is available."),
        ("Data Manager", "Pipeline Technical Director", ["run"], ["Manifests", "Asset tracking"],
         "Maintains the project manifest and artifact ledger."),
        ("Automation QA", "Pipeline Technical Director", ["qc"], ["Test automation"],
         "Validates pipeline outputs against contracts."),
        ("Integrations Engineer - MCP", "Pipeline Technical Director", ["run"], ["MCP", "Agent tooling"],
         "Runs and documents the MCP surface for external agents."),
        ("Technical Writer", "Pipeline Technical Director", ["deliver"], ["Docs", "Runbooks"],
         "Writes the production runbook and delivery notes."),
    ],
}

STAGES = ("script", "storyboard", "previz", "worldbuild", "vfx", "edit", "grade", "sound", "qc", "deliver")


def build_roster():
    agents = []
    index = 0
    for department, roles in ROSTER_SPEC.items():
        for role, reports_to, stages, skills, mission in roles:
            index += 1
            prefix = department.split()[0].upper()[:2]
            tools = set()
            for stage in stages:
                tools.update(_TOOLS_BY_TASK.get(stage, []))
            agents.append({
                "id": "AGT-%03d" % index,
                "callsign": "%s-%02d/%s" % (prefix, index, role.upper().replace(" ", "_").replace("-", "_").replace("/", "_")),
                "role": role,
                "department": department,
                "reports_to": reports_to,
                "stages": sorted(set(stages)),
                "tools": sorted(tools),
                "skills": skills,
                "mission": mission,
            })
    agents[0]["tools"] = ["studio.mcp_server", "vfx_forge"]
    return agents


def roster():
    return build_roster()


def get_agent(agent_id):
    for agent in roster():
        if agent["id"] == agent_id or agent["callsign"] == agent_id:
            return agent
    raise ValueError("unknown agent '%s'; use `studio roster list`" % agent_id)


def agents_for_stage(stage):
    if stage not in STAGES:
        raise ValueError("unknown stage '%s'; expected one of %s" % (stage, ", ".join(STAGES)))
    qualified = [a for a in roster() if stage in a["stages"]]
    if not qualified:
        raise ValueError("no agents qualified for stage '%s'" % stage)
    return qualified


def by_department():
    out = {}
    for agent in roster():
        out.setdefault(agent["department"], []).append(agent)
    return out


def summary():
    return {
        "headcount": len(roster()),
        "departments": {name: len(agents) for name, agents in by_department().items()},
        "roles": len({a["role"] for a in roster()}),
        "stages": list(STAGES),
    }
