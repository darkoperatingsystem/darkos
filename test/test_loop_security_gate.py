"""G5: real security scanner gates synthesized patches before write/commit."""

import json
from pathlib import Path

import pytest

from darkos.control import code_scanner
from darkos.control.git import GitCommitter
from darkos.control.synthesizer import CodeSynthesizer

BAD = {
    "secret": 'API_KEY = "sk-live-9f8e7d6c5b4a39281716"\n',
    "eval": "def f(user_input):\n    return eval(user_input)\n",
    "shell": "import subprocess\n\ndef f(c):\n    subprocess.run(c, shell=True)\n",
}
GOOD = "def add(a, b):\n    return a + b\n"


class FakeLLM:
    def __init__(self, content: str):
        self.content = content

    def complete(self, system_prompt, user_prompt, **k):
        return {"thought": "t", "files": [{"path": "src_mod.py", "content": self.content}]}


def _synth(tmp_path: Path, content: str):
    (tmp_path / "src_mod.py").write_text("x = 1\n")
    return CodeSynthesizer.synthesize_and_apply(
        target_dir=tmp_path,
        instruction="fix",
        test_results={"passed": False, "stdout": "fail", "exit_code": 1},
        llm_client=FakeLLM(content),
    )


@pytest.mark.parametrize("kind", list(BAD))
def test_scanner_flags_bad(kind):
    res = code_scanner.scan_patches([("m.py", BAD[kind])], strict=False)
    assert not res.ok and res.findings


def test_scanner_passes_clean():
    res = code_scanner.scan_patches([("m.py", GOOD)], strict=False)
    assert res.ok and res.scanner and res.version


@pytest.mark.parametrize("kind", list(BAD))
def test_synthesizer_rejects_before_write(tmp_path, kind):
    res = _synth(tmp_path, BAD[kind])
    assert not res.success
    assert "Security violation" in (res.error or "")
    assert (tmp_path / "src_mod.py").read_text() == "x = 1\n"


def test_synthesizer_accepts_clean(tmp_path):
    res = _synth(tmp_path, GOOD)
    assert res.success, res.error
    assert (tmp_path / "src_mod.py").read_text() == GOOD


def test_strict_fails_closed_when_scanner_missing(tmp_path, monkeypatch):
    monkeypatch.setenv("DARKOS_STRICT", "1")
    monkeypatch.setenv("DARKOS_SCANNER", "bandit")
    monkeypatch.setattr(code_scanner, "bandit_version", lambda: None)
    res = _synth(tmp_path, GOOD)
    assert not res.success
    assert "scanner" in (res.error or "").lower()
    assert (tmp_path / "src_mod.py").read_text() == "x = 1\n"


def test_nonstrict_falls_back_when_scanner_missing(monkeypatch):
    monkeypatch.setenv("DARKOS_SCANNER", "bandit")
    monkeypatch.setattr(code_scanner, "bandit_version", lambda: None)
    res = code_scanner.scan_patches([("m.py", GOOD)], strict=False)
    assert res.ok and res.scanner == "darkos-ast"


def test_journal_records_scanner_not_fixed_text(tmp_path):
    p = GitCommitter.generate_journal_entry(tmp_path, "M", "phase", {"exit_code": 0, "passed": True})
    text = p.read_text()
    assert "Dual-gate safety verification cleared" not in text
    info = code_scanner.scanner_info()
    assert f"{info['name']} {info['version']}" in text
