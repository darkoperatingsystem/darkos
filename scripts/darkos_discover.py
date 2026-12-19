#!/usr/bin/env python3
"""Standalone executable for Universal System Discovery (Standard 34).

DEPRECATED: Use 'darkos discover' directly. This wrapper will be removed in a future release.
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
        "⚠️  [DEPRECATION NOTICE] 'scripts/darkos_discover.py' is deprecated.\n"
        "   Use 'darkos discover' or 'python3 -m darkos.cli discover' instead.\n",
        file=sys.stderr,
    )
    sys.exit(main(["discover"] + sys.argv[1:]))
