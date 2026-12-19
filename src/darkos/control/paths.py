"""
DarkOS Control Layer: Universal Hierarchy Root & Path Resolution
Implements robust directory resolution eliminating rigid relative-depth assumptions (Standard 20).
"""

import os
from pathlib import Path
from typing import Optional, Union


def find_factory_root(start_path: Optional[Union[Path, str]] = None) -> Path:
    """
    Universally resolves the DarkOS factory repository root.

    Resolution Precedence:
    1. DARKOS_ROOT environment variable (if set, non-empty, and directory exists).
    2. Ascending search from start_path (or Path.cwd()) for repository markers:
       - .git
       - factory.config.json
       - planning/ or .planning/
       - STANDARDS.md or FACTORY_INSTRUCTIONS.md
    3. Ascending search from this module's file location.
    4. Fallback to start_path (or Path.cwd()).
    """
    # 1. Environment variable override
    env_root = os.environ.get("DARKOS_ROOT")
    if env_root:
        p = Path(env_root).resolve()
        if p.is_dir():
            return p

    markers = (
        ".git",
        "factory.config.json",
        "planning",
        ".planning",
        "FACTORY_INSTRUCTIONS.md",
        "pyproject.toml",
    )

    # 2. Search upwards from start_path or cwd
    start = Path(start_path).resolve() if start_path else Path.cwd().resolve()
    curr = start
    while True:
        for marker in markers:
            if (curr / marker).exists():
                return curr
        if curr.parent == curr:
            break
        curr = curr.parent

    # 3. Search upwards from this module file location
    curr = Path(__file__).resolve().parent
    while True:
        for marker in markers:
            if (curr / marker).exists():
                return curr
        if curr.parent == curr:
            break
        curr = curr.parent

    # 4. Fallback
    return start
