"""Tests for generated documentation facts and ``darkos docs verify`` (A+ M70)."""

import argparse
import json
from pathlib import Path

import pytest

from darkos.commands.docs import DocsCommand
from darkos.control.doc_facts import (
    BLOCK_BEGIN,
    BLOCK_END,
    FactsError,
    collect_facts,
    render_block,
    write_block,
)
from darkos.control.doc_verify import LIVE_DOCS, check_claims, check_links, verify_docs
from darkos.control.tenets_doc import check_tenets_doc, write_tenets_doc

REPO_ROOT = Path(__file__).resolve().parent.parent


def _make_repo(root: Path, tenets: int = 3, standards: int = 2, readme_extra: str = "") -> Path:
    (root / "src" / "darkos").mkdir(parents=True)
    (root / "src" / "darkos" / "__init__.py").write_text('__version__ = "9.8.7"\n')
    (root / "docs").mkdir()
    (root / "docs" / "TENETS.md").write_text(
        "# Tenets\n\n" + "".join(f"{i}. **Tenet {i}:** text\n" for i in range(1, tenets + 1))
    )
    caps = [{"id": "A", "status": "OPERATIONAL"}, {"id": "B", "status": "OPERATIONAL"},
            {"id": "C", "status": "MECHANISM_VERIFIED"}, {"id": "D", "status": "PLANNED"}]
    (root / "docs" / "capabilities.json").write_text(json.dumps({"capabilities": caps}))
    (root / "standards").mkdir()
    for i in range(1, standards + 1):
        (root / "standards" / f"{i:02d}_STANDARD_{i}.md").write_text(f"# Standard {i}\n")
    for rel in LIVE_DOCS:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("# Doc\n")
    (root / "FACTORY_INSTRUCTIONS.md").write_text(
        "# Factory\n\n" + "".join(f"{i}. **Tenet {i}:** text.\n" for i in range(1, tenets + 1))
    )
    write_tenets_doc(root)
    (root / "README.md").write_text(f"# Repo\n\n{BLOCK_BEGIN}\n{BLOCK_END}\n\n{readme_extra}\n")
    return root


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return _make_repo(tmp_path)


def test_collect_facts_derives_counts_from_sources(repo: Path) -> None:
    facts = collect_facts(repo)
    assert facts.version == "9.8.7"
    assert facts.tenets == 3
    assert (facts.standards, facts.standards_max) == (2, 2)
    assert (facts.capabilities_total, facts.capabilities_operational) == (4, 2)
    assert (facts.capabilities_mechanism_verified, facts.capabilities_planned) == (1, 1)


def test_tenet_numbering_gap_is_an_error(repo: Path) -> None:
    (repo / "docs" / "TENETS.md").write_text("1. **A:** x\n3. **C:** x\n")
    with pytest.raises(FactsError, match="without gaps"):
        collect_facts(repo)


def test_duplicate_standard_numbers_are_an_error(repo: Path) -> None:
    (repo / "standards" / "02_OTHER.md").write_text("# dup\n")
    with pytest.raises(FactsError, match="duplicate"):
        collect_facts(repo)


def test_missing_source_is_an_error(repo: Path) -> None:
    (repo / "docs" / "capabilities.json").unlink()
    with pytest.raises(FactsError, match="missing"):
        collect_facts(repo)


def test_generate_is_idempotent_and_verify_passes(repo: Path) -> None:
    facts = collect_facts(repo)
    assert write_block(repo, facts) is True
    assert write_block(repo, facts) is False
    assert render_block(facts) in (repo / "README.md").read_text()
    report = verify_docs(repo)
    assert report.problems == [] and report.ok


def test_missing_and_stale_block_fail(repo: Path) -> None:
    assert "facts block is stale" in " ".join(verify_docs(repo).problems)
    write_block(repo, collect_facts(repo))
    (repo / "docs" / "TENETS.md").write_text("1. **A:** x\n")  # source changes, block does not
    assert any("stale" in p for p in verify_docs(repo).problems)
    (repo / "README.md").write_text("# no block\n")
    assert any("block missing" in p for p in verify_docs(repo).problems)


