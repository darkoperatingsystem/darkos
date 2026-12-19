"""Unit and Integration Tests for PosetWaveScheduler (Phase 45.1)."""

import pytest
from darkos.control.scheduler import (
    PosetCycleError,
    PosetWave,
    PosetWaveScheduler,
    WaveSchedulePlan,
)
from darkos.control.workspace import ECOSYSTEM_DOMAINS, WorkspaceTopologyMapper


def test_default_wave_schedule_generation():
    """Validates default wave schedule plan generation across all 9 domains."""
    scheduler = PosetWaveScheduler()
    plan = scheduler.build_wave_schedule()

    assert isinstance(plan, WaveSchedulePlan)
    assert plan.total_repos >= 60
    assert plan.total_waves >= 3
    assert plan.max_parallelism >= 5
    assert plan.dependency_edges_count > 0

    # Ensure all repositories are accounted for across all waves
    all_scheduled = []
    for w in plan.waves:
        assert isinstance(w, PosetWave)
        assert w.node_count > 0
        all_scheduled.extend(w.repo_names)

    assert len(all_scheduled) == plan.total_repos
    assert len(set(all_scheduled)) == plan.total_repos


def test_wave_monotonicity_poset_ordering():
    """Validates that upstream dependencies are always scheduled in strictly earlier waves."""
    scheduler = PosetWaveScheduler()
    plan = scheduler.build_wave_schedule()

    wave_0 = plan.waves[0]
    # Tier 10 roots should be in Wave 0
    assert "factory_instructions" in wave_0.repo_names
    assert "seed-brain-gh" in wave_0.repo_names
    assert "central_skills" in wave_0.repo_names or "central-skills" in wave_0.repo_names

    w_fi = plan.get_wave_for_repo("factory_instructions")
    w_feed = plan.get_wave_for_repo("feed-brain-gh")
    w_ontologic = plan.get_wave_for_repo("OntoLogic")
    w_architector = plan.get_wave_for_repo("architector")

    assert w_fi is not None
    assert w_feed is not None
    assert w_ontologic is not None
    assert w_architector is not None

    # Strict partial order constraints
    assert w_fi < w_feed
    assert w_feed < w_ontologic
    assert w_feed < w_architector


def test_intra_wave_independence():
    """Validates that no repository in wave K has dependencies on any other repository in wave K."""
    scheduler = PosetWaveScheduler()
    plan = scheduler.build_wave_schedule()

    for wave in plan.waves:
        wave_nodes = set(wave.repo_names)
        for repo in wave.repo_names:
            upstreams = set(scheduler.get_upstream_dependencies(repo))
            # No intersection between wave nodes and upstream dependencies
            intersection = upstreams.intersection(wave_nodes)
            assert not intersection, f"Intra-wave dependency violation in Wave {wave.wave_index}: {repo} depends on {intersection}"


def test_domain_filtering():
    """Validates wave schedule when scoped to a single semantic domain."""
    scheduler = PosetWaveScheduler()
    plan_ds = scheduler.build_wave_schedule(domain_filter="data-science")

    assert plan_ds.total_repos == len(ECOSYSTEM_DOMAINS["data-science"])
    for w in plan_ds.waves:
        for r in w.repo_names:
            assert r in ECOSYSTEM_DOMAINS["data-science"]


def test_custom_repo_filter():
    """Validates wave schedule with an arbitrary subset of repositories."""
    scheduler = PosetWaveScheduler()
    selected = ["factory_instructions", "feed-brain-gh", "flowscope", "climah"]
    plan = scheduler.build_wave_schedule(repo_filter=selected)

    assert plan.total_repos == 4
    w_fi = plan.get_wave_for_repo("factory_instructions")
    w_feed = plan.get_wave_for_repo("feed-brain-gh")
    assert w_fi < w_feed


def test_cycle_detection_raises_error():
    """Validates that circular dependencies raise PosetCycleError with diagnostic path."""
    cyclic_edges = {
        "repo_A": ["repo_C"],
        "repo_B": ["repo_A"],
        "repo_C": ["repo_B"],
    }
    scheduler = PosetWaveScheduler(explicit_edges=cyclic_edges)
    with pytest.raises(PosetCycleError) as exc_info:
        scheduler.build_wave_schedule(repo_filter=["repo_A", "repo_B", "repo_C"])

    assert "Poset cycle detected" in str(exc_info.value)
    assert "repo_A" in str(exc_info.value)


def test_render_ascii_schedule():
    """Validates ASCII table formatting."""
    scheduler = PosetWaveScheduler()
    plan = scheduler.build_wave_schedule(domain_filter="systems-programming")
    rendered = scheduler.render_ascii_schedule(plan)

    assert "POSET TOPOLOGICAL WAVE SCHEDULE PLAN" in rendered
    assert "systems-programming" in rendered
    assert "flowscope" in rendered


def test_render_mermaid_dag():
    """Validates Mermaid diagram generation."""
    scheduler = PosetWaveScheduler()
    plan = scheduler.build_wave_schedule(domain_filter="systems-programming")
    mermaid = scheduler.render_mermaid_dag(plan)

    assert "flowchart TD" in mermaid
    assert "subgraph Wave_" in mermaid
    assert "flowscope" in mermaid


def test_get_upstream_and_downstream_dependencies():
    """Validates upstream and downstream query methods."""
    scheduler = PosetWaveScheduler()
    feed_up = scheduler.get_upstream_dependencies("feed-brain-gh")
    assert "factory_instructions" in feed_up

    fi_down = scheduler.get_downstream_dependents("factory_instructions")
    assert "feed-brain-gh" in fi_down
    assert "cvm" in fi_down
