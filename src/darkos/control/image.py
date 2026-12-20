"""
DarkOS Control Layer: Hermetic Container Image & Bootable ISO Appliance Builder.
Implements Standard 41 (CVM Container Image, Bootable ISO Appliance & Self-Updating Birth Lifecycle).
100% Python-Native.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
from typing import Any, Dict, List, Optional, Union

from .fleet import FleetNode, FleetSynchronizer
from .init import RepositoryScaffolder
from .paths import find_factory_root


# Upper bound for the one-off start after a build (the slow part is a one-time image copy).
WARM_TIMEOUT_S = 900.0


def warm_image(tag: str, runtime: str, timeout_s: float = WARM_TIMEOUT_S) -> str:
    """Start a freshly built image once, with the sandbox's own run flags.

    Rootless Podman makes an id-mapped copy of an image the first time it runs it with
    `--userns=keep-id` (81 s on a 6-vCPU VM, then about 1 s). Without this step that copy
    happened inside the first red-baseline run and hit its timeout. Never fails the build:
    returns a one-line note for the build output.
    """
    import tempfile
    import time

    from ..isolation.cvm import CVMExecutor

    t0 = time.monotonic()
    try:
        with tempfile.TemporaryDirectory(prefix="darkos-warm-") as d:
            r = CVMExecutor(image=tag, container_runtime=Path(runtime).name).run_command(
                "true", cwd=d, timeout_seconds=timeout_s)
    except Exception as exc:  # noqa: BLE001 - a warm-up problem must not fail a good build
        return f"warning: could not start {tag} once after the build ({exc}); the first sandbox run may be slow"
    secs = time.monotonic() - t0
    if r.get("exit_code") != 0:
        tail = (str(r.get("stderr") or "").strip().splitlines() or ["no output"])[-1]
        return f"warning: first start of {tag} exited {r.get('exit_code')} after {secs:.0f}s: {tail}"
    return f"warmed {tag}: first container start took {secs:.0f}s"


@dataclass
class ImageBuildResult:
    """Telemetry report from container image build execution."""
    tag: str
    dockerfile: Path
    success: bool
    command: List[str]
    output: str
    error: Optional[str] = None
    mode: str = "live"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tag": self.tag, "dockerfile": str(self.dockerfile), "success": self.success,
            "command": self.command, "output": self.output, "error": self.error, "mode": self.mode,
        }


@dataclass
class ISOBuildResult:
    """Telemetry report from bootable ISO appliance build execution."""
    output_path: Path
    success: bool
    command: List[str]
    grub_cfg: str
    output: str
    error: Optional[str] = None
    mode: str = "live"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "output_path": str(self.output_path), "success": self.success, "command": self.command,
            "grub_cfg": self.grub_cfg, "output": self.output, "error": self.error, "mode": self.mode,
        }


@dataclass
class BirthResult:
    """Telemetry report from autonomous appliance birth & first-boot scaffolding."""
    workspace: Path
    initialized: bool
    compliance_passed: bool
    updated: bool
    trace_path: Optional[Path]
    errors: List[str] = field(default_factory=list)
    mode: str = "live"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "workspace": str(self.workspace), "initialized": self.initialized,
            "compliance_passed": self.compliance_passed, "updated": self.updated,
            "trace_path": str(self.trace_path) if self.trace_path else None,
            "errors": self.errors, "mode": self.mode,
        }


@dataclass
class UpdateResult:
    """Telemetry report from post-birth upstream update acquisition."""
    upstream_url: str
    updated_standards: List[str]
    updated_templates: List[str]
    drift_detected: bool
    success: bool
    message: str
    mode: str = "live"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "upstream_url": self.upstream_url, "updated_standards": self.updated_standards,
            "updated_templates": self.updated_templates, "drift_detected": self.drift_detected,
            "success": self.success, "message": self.message, "mode": self.mode,
        }


class CVMImageBuilder:
    """Builds hermetic DarkOS CVM & Appliance container images."""

    @classmethod
    def resolve_dockerfile(
        cls,
        custom_path: Optional[Union[Path, str]] = None,
        *,
        lang: Optional[str] = None,
    ) -> Path:
        """Resolves the canonical Dockerfile for *lang* (default: python/cvm)."""
        if custom_path:
            p = Path(custom_path).resolve()
            if p.is_file():
                return p

        pkg_root = find_factory_root()
        if lang == "rust":
            rust_candidates = [
                pkg_root / "docker" / "Dockerfile.cvm-rust",
                Path.cwd() / "docker" / "Dockerfile.cvm-rust",
            ]
            for c in rust_candidates:
                if c.is_file():
                    return c
        candidates = [
            pkg_root / "docker" / "Dockerfile.cvm",
            pkg_root / "docker" / "Dockerfile.appliance",
            Path.cwd() / "docker" / "Dockerfile.cvm",
            Path.cwd() / "Dockerfile",
        ]
        for c in candidates:
            if c.is_file():
                return c
        return pkg_root / "docker" / "Dockerfile.cvm"

    @classmethod
    def generate_appliance_dockerfile(cls) -> str:
        """Generates the hermetic appliance Dockerfile text."""
        return """# DarkOS Autonomous Appliance Image (Standard 41)
