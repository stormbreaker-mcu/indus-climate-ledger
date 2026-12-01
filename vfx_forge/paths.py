"""Optional workspace containment for agent-supplied file paths.

Set VFX_FORGE_WORKSPACE to an absolute directory to confine every input and
output path of the CLI and MCP tools to that directory (and its subtree).
Unset, paths are unrestricted, which is appropriate for local, trusted runs.
"""

import os


def check_path(path, what="path"):
    root = os.environ.get("VFX_FORGE_WORKSPACE")
    if not root or not path:
        return path
    root = os.path.abspath(root)
    resolved = os.path.abspath(path)
    if resolved != root and not resolved.startswith(root + os.sep):
        raise ValueError(
            "%s '%s' is outside VFX_FORGE_WORKSPACE='%s'; set that variable to '' to disable containment" % (what, path, root))
    return resolved


def containment_active():
    return bool(os.environ.get("VFX_FORGE_WORKSPACE"))
