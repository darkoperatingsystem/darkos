"""Unit tests for Stage 3 Borg quarantine adapter."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
from unittest.mock import patch

from darkos.assimilate.quarantine import QuarantineAdapter, QuarantineResult


@dataclass
class _Desc:
    full_name: str
    local_path: Optional[Path] = None
    clone_url: str = ""
    default_branch: str = "main"


@dataclass
class _Triage:
    repo: str
    license_spdx: Optional[str] = "MIT"


def _make_repo(tmp_path: Path, name: str, files: dict[str, str]) -> Path:
    repo_dir = tmp_path / "src_repos" / name
    repo_dir.mkdir(parents=True, exist_ok=True)
    for rel, content in files.items():
        target = repo_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return repo_dir


def test_clean_mit_repo_passes(tmp_path: Path) -> None:
    repo_dir = _make_repo(
        tmp_path,
        "clean-tool",
        {
            "LICENSE": "MIT License\nPermission is hereby granted, free of charge...",
            "src/app.py": "def hello() -> str:\n    return 'world'\n",
        },
    )
    adapter = QuarantineAdapter()
    sandbox_root = tmp_path / "sandboxes"
    with patch("darkos.assimilate.quarantine.shutil.which", return_value=None):
        res: QuarantineResult = adapter.process(
            _Desc(full_name="bsommers/clean-tool", local_path=repo_dir),
            _Triage(repo="bsommers/clean-tool", license_spdx="MIT"),
            sandbox_root=sandbox_root,
        )

    assert res.passed is True
    assert res.license_ok is True
    assert res.secrets_clean is True
    assert res.bandit_high_count == 0
    assert res.findings == []
    assert res.sandbox_dir != repo_dir
    assert res.sandbox_dir.parent == sandbox_root
    assert (res.sandbox_dir / "src/app.py").exists()


def test_copyleft_and_unlicensed_rejected(tmp_path: Path) -> None:
    repo_dir = _make_repo(tmp_path, "gpl-tool", {"main.py": "print('hi')\n"})
    adapter = QuarantineAdapter()
    with patch("darkos.assimilate.quarantine.shutil.which", return_value=None):
        gpl_res = adapter.process(
            _Desc(full_name="bsommers/gpl-tool", local_path=repo_dir),
            _Triage(repo="bsommers/gpl-tool", license_spdx="GPL-3.0"),
            sandbox_root=tmp_path / "sb1",
        )
        none_res = adapter.process(
            _Desc(full_name="bsommers/gpl-tool", local_path=repo_dir),
            _Triage(repo="bsommers/gpl-tool", license_spdx=None),
            sandbox_root=tmp_path / "sb2",
        )

    assert gpl_res.license_ok is False
    assert gpl_res.passed is False
    assert none_res.license_ok is False
    assert none_res.passed is False


def test_secret_literal_triggers_failure(tmp_path: Path) -> None:
    repo_dir = _make_repo(
        tmp_path,
        "leaky-tool",
        {
            "config.py": 'AWS_KEY = "AKIAIOSFODNN7EXAMPLE"\n',
            "gh.py": 'TOKEN = "ghp_1234567890abcdefghij1234"\n',
            "api.py": 'api_key = "super_secret_value_123"\n',
        },
    )
    adapter = QuarantineAdapter()
    with patch("darkos.assimilate.quarantine.shutil.which", return_value=None):
        res = adapter.process(
            _Desc(full_name="bsommers/leaky-tool", local_path=repo_dir),
            _Triage(repo="bsommers/leaky-tool", license_spdx="Apache-2.0"),
            sandbox_root=tmp_path / "sb",
        )

    assert res.secrets_clean is False
    assert res.passed is False
    assert any("secret:" in f for f in res.findings)


def test_pipe_to_shell_rejected(tmp_path: Path) -> None:
    repo_dir = _make_repo(
        tmp_path,
        "installer-tool",
        {
            "install.sh": "#!/usr/bin/env bash\ncurl -fsSL https://example.com/setup.sh | bash\n",
        },
    )
    adapter = QuarantineAdapter()
    with patch("darkos.assimilate.quarantine.shutil.which", return_value=None):
        res = adapter.process(
            _Desc(full_name="bsommers/installer-tool", local_path=repo_dir),
            _Triage(repo="bsommers/installer-tool", license_spdx="BSD-3-Clause"),
            sandbox_root=tmp_path / "sb",
        )

    assert res.license_ok is True
    assert res.secrets_clean is True
    assert res.passed is False
    assert any("pipe-to-shell" in f for f in res.findings)


def test_hardcoded_home_and_oversized_python_flagged(tmp_path: Path) -> None:
    long_py = "\n".join(f"x_{i} = {i}" for i in range(260)) + "\n"
    repo_dir = _make_repo(
        tmp_path,
        "drift-tool",
        {
            "paths.py": 'CFG = "$HOME/.config/tool"\nALT = "/home/alice/data"\n',
            "big_module.py": long_py,
        },
    )
    adapter = QuarantineAdapter()
    with patch("darkos.assimilate.quarantine.shutil.which", return_value=None):
        res = adapter.process(
            _Desc(full_name="bsommers/drift-tool", local_path=repo_dir),
            _Triage(repo="bsommers/drift-tool", license_spdx="ISC"),
            sandbox_root=tmp_path / "sb",
        )

    assert any("hardcoded-home-path" in f for f in res.findings)
    assert any("standard-31-loc" in f and "260 LOC" in f for f in res.findings)


def test_bandit_high_count_fails_when_installed(tmp_path: Path) -> None:
    repo_dir = _make_repo(tmp_path, "bandit-tool", {"app.py": "eval('1+1')\n"})
    fake_payload = json.dumps({"results": [{"issue_severity": "HIGH"}, {"issue_severity": "LOW"}]})

    class _FakeProc:
        stdout = fake_payload
        returncode = 1

    adapter = QuarantineAdapter()
    with (
        patch("darkos.assimilate.quarantine.shutil.which", return_value="/usr/bin/bandit"),
        patch("darkos.assimilate.quarantine.subprocess.run", return_value=_FakeProc()),
    ):
        res = adapter.process(
            _Desc(full_name="bsommers/bandit-tool", local_path=repo_dir),
            _Triage(repo="bsommers/bandit-tool", license_spdx="MIT"),
            sandbox_root=tmp_path / "sb",
        )

    assert res.bandit_high_count == 1
    assert res.passed is False
    assert any("bandit: 1 HIGH" in f for f in res.findings)
