"""CLI output must not claim success that did not happen (round-2 R2-5, R2-6)."""

import json
from pathlib import Path
from unittest.mock import patch

from darkos.cli import main
from darkos.ontology.ontology import OntologySpider
from darkos.lang.bridge import RustDarkLangBridge


def test_ontology_verify_shows_lint_error(capsys) -> None:
    with patch.object(OntologySpider, "get_ontologic_binary", return_value=None):
        assert main(["ontology", "verify"]) == 1
    out = capsys.readouterr()
    assert "ontologic executable not found" in out.out + out.err


def test_intent_compile_does_not_claim_write_when_rejected(tmp_path: Path, capsys) -> None:
    out_file = tmp_path / "out.dark"
    with patch.object(RustDarkLangBridge, "find_binary", return_value=None):
        assert main(["intent", "compile", "Deploy k3s operator", "-o", str(out_file)]) == 1
    assert "Written to" not in capsys.readouterr().out
    assert not out_file.exists()


def test_intent_compile_json_output_file_null_when_rejected(tmp_path: Path, capsys) -> None:
    out_file = tmp_path / "out.dark"
    with patch.object(RustDarkLangBridge, "find_binary", return_value=None):
        assert main(["intent", "compile", "Deploy k3s operator", "-o", str(out_file), "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["output_file"] is None
