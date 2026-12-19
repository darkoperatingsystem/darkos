"""Registry client failures in CLI commands end in a clean error, not a traceback (finding 8)."""

import argparse
from pathlib import Path

import pytest

from darkos.commands.oci import OCIRegistryCommand
from darkos.commands.provenance import ProvenanceCommand
from darkos.commands.sbom import SBOMCommand
from darkos.commands.sign import SignCommand, VerifyImageCommand

BAD_URL = "file:///etc/passwd"


def _cases(tmp_path: Path):
    common = dict(image_ref="repo:tag", registry_url=BAD_URL, dir=tmp_path)
    return [
        (SignCommand(), argparse.Namespace(**common, key=None, identity="default", creator="DarkOS")),
        (VerifyImageCommand(), argparse.Namespace(**common, key=None, json=False)),
        (ProvenanceCommand(), argparse.Namespace(**common, prov_action="attest")),
        (SBOMCommand(), argparse.Namespace(**common, sbom_action="inspect", format="cyclonedx", json=False)),
        (OCIRegistryCommand(), argparse.Namespace(registry_url=BAD_URL, dir=tmp_path, registry_action="list")),
    ]


@pytest.mark.parametrize("idx", range(5))
def test_bad_registry_url_exits_1_with_clean_error(tmp_path: Path, capsys, idx: int) -> None:
    command, args = _cases(tmp_path)[idx]
    assert command.execute(args) == 1
    err = capsys.readouterr().err
    assert err.startswith("Error: ")
    assert "scheme" in err


@pytest.mark.parametrize("idx", range(4))
def test_invalid_repo_in_local_storage_exits_1(tmp_path: Path, capsys, idx: int) -> None:
    """R2-7: StorageSecurityError from --dir storage is a clean error too."""
    command, args = _cases(tmp_path)[idx]
    args.registry_url, args.image_ref = None, "Bad_Repo:latest"
    assert command.execute(args) == 1
    assert capsys.readouterr().err.strip()
