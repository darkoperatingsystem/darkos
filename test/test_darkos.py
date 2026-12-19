"""Unit and Integration Tests for DarkOS CLI and Orchestrator."""

import json
import re
from pathlib import Path

import pytest
from darkos import __version__
from darkos.cli import main
from darkos.cockpit import CockpitRenderer
from darkos.discovery import NodeDiscovery
from darkos.standards_registry import StandardsRegistry

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_darkos_metadata():
    """__version__ must equal the newest released heading in docs/CHANGELOG.md."""
    changelog = (REPO_ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    released = re.findall(r"^## \[v(\d+\.\d+\.\d+)\]", changelog, flags=re.MULTILINE)
    assert released, "docs/CHANGELOG.md has no released version headings"
    assert __version__ == released[0]


def test_version_is_single_sourced():
    tomllib = pytest.importorskip("tomllib")
    data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert "version" not in data["project"]
    assert "version" in data["project"]["dynamic"]
    assert data["tool"]["setuptools"]["dynamic"]["version"] == {"attr": "darkos.__version__"}


def test_node_discovery(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    eco = tmp_path / "ecosystem"
    cs_dir = eco / "autonomous-ai" / "central_skills"
    cs_dir.mkdir(parents=True)
    target_dir = tmp_path / "workspace" / "darkos"
    target_dir.mkdir(parents=True)

    monkeypatch.setenv("HOME", str(fake_home))
    monkeypatch.setenv("DARKOS_ECOSYSTEM_ROOT", str(eco))
    monkeypatch.delenv("DARKOS_TRUST_REPO_HARMONY", raising=False)
    monkeypatch.delenv("DARKOS_TRUSTED_SUBSTRATE_ROOTS", raising=False)

    # Without an external factory_instructions checkout, discovery falls back to REPO_ROOT.
    nodes = NodeDiscovery.discover(target_dir)
    assert nodes.factory_instructions is not None
    assert nodes.factory_instructions.resolve() == REPO_ROOT.resolve()
    assert nodes.central_skills is not None
    assert nodes.central_skills.resolve() == cs_dir.resolve()
    assert nodes.target_repo.resolve() == target_dir.resolve()

    # When an ecosystem factory_instructions node exists, it takes precedence over the fallback.
    fi_dir = eco / "autonomous-ai" / "factory_instructions"
    fi_dir.mkdir(parents=True)
    nodes_with_eco = NodeDiscovery.discover(target_dir)
    assert nodes_with_eco.factory_instructions is not None
    assert nodes_with_eco.factory_instructions.resolve() == fi_dir.resolve()


def test_cockpit_rendering():
    nodes = NodeDiscovery.discover(REPO_ROOT)
    output = CockpitRenderer.render(nodes)
    assert "DARK SOFTWARE FACTORY OPERATING SYSTEM" in output
    assert "TRIADIC ECOSYSTEM NODE TOPOLOGY" in output
    assert "VERIFICATION & COMPLIANCE HEALTH" in output
    assert "STRUCTURE CHECK PASS (11/11 present)" in output


def test_standards_registry():
    stds = StandardsRegistry.load_standards(REPO_ROOT / "standards")
    on_disk = len(list((REPO_ROOT / "standards").glob("[0-9][0-9]_*.md")))
    assert len(stds) == on_disk >= 51
    numbers = [s.number for s in stds]
    assert numbers == list(range(1, on_disk + 1))


def test_cli_version(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    captured = capsys.readouterr()
    assert __version__ in captured.out


def test_cli_status(capsys):
    ret = main(["status", "-t", str(REPO_ROOT)])
    assert ret == 0
    captured = capsys.readouterr()
    assert "DARK SOFTWARE FACTORY OPERATING SYSTEM" in captured.out


def test_cli_standards_json(capsys, tmp_path, monkeypatch):
    # Discovery probes home-relative sibling checkouts (~/src/grok/...); pin home
    # to an empty dir so the command falls back to this repo's standards.
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    ret = main(["standards", "--json", "-t", str(REPO_ROOT)])
    assert ret == 0
    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert isinstance(data, list)
    on_disk = len(list((REPO_ROOT / "standards").glob("[0-9][0-9]_*.md")))
    assert [d["number"] for d in data] == list(range(1, on_disk + 1))


def test_cli_audit():
    ret = main(["audit", str(REPO_ROOT)])
    assert ret == 0


def test_uri_resolver(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from darkos.uri import URIResolver

    res = URIResolver.parse("darkos://meta/feed-brain-gh/graphs/lattice.db#heading")
    assert res.scheme == "darkos"
    assert res.namespace == "meta"
    assert res.repository == "feed-brain-gh"
    assert res.path == "graphs/lattice.db"
    assert res.fragment == "heading"
    assert res.canonical_uri == "darkos://meta/feed-brain-gh/graphs/lattice.db#heading"

    urn_res = URIResolver.parse("urn:darkfactory:meta:seed-brain-gh:docs")
    assert urn_res.namespace == "meta"
    assert urn_res.repository == "seed-brain-gh"

    gh_url = URIResolver.to_github_url("darkos://meta/feed-brain-gh")
    assert gh_url == "https://github.com/bsommers/feed-brain-gh"

    fake_home = tmp_path / "home"
    fake_home.mkdir()
    monkeypatch.setenv("HOME", str(fake_home))
    monkeypatch.delenv("DARKOS_ROOT", raising=False)
    monkeypatch.delenv("DARKOS_CONTAINER", raising=False)

    fi_dir = tmp_path / "workspace" / "factory_instructions"
    base_dir = tmp_path / "workspace" / "darkos"
    fi_dir.mkdir(parents=True)
    base_dir.mkdir(parents=True)

    p = URIResolver.resolve_path("darkos://grok/factory_instructions", base_dir=base_dir)
    assert p is not None
    assert p.resolve() == fi_dir.resolve()


def test_cli_resolve(capsys, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    monkeypatch.setenv("HOME", str(fake_home))
    monkeypatch.delenv("DARKOS_ROOT", raising=False)
    monkeypatch.delenv("DARKOS_CONTAINER", raising=False)

    fi_dir = tmp_path / "workspace" / "factory_instructions"
    target_dir = tmp_path / "workspace" / "darkos"
    fi_dir.mkdir(parents=True)
    target_dir.mkdir(parents=True)

    ret = main(["resolve", "darkos://grok/factory_instructions", "-t", str(target_dir)])
    assert ret == 0
    captured = capsys.readouterr()
    assert str(fi_dir.resolve()) in captured.out


def test_cli_resolve_github(capsys):
    ret = main(["resolve", "darkos://meta/feed-brain-gh", "--github"])
    assert ret == 0
    captured = capsys.readouterr()
    assert "https://github.com/bsommers/feed-brain-gh" in captured.out


def test_command_registry():
    from darkos.commands import CommandRegistry

    reg = CommandRegistry()
    cmds = reg.list_commands()
    assert "status" in cmds
    assert "bootstrap" in cmds
    assert "init" in cmds
    assert "audit" in cmds
    assert "discover" in cmds
    assert "lang" in cmds
    assert "workspace" in cmds
    assert "fleet" in cmds
    assert "fl" in cmds
    assert "logo" in cmds
    assert "splash" in cmds
    assert len(cmds) >= 15


def test_cli_logo(capsys):
    ret = main(["logo", "-t", str(REPO_ROOT)])
    assert ret == 0
    captured = capsys.readouterr()
    assert "MS-DOS EXECUTIVE" in captured.out
    assert "AUTONOMOUS LIGHTS-OUT OPERATING SYSTEM" in captured.out



def test_cli_logo_plain(capsys):
    ret = main(["logo", "--plain", "-t", str(REPO_ROOT)])
    assert ret == 0
    captured = capsys.readouterr()
    assert "MS-DOS EXECUTIVE" in captured.out
    assert "AUTONOMOUS LIGHTS-OUT OPERATING SYSTEM" in captured.out