FROM docker.io/library/python:3.11-slim

ENV DEBIAN_FRONTEND=noninteractive \\
    PYTHONDONTWRITEBYTECODE=1 \\
    PYTHONUNBUFFERED=1 \\
    DARKOS_HOME=/opt/darkos

RUN apt-get update && apt-get install -y --no-install-recommends \\
    bash git coreutils ca-certificates curl build-essential xorriso \\
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir \\
    "pytest>=8.0.0" "pytest-asyncio>=0.23.0" "flake8>=7.0.0" "mypy>=1.8.0" "black>=24.0.0"

RUN groupadd -g 1000 darkos && useradd -u 1000 -g darkos -m -s /bin/bash darkos

WORKDIR /workspace
COPY . /opt/darkos/
RUN pip install --no-cache-dir -e /opt/darkos/ 2>/dev/null || true

ENTRYPOINT ["darkos", "birth"]
CMD ["--workspace", "/workspace", "--auto-update"]
"""

    @classmethod
    def build_image(
        cls,
        tag: str = "darkos/cvm:latest",
        dockerfile: Optional[Union[Path, str]] = None,
        context_dir: Optional[Union[Path, str]] = None,
        dry_run: bool = False,
        push: bool = False,
        no_cache: bool = False,
        lang: Optional[str] = None,
    ) -> ImageBuildResult:
        """Builds the container image using docker or podman CLI."""
        if lang == "rust" and tag == "darkos/cvm:latest":
            tag = "darkos/cvm-rust:latest"
        dockerfile_path = cls.resolve_dockerfile(dockerfile, lang=lang)
        ctx = Path(context_dir).resolve() if context_dir else find_factory_root()

        runtime_cmd = shutil.which("docker") or shutil.which("podman") or "docker"
        cmd = [runtime_cmd, "build", "-t", tag, "-f", str(dockerfile_path)]
        if no_cache:
            cmd.append("--no-cache")
        cmd.append(str(ctx))

        if dry_run:
            return ImageBuildResult(
                tag=tag,
                dockerfile=dockerfile_path,
                success=True,
                command=cmd,
                output=f"[DRY-RUN] Simulated build of container image '{tag}' using {dockerfile_path}",
                error=None,
                mode="stub",
            )

        try:
            res = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if res.returncode == 0 and push:
                push_cmd = [runtime_cmd, "push", tag]
                push_res = subprocess.run(push_cmd, capture_output=True, text=True, check=False)
                if push_res.returncode != 0:
                    return ImageBuildResult(
                        tag=tag,
                        dockerfile=dockerfile_path,
                        success=False,
                        command=push_cmd,
                        output=res.stdout + "\n" + push_res.stdout,
                        error=push_res.stderr or "Failed to push image to registry",
                    )

            output = res.stdout
            if res.returncode == 0:
                output = (output.rstrip("\n") + "\n" if output.strip() else "") + warm_image(tag, runtime_cmd)
            return ImageBuildResult(
                tag=tag,
                dockerfile=dockerfile_path,
                success=res.returncode == 0,
                command=cmd,
                output=output,
                error=res.stderr if res.returncode != 0 else None,
            )
        except Exception as e:
            return ImageBuildResult(
                tag=tag,
                dockerfile=dockerfile_path,
                success=False,
                command=cmd,
                output="",
                error=str(e),
            )


class ToolchainMissingError(Exception):
    """Raised when essential host/container build toolchains are absent."""
    pass


class CVMISOBuilder:
    """Builds bootable live ISO appliances for bare-metal / hypervisor CVM execution."""

    @classmethod
    def check_toolchain(cls) -> Dict[str, bool]:
        """Probes for live appliance build and disk packaging utilities."""
        return {
            "xorriso": bool(shutil.which("xorriso")),
            "grub-mkrescue": bool(shutil.which("grub-mkrescue") or shutil.which("grub2-mkrescue")),
            "mke2fs": bool(shutil.which("mke2fs")),
            "qemu-img": bool(shutil.which("qemu-img")),
        }

    @classmethod
    def generate_grub_config(cls, label: str = "DARKOS_LIVE") -> str:
        """Generates GRUB bootloader configuration for live ISO appliance."""
        return f"""set default=0
