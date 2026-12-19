"""
Unit & Integration Tests for Phase 65.2: mad Multi-Agent Intelligent Router & reading-list OKF Bridge.
Verifies task-to-tier routing, zero-loss rate-limit handoffs, OKF Markdown context assembly, and CLI.
"""

import json
from pathlib import Path
import pytest

from darkos.cli import main
from darkos.control.mad_router import MadRouteDecision, MadRouterBridge


def test_mad_router_complexity_classification_and_routing() -> None:
    """Verifies low, medium, and high density tasks route to appropriate runtimes and model tiers."""
    low = MadRouterBridge.route_task("list and grep files for typo")
    assert low.agent_runtime == "agy"
    assert low.model_tier == "flash_lite"
    assert low.handoff_triggered is False

    med = MadRouterBridge.route_task("summarize module documentation and run unit tests")
    assert med.agent_runtime == "agy"
    assert med.model_tier == "flash"
    assert med.handoff_triggered is False

    high = MadRouterBridge.route_task("architect zero-trust cryptographic raft consensus threat model")
    assert high.agent_runtime == "claude-code"
    assert high.model_tier == "pro"
    assert high.handoff_triggered is False


def test_mad_router_rate_limit_handoff() -> None:
    """Verifies deterministic zero-loss handoff when primary runtime is rate-limited."""
    decision = MadRouterBridge.route_task(
        "architect security threat model for mesh",
        rate_limited_runtimes=["claude-code"],
    )
    assert decision.agent_runtime == "agy"
    assert decision.handoff_triggered is True
    assert "Rate-limit handoff triggered" in decision.reason

    low_handoff = MadRouterBridge.route_task(
        "grep log files",
        rate_limited_runtimes=["agy"],
    )
    assert low_handoff.agent_runtime == "claude-code"
    assert low_handoff.handoff_triggered is True


def test_mad_router_okf_context_assembly(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verifies read-only OKF Markdown context slice assembly from reading-list and feed-brain-gh."""
    eco = tmp_path / "ecosystem"
    rl_docs = eco / "knowledge-data" / "reading-list" / "docs"
    fb_docs = eco / "software-engineering" / "feed-brain-gh" / "docs"
    mad_dir = eco / "autonomous-ai" / "mad"
    rl_docs.mkdir(parents=True)
    fb_docs.mkdir(parents=True)
    mad_dir.mkdir(parents=True)

    (rl_docs / "ontologic_notes.md").write_text(
        "# OntoLogic Notes\nFormal BFO 2020 axioms and semantic routing.",
        encoding="utf-8",
    )
    (fb_docs / "graph_index.md").write_text(
        "# Knowledge Graph Index\nSemantic routing for multi-agent swarms.",
        encoding="utf-8",
    )

    monkeypatch.setenv("DARKOS_ECOSYSTEM_ROOT", str(eco))
    ctx = MadRouterBridge.assemble_okf_context("semantic routing", max_items=5)
    assert ctx["item_count"] == 2
    assert "reading-list" in ctx["okf_markdown"]
    assert "feed-brain-gh" in ctx["okf_markdown"]


def test_cli_darkos_route_commands(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verifies `darkos route status|plan|context` CLI subcommands."""
    eco = tmp_path / "ecosystem"
    (eco / "autonomous-ai" / "mad").mkdir(parents=True)
    (eco / "knowledge-data" / "reading-list").mkdir(parents=True)
    (eco / "software-engineering" / "feed-brain-gh").mkdir(parents=True)
    monkeypatch.setenv("DARKOS_ECOSYSTEM_ROOT", str(eco))

    ret_st = main(["route", "status", "--json"])
    assert ret_st == 0
    st_data = json.loads(capsys.readouterr().out)
    assert st_data["mad_checkout_present"] is True
    assert st_data["reading_list_present"] is True

    ret_plan = main([
        "route", "plan", "design compiler architecture",
        "--rate-limited", "claude-code", "--json",
    ])
    assert ret_plan == 0
    plan_data = json.loads(capsys.readouterr().out)
    assert plan_data["handoff_triggered"] is True
    assert plan_data["agent_runtime"] == "agy"

    ret_ctx = main(["route", "context", "ontology", "--json"])
    assert ret_ctx == 0
    ctx_data = json.loads(capsys.readouterr().out)
    assert "okf_markdown" in ctx_data
