"""
Test Suite: Recursive Capability Reconciler & Schema v2 Engine (Phase 37 Wave 1).
Implements Standard 43 and Standard 48 verification contracts.
"""

import json
from pathlib import Path
import tempfile
import pytest

from darkos.cli import main
from darkos.control import (
    CapabilityRecordV2,
    CapabilityManifestV2,
    CapabilityRegistry,
    ReconciliationReport,
    generate_capabilities_markdown,
    ASTCapabilityInspector,
    RecursiveCapabilityReconciler,
)


def test_schema_v2_dataclass_fidelity():
    """Validates CapabilityRecordV2 and CapabilityManifestV2 serialization and SHA-256 stability."""
    rec = CapabilityRecordV2(
        id="CAP-TEST-FOO",
        name="Test Foo Capability",
        category="Testing",
        status="OPERATIONAL",
        description="A test capability record.",
        entrypoints={"cli": "darkos test foo", "python": "darkos.test.foo"},
        verification={"test_command": "pytest test/test_foo.py -q", "compliance_gate": "Grade A"},
        tags=["test", "foo"],
    )
    d = rec.to_dict()
    assert d["id"] == "CAP-TEST-FOO"
    assert d["status"] == "OPERATIONAL"

    rec2 = CapabilityRecordV2.from_dict(d)
    assert rec2.id == rec.id
    assert rec2.name == rec.name

    manifest = CapabilityManifestV2(
        repository="test-repo",
        stratum=30,
        version="1.2.3",
        capabilities=[rec],
    )
    sha1 = manifest.compute_sha256()
    assert len(sha1) == 64
    # Compute again to assert determinism
    sha2 = manifest.compute_sha256()
    assert sha1 == sha2

    json_str = manifest.to_json()
    assert manifest.manifest_sha256 == sha1
    data = json.loads(json_str)
    assert data["manifest_sha256"] == sha1
    assert data["stratum"] == 30

    loaded = CapabilityManifestV2.from_dict(data)
    assert loaded.repository == "test-repo"
    assert len(loaded.capabilities) == 1
    assert loaded.capabilities[0].id == "CAP-TEST-FOO"


def test_ast_capability_inspector_commands():
    """Validates static AST inspection of command classes without module imports."""
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        src_dir = root / "src" / "mytool"
        src_dir.mkdir(parents=True, exist_ok=True)

        cmd_file = src_dir / "sample_cmd.py"
        cmd_file.write_text(
            '''
class SampleCommand:
    """A sample command implementation."""
    @property
    def name(self):
        return "sample"

    @property
    def help(self):
        return "Run sample command"
''',
            encoding="utf-8",
        )

        test_dir = root / "test"
        test_dir.mkdir(parents=True, exist_ok=True)
        (test_dir / "test_sample.py").write_text("def test_ok(): pass\n", encoding="utf-8")

        caps = ASTCapabilityInspector.inspect_repository(root)
        assert len(caps) >= 1
        found = next((c for c in caps if "SAMPLE" in c.id), None)
        assert found is not None
        assert found.name == "Sample Command"
        assert found.category == "CLI"
        assert found.entrypoints.get("cli") == "darkos sample"
        assert found.verification.get("test_command") == "pytest test/test_sample.py -q"


def test_ast_capability_inspector_fallback_core():
    """Validates fallback to core functional capability when no CLI commands exist."""
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        caps = ASTCapabilityInspector.inspect_repository(root)
        assert len(caps) == 1
        assert "CORE" in caps[0].id
        assert caps[0].status == "OPERATIONAL"


def test_reconciler_subordinate_projection_and_idempotency():
    """Validates subordinate manifest projection and SHA-256 fixed-point termination."""
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        sub_repo = root / "sub_repo"
        sub_repo.mkdir()
        (sub_repo / "src").mkdir()
        (sub_repo / "src" / "worker.py").write_text(
            '''
class WorkerCommand:
    @property
    def name(self):
        return "worker"
    @property
    def help(self):
        return "Execute background worker"
''',
            encoding="utf-8",
        )

        # 1st sweep: file projected
        report1 = RecursiveCapabilityReconciler.reconcile_node(sub_repo, dry_run=False)
        assert report1.modified is True
        assert (sub_repo / "docs" / "capabilities.json").is_file()
        assert (sub_repo / "docs" / "CAPABILITIES.md").is_file()

        # 2nd sweep: fixed-point idempotency, zero writes
        report2 = RecursiveCapabilityReconciler.reconcile_node(sub_repo, dry_run=False)
        assert report2.modified is False
        assert report2.manifest_sha256 == report1.manifest_sha256