@pytest.mark.parametrize("claim", [
    "We follow 4 tenets.",
    "All 7 foundational factory tenets apply.",
    "Audit against all 9 factory standards.",
    "Index (Standards 01–5)",
    "`1` of `4` capabilities `OPERATIONAL`",
    "the 3 operational capabilities",
    "- **Operational Today (`62 / 66`):** boot",
    "all 5 capabilities (2 operational, 1 planned)",
])
def test_wrong_count_claims_fail(repo: Path, claim: str) -> None:
    (repo / "AGENTS.md").write_text(claim + "\n")
    problems = check_claims(repo, collect_facts(repo), docs=("AGENTS.md",))
    assert problems and problems[0].startswith("AGENTS.md:1:")


@pytest.mark.parametrize("text", [
    "We follow 3 tenets and 2 standards (Standards 01–02).",
    "`2` of `4` capabilities, 2 operational capabilities, 4 capabilities (2 operational)",
    "- **Operational Today (`2 / 4` capabilities)",
    "Exports to CycloneDX 1.5 and SPDX 2.3 standards.",
    "In 2025 we had 44 tenets. <!-- darkos-docs: historical -->",
    "```\n99 tenets inside a code fence\n```",
])
def test_correct_ignored_or_unrelated_text_passes(repo: Path, text: str) -> None:
    (repo / "AGENTS.md").write_text(text + "\n")
    assert check_claims(repo, collect_facts(repo), docs=("AGENTS.md",)) == []


def test_missing_live_doc_is_reported(repo: Path) -> None:
    assert check_claims(repo, collect_facts(repo), docs=("NOPE.md",)) == ["NOPE.md: live doc missing"]


def test_links(repo: Path) -> None:
    (repo / "docs" / "GUIDE.md").write_text(
        "[ok](../standards/01_STANDARD_1.md) [ok anchor](#top) [web](https://x.y/z)\n"
        "[gone](../standards/09_GONE.md)\n"
        "Forbidden example: `[x](/home/user/nope.md)`\n"
        "```\n[fenced](nowhere.md)\n```\n"
    )
    problems = check_links(repo)
    assert problems == ["docs/GUIDE.md:2: broken link -> ../standards/09_GONE.md"]


def _run(root: Path, action: str, as_json: bool = False) -> int:
    ns = argparse.Namespace(docs_action=action, root=str(root), json=as_json)
    return DocsCommand().execute(ns)


def test_cli_exit_codes(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert _run(repo, "verify") == 1
    assert "FAIL" in capsys.readouterr().out
    assert _run(repo, "generate") == 0
    assert _run(repo, "verify", as_json=True) == 0
    out = capsys.readouterr().out
    assert json.loads(out[out.index("{\n  \"ok\""):])["ok"] is True
    (repo / "docs" / "TENETS.md").unlink()
    assert _run(repo, "facts") == 1


def test_repository_docs_are_truthful() -> None:
    """Gate: this repository's own docs must pass ``darkos docs verify``."""
    report = verify_docs(REPO_ROOT)
    assert report.problems == []


def test_tenets_doc_must_be_generated_from_factory_instructions(repo: Path) -> None:
    assert check_tenets_doc(repo) == []
    (repo / "docs" / "TENETS.md").write_text("# Tenets\n\n1. **Tenet 1:** hand edited.\n")
    problems = verify_docs(repo).problems
    assert any("TENETS.md: not generated" in p for p in problems)
    assert write_tenets_doc(repo) is True
    assert check_tenets_doc(repo) == []


def test_tenets_doc_missing_source_is_reported(repo: Path) -> None:
    (repo / "FACTORY_INSTRUCTIONS.md").unlink()
    assert any("FACTORY_INSTRUCTIONS.md: missing" in p for p in check_tenets_doc(repo))
    with pytest.raises(FactsError):
        write_tenets_doc(repo)
