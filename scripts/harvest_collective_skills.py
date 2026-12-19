#!/usr/bin/env python3
"""Universal Skill Harvester for Dark Software Factory (Standard 15).

DEPRECATED: Use 'darkos harvest' directly. This wrapper will be removed in a future release.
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
        "⚠️  [DEPRECATION NOTICE] 'scripts/harvest_collective_skills.py' is deprecated.\n"
        "   Use 'darkos harvest' or 'python3 -m darkos.cli harvest' instead.\n",
        file=sys.stderr,
    )
    sys.exit(main(["harvest"] + sys.argv[1:]))