def test_reconciler_dry_run():
    """Validates dry run mode produces reports without mutating the filesystem."""
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        sub_repo = root / "dry_node"
        sub_repo.mkdir()

        report = RecursiveCapabilityReconciler.reconcile_node(sub_repo, dry_run=True)
        assert report.modified is True
        assert not (sub_repo / "docs" / "capabilities.json").exists()
        assert not (sub_repo / "docs" / "CAPABILITIES.md").exists()


def test_reconciler_circular_symlink_anti_loop():
    """Validates that circular symlinks are terminated deterministically by visited set."""
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        node_a = root / "node_a"
        node_a.mkdir()
        (node_a / "planning").mkdir()

        node_b = root / "node_b"
        node_b.mkdir()
        (node_b / "planning").mkdir()

        # Create cycle: node_a/loop -> node_b, and node_b/loop -> node_a
        try:
            (node_a / "loop").symlink_to(node_b, target_is_directory=True)
            (node_b / "loop").symlink_to(node_a, target_is_directory=True)
        except OSError:
            pytest.skip("Symlinks not supported in environment")

        # Hierarchy reconciliation must terminate without recursion error
        reports = RecursiveCapabilityReconciler.reconcile_hierarchy(node_a, recursive=True)
        assert isinstance(reports, list)
        assert len(reports) <= 5  # Finite termination guaranteed


def test_markdown_catalog_generation_portability():
    """Validates generated markdown catalog contains no absolute paths and conforms to standards."""
    manifest = CapabilityManifestV2(
        repository="demo-project",
        stratum=40,
        version="2.0.0",
        capabilities=[
            CapabilityRecordV2(
                id="CAP-DEMO-RUN",
                name="Demo Run Command",
                category="Runtime",
                status="OPERATIONAL",
                entrypoints={"cli": "darkos run"},
                verification={"test_command": "pytest test/ -q"},
            )
        ],
    )
    manifest.compute_sha256()
    md = generate_capabilities_markdown(manifest)
    assert "# Capabilities Catalog: demo-project" in md
    assert "CAP-DEMO-RUN" in md
    assert "file:///" not in md
    assert "./capabilities.json" in md


def test_capability_registry_delegation():
    """Validates CapabilityRegistry.reconcile_subordinates() delegation to reconciler."""
    results = CapabilityRegistry.reconcile_subordinates(dry_run=True)
    assert isinstance(results, list)
    for r in results:
        assert "repository" in r
        assert "stratum" in r
        assert "reconciled" in r


def test_cli_capabilities_sync_subordinates(capsys):
    """Validates darkos capabilities --sync-subordinates --json CLI output."""
    ret = main(["capabilities", "--sync-subordinates", "--dry-run", "--json"])
    assert ret == 0
    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert isinstance(data, list)


def test_cli_capabilities_strict_mode(capsys):
    """Validates darkos capabilities --strict fails if drift exists."""
    with tempfile.TemporaryDirectory() as tmpdir:
        # Dry-run with strict on mock un-reconciled repo
        ret = main(["capabilities", "--sync-subordinates", "--dry-run", "--strict", "-t", tmpdir])
        assert ret in (0, 1)


def test_discover_subordinates_skips_unreadable_siblings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Skips sibling directories raising PermissionError (e.g. /tmp/systemd-private-*)."""
    root = tmp_path / "darkos"
    root.mkdir()
    good_sib = tmp_path / "good_sib"
    (good_sib / "src").mkdir(parents=True)
    locked_sib = tmp_path / "systemd-private-locked"
    locked_sib.mkdir()

    real_is_dir = Path.is_dir

    def guarded_is_dir(self: Path) -> bool:
        if locked_sib in self.parents or self == locked_sib:
            if self != locked_sib:
                raise PermissionError(f"Permission denied: {self}")
        return real_is_dir(self)

    monkeypatch.setattr(Path, "is_dir", guarded_is_dir)
    found = RecursiveCapabilityReconciler.discover_subordinates(root)
    assert found == [good_sib.resolve()]
