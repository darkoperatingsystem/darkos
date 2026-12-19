#!/usr/bin/env python3
"""Standalone executable for Workspace Restructuring and Drift Reconciliation.

Part of DarkOS Standard 19 (Workspace Topology & Routing).
Safely audits and reconciles 9-domain semantic workspaces without touching ~/src.

DEPRECATED: Use 'darkos workspace [drift|clone|sync]' directly. This wrapper will be removed in a future release.
"""

import sys
from pathlib import Path

# Add src to pythonpath if run from scripts/
repo_root = Path(__file__).resolve().parent.parent
src_dir = repo_root / "src"
if str(src_dir) not in sys.path:
    sys.path.insert(0, str(src_dir))

from darkos.cli import main

if __name__ == "__main__":
    print(
        "⚠️  [DEPRECATION NOTICE] 'scripts/migrate_workspace.py' is deprecated.\n"
        "   Use 'darkos workspace [drift|clone|sync]' instead.\n",
        file=sys.stderr,
    )
    if len(sys.argv) == 1:
        sys.exit(main(["workspace", "drift"]))
    elif sys.argv[1] not in ("workspace", "-h", "--help"):
        sys.exit(main(["workspace"] + sys.argv[1:]))
    else:
        sys.exit(main(sys.argv[1:]))