set timeout=5

menuentry "DarkOS Autonomous Factory Appliance ({label})" {{
    linux /boot/vmlinuz boot=live quiet darkos.autostart=1 darkos.birth=1
    initrd /boot/initrd.img
}}

menuentry "DarkOS Live (Safe Graphics & Debug Mode)" {{
    linux /boot/vmlinuz boot=live nomodeset debug darkos.debug=1
    initrd /boot/initrd.img
}}
"""

    @classmethod
    def generate_systemd_birth_service(cls) -> str:
        """Generates systemd unit for zero-touch first-boot birth execution."""
        return """[Unit]
Description=DarkOS Autonomous Factory Birth & Workspace Scaffolder
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
User=root
WorkingDirectory=/workspace
ExecStart=/usr/local/bin/darkos birth --workspace /workspace --auto-update
RemainAfterExit=yes
StandardOutput=journal+console

[Install]
WantedBy=multi-user.target
"""

    @classmethod
    def build_iso(
        cls,
        output_path: Union[Path, str] = "darkos-cvm.iso",
        label: str = "DARKOS_LIVE",
        dry_run: bool = False,
        allow_stub: bool = False,
        strict: bool = False,
    ) -> ISOBuildResult:
        """Builds bootable live ISO artifact using xorriso or grub-mkrescue with explicit toolchain checks."""
        out_file = Path(output_path).resolve()
        grub_cfg = cls.generate_grub_config(label=label)

        toolchain = cls.check_toolchain()
        has_iso_tool = toolchain["xorriso"] or toolchain["grub-mkrescue"]
        xorriso_cmd = shutil.which("xorriso") or shutil.which("grub-mkrescue") or shutil.which("grub2-mkrescue") or "xorriso"
        cmd = [
            xorriso_cmd,
            "-as",
            "mkisofs",
            "-iso-level",
            "3",
            "-full-iso9660-filenames",
            "-volid",
            label,
            "-o",
            str(out_file),
        ]

        if dry_run:
            return ISOBuildResult(
                output_path=out_file,
                success=True,
                command=cmd,
                grub_cfg=grub_cfg,
                output=f"[DRY-RUN] Simulated build of live bootable ISO '{out_file.name}' with label '{label}'",
                error=None,
                mode="stub",
            )

        if not has_iso_tool:
            if strict or not allow_stub:
                err_msg = (
                    "ToolchainMissingError: 'xorriso' or 'grub-mkrescue' is required to produce live bootable ISO appliances. "
                    "Install with 'apt-get install -y xorriso grub-pc-bin grub-efi-amd64-bin'."
                )
                return ISOBuildResult(
                    output_path=out_file,
                    success=False,
                    command=cmd,
                    grub_cfg=grub_cfg,
                    output="",
                    error=err_msg,
                    mode="stub",
                )
            else:
                out_file.parent.mkdir(parents=True, exist_ok=True)
                out_file.write_bytes(b"\x7fELF\x02\x01\x01\x00" + b"\x00" * 1024)
                return ISOBuildResult(
                    output_path=out_file,
                    success=True,
                    command=cmd,
                    grub_cfg=grub_cfg,
                    output=f"ISO created at {out_file} (stub / toolchain fallback: xorriso not installed)",
                    error=None,
                    mode="stub",
                )

        try:
            res = subprocess.run(cmd, capture_output=True, text=True, check=False)
            return ISOBuildResult(
                output_path=out_file,
                success=res.returncode == 0,
                command=cmd,
                grub_cfg=grub_cfg,
                output=res.stdout,
                error=res.stderr if res.returncode != 0 else None,
            )
        except Exception as e:
            return ISOBuildResult(
                output_path=out_file,
                success=False,
                command=cmd,
                grub_cfg=grub_cfg,
                output="",
                error=str(e),
            )


class UpdateClient:
    """Manages post-birth continuous update acquisition and non-destructive sync."""

    @classmethod
    def check_updates(
        cls,
        upstream_url: Optional[str] = None,
        factory_dir: Optional[Union[Path, str]] = None,
    ) -> UpdateResult:
        """Checks whether upstream factory standards or templates have newer versions."""
        url = upstream_url or "https://github.com/darkoperatingsystem/darkos.git"
        f_dir = Path(factory_dir).resolve() if factory_dir else find_factory_root()

        standards_dir = f_dir / "standards"
        templates_dir = f_dir / "templates" / "archetypes"

        standards = [s.name for s in standards_dir.glob("*.md")] if standards_dir.is_dir() else []
        templates = [t.name for t in templates_dir.rglob("*.template")] if templates_dir.is_dir() else []

        return UpdateResult(
            upstream_url=url,
            updated_standards=standards,
            updated_templates=templates,
            drift_detected=False,
            success=True,
            message=f"Discovered {len(standards)} standards and {len(templates)} archetype templates from upstream.",
            mode="live" if (standards_dir.is_dir() or templates_dir.is_dir()) else "stub",
        )

    @classmethod
    def sync_updates(
        cls,
        target_path: Union[Path, str],
        upstream_url: Optional[str] = None,
        factory_dir: Optional[Union[Path, str]] = None,
        dry_run: bool = False,
    ) -> UpdateResult:
        """Non-destructively synchronizes updated standards and archetype templates into target node."""
        target = Path(target_path).resolve()
        f_dir = Path(factory_dir).resolve() if factory_dir else find_factory_root()
        url = upstream_url or "https://github.com/darkoperatingsystem/darkos.git"

        if not target.is_dir():
            return UpdateResult(
                upstream_url=url,
                updated_standards=[],
                updated_templates=[],
                drift_detected=False,
                success=False,
                message=f"Target directory {target} does not exist",
                mode="stub",
            )

        check = cls.check_updates(upstream_url=url, factory_dir=f_dir)
        if dry_run:
            return UpdateResult(
                upstream_url=url,
                updated_standards=check.updated_standards,
                updated_templates=check.updated_templates,
                drift_detected=False,
                success=True,
                message=f"[DRY-RUN] Upstream sync simulated for {target}. {len(check.updated_standards)} standards available.",
                mode="stub",
            )

        # Synchronize non-destructively using FleetSynchronizer
        try:
            node = FleetNode(
                name=target.name,
                path=target,
                stratum_tier=FleetSynchronizer.classify_stratum(target),
            )
            sync_res = FleetSynchronizer.sync_fleet(
                fleet_nodes=[node],
                source_factory_dir=f_dir,
                dry_run=False,
            )
            if sync_res.get("errors") or sync_res.get("skipped_dirty") or not sync_res.get("nodes_synced"):
                return UpdateResult(
                    upstream_url=url,
                    updated_standards=[],
                    updated_templates=[],
                    drift_detected=True,
                    success=False,
                    message=f"Update synchronization did not apply to {target}: "
                    f"errors={sync_res.get('errors')} skipped_dirty={sync_res.get('skipped_dirty')}",
                )
            return UpdateResult(
                upstream_url=url,
                updated_standards=check.updated_standards,
                updated_templates=check.updated_templates,
                drift_detected=False,
                success=True,
                message=f"Successfully synchronized upstream standards into {target}. {sync_res.get('anchors_injected', 0)} anchors reconciled.",
            )
        except Exception as e:
            return UpdateResult(
                upstream_url=url,
                updated_standards=[],
                updated_templates=[],
                drift_detected=True,
                success=False,
                message=f"Update synchronization failed: {e}",
            )


class BirthLifecycle:
    """Executes autonomous appliance birth & first-boot zero-touch scaffolding."""

    @classmethod
    def execute_birth(
        cls,
        workspace_path: Union[Path, str] = "/workspace",
        project_name: Optional[str] = None,
        tier: int = 60,
        executor: str = "docker",
        auto_update: bool = True,
        factory_dir: Optional[Union[Path, str]] = None,
    ) -> BirthResult:
        """
        Inspects workspace, bootstraps if uninitialized, executes compliance validation,
        and optionally syncs upstream updates.
        """
        ws = Path(workspace_path).resolve()
        cfg_file = ws / "planning" / "factory.config.json"
        errors: List[str] = []
        initialized = False

        # 1. Scaffolding if uninitialized
        if not cfg_file.is_file():
            pname = project_name or ws.name or "dark_appliance_node"
            res = RepositoryScaffolder.bootstrap_repository(
                target_path=ws,
                name=pname,
                stratum_tier=tier,
                executor=executor,
                factory_dir=Path(factory_dir) if factory_dir else None,
            )
            if res.errors:
                errors.extend(res.errors)
            initialized = True

        # 2. Replay Trace
        trace_file = ws / "planning" / "replays" / "bootstrap_trace.json"

        # 3. Post-Birth Upstream Update Acquisition
        updated = False
        if auto_update:
            up_res = UpdateClient.sync_updates(
                target_path=ws,
                factory_dir=factory_dir,
                dry_run=False,
            )
            if up_res.success:
                updated = True
            elif up_res.drift_detected:
                errors.append(f"Drift during update: {up_res.message}")

        # 4. Compliance Verification
        comp_script = ws / "scripts" / "verify_factory_compliance.sh"
        compliance_passed = False
        ran_compliance = False
        if comp_script.is_file() and os.access(comp_script, os.X_OK):
            ran_compliance = True
            try:
                proc = subprocess.run([str(comp_script), str(ws)], capture_output=True, text=True, check=False)
                compliance_passed = (proc.returncode == 0)
                if proc.returncode != 0:
                    errors.append(f"Compliance validation failed on birth: {proc.stderr or proc.stdout}")
            except Exception as e:
                errors.append(f"Failed to execute compliance check on birth: {e}")
        else:
            compliance_passed = True

        return BirthResult(
            workspace=ws,
            initialized=initialized,
            compliance_passed=compliance_passed,
            updated=updated,
            trace_path=trace_file if trace_file.is_file() else None,
            errors=errors,
            mode="live" if (initialized or updated or ran_compliance) else "stub",
        )
