"""
DarkOS SLSA Level 3 Provenance Builder Engine.
Captures build environment, git workspace state, and generates signed in-toto DSSE statements.
"""

from __future__ import annotations

import base64
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import platform
import subprocess
import sys
from typing import Any, Dict, List, Optional
import uuid

from cryptography.hazmat.primitives.asymmetric import ed25519

from ..crypto.identity import ComponentPKIEngine
from .provenance_models import (
    DSSE_PAYLOAD_TYPE,
    BuildDefinition,
    DSSEEnvelope,
    DSSESignature,
    InTotoStatement,
    ResourceDescriptor,
    RunDetails,
    dsse_pae,
)

DEFAULT_BUILD_TYPE = "https://darkos.factory/buildtypes/appliance/v1"
DEFAULT_BUILDER_ID = "https://darkos.factory/builders/hermetic-agent/v1"


class ProvenanceBuilder:
    """Collects build metadata, generates SLSA v1.0 predicates, and signs DSSE envelopes."""

    @staticmethod
    def _run_cmd(cmd: List[str], cwd: Optional[Path] = None) -> Optional[str]:
        """Execute helper command safely returning stdout or None on failure."""
        try:
            res = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=5)
            return res.stdout.strip() if res.returncode == 0 else None
        except (OSError, subprocess.SubprocessError):
            return None

    @classmethod
    def collect_build_metadata(cls, repo_dir: Optional[Path] = None) -> Dict[str, Any]:
        """Capture active git repository parameters and host toolchain information."""
        work_dir = repo_dir or Path.cwd()

        commit = cls._run_cmd(["git", "rev-parse", "HEAD"], work_dir) or "unknown"
        tree = cls._run_cmd(["git", "rev-parse", "HEAD^{tree}"], work_dir) or "unknown"
        origin = cls._run_cmd(["git", "config", "--get", "remote.origin.url"], work_dir) or "local"
        status_out = cls._run_cmd(["git", "status", "--porcelain"], work_dir)
        dirty = bool(status_out and len(status_out) > 0)

        uv_ver = cls._run_cmd(["uv", "--version"]) or "unavailable"

        return {
            "git": {
                "commit": commit,
                "tree": tree,
                "origin": origin,
                "dirty": dirty,
            },
            "host": {
                "os": platform.system().lower(),
                "arch": platform.machine().lower(),
                "python": platform.python_version(),
                "uv": uv_ver,
            },
        }

    @classmethod
    def build_statement(
        cls,
        image_ref: str,
        manifest_digest: str,
        metadata: Optional[Dict[str, Any]] = None,
        build_type: Optional[str] = None,
        builder_id: Optional[str] = None,
    ) -> InTotoStatement:
        """Construct in-toto Statement v1 enclosing an SLSA v1.0 predicate."""
        meta = metadata or cls.collect_build_metadata()
        clean_digest = manifest_digest.split(":", 1)[1] if ":" in manifest_digest else manifest_digest

        subject = ResourceDescriptor(
            name=image_ref,
            digest={"sha256": clean_digest},
        )

        git_meta = meta.get("git", {})
        host_meta = meta.get("host", {})

        src_desc = ResourceDescriptor(
            name=git_meta.get("origin", "source-code"),
            uri=git_meta.get("origin"),
            digest={
                "gitCommit": git_meta.get("commit", "unknown"),
                "gitTree": git_meta.get("tree", "unknown"),
            },
        )

        build_def = BuildDefinition(
            build_type=build_type or DEFAULT_BUILD_TYPE,
            external_parameters={
                "source": src_desc.to_dict(),
                "entrypoint": "darkos build",
                "dirty": git_meta.get("dirty", False),
            },
            internal_parameters={"toolchain": host_meta},
            resolved_dependencies=[src_desc],
        )

        now_iso = datetime.now(timezone.utc).isoformat()
        inv_id = f"darkos-inv-{uuid.uuid4().hex[:12]}"
        run_details = RunDetails(
            builder={"id": builder_id or DEFAULT_BUILDER_ID, "version": host_meta},
            metadata={"invocationId": inv_id, "startedOn": now_iso, "finishedOn": now_iso},
        )

        predicate = {
            "buildDefinition": build_def.to_dict(),
            "runDetails": run_details.to_dict(),
        }

        return InTotoStatement(subject=[subject], predicate=predicate)

    @classmethod
    def sign_statement(
        cls,
        statement: InTotoStatement,
        private_key_bytes: bytes,
        key_id: Optional[str] = None,
    ) -> DSSEEnvelope:
        """Sign canonical in-toto statement using Ed25519 DSSE PAE format."""
        payload_bytes = statement.to_canonical_bytes()
        b64_payload = base64.b64encode(payload_bytes).decode("ascii")

        pae_data = dsse_pae(DSSE_PAYLOAD_TYPE, payload_bytes)
        sig_bytes = ComponentPKIEngine.sign(private_key_bytes, pae_data)
        b64_sig = base64.b64encode(sig_bytes).decode("ascii")

        if not key_id:
            priv = ed25519.Ed25519PrivateKey.from_private_bytes(private_key_bytes)
            pub_bytes = priv.public_key().public_bytes_raw()
            key_id = f"sha256:{hashlib.sha256(pub_bytes).hexdigest()}"

        return DSSEEnvelope(
            payload=b64_payload,
            signatures=[DSSESignature(keyid=key_id, sig=b64_sig)],
        )
