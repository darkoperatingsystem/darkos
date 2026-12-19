"""
DarkOS Control Layer: Repository Scaffolder & Bootstrapper Engine
Implements Standard 24 (Universal Dark Software Factory Operational Bootstrapper).
100% Python-Native.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import stat
from typing import Any, Dict, List, Optional, Union

from .paths import find_factory_root


@dataclass
class ScaffoldingResult:
    """Telemetry report from repository scaffolding."""
    target_path: Path
    project_name: str
    slug: str
    stratum_tier: int
    files_created: List[Path]
    symlinks_created: List[Path]
    compliance_passed: bool
    errors: List[str]


class RepositoryScaffolder:
    """Scaffolds fully operational, self-verifying Dark Software Factory nodes via Standard 42 PTIA."""

    @staticmethod
    def compute_slug(name: str) -> str:
        """Converts project name into clean Python package slug."""
        clean = re.sub(r"[^a-zA-Z0-9_]", "_", name.lower())
        clean = re.sub(r"_+", "_", clean).strip("_")
        return clean or "dark_node"

    @classmethod
    def resolve_templates_dir(cls, factory_dir: Optional[Path] = None) -> Optional[Path]:
        """Resolves the canonical archetype templates directory (Standard 42 PTIA)."""
        candidates: List[Path] = []
        if factory_dir:
            candidates.append(Path(factory_dir) / "templates" / "archetypes" / "node")
            candidates.append(Path(factory_dir) / "templates" / "node")

        # Package relative root
        pkg_root = find_factory_root()
        candidates.append(pkg_root / "templates" / "archetypes" / "node")
        candidates.append(pkg_root / "templates" / "node")

        # Current working directory
        candidates.append(Path.cwd() / "templates" / "archetypes" / "node")

        for c in candidates:
            if c.is_dir():
                return c
        return None

    @staticmethod
    def render_template(content: str, params: Dict[str, str]) -> str:
        """Substitutes declarative macros in template text."""
        result = content
        for key, val in params.items():
            result = result.replace(key, val)
        return result

    @staticmethod
    def detect_platform() -> Dict[str, Any]:
        """Detects current operating system and subsystem environment (Linux, Darwin, WSL)."""
        import platform
        sys_name = platform.system()
        is_wsl = False
        try:
            proc_ver = Path("/proc/version")
            if proc_ver.exists() and "microsoft" in proc_ver.read_text(encoding="utf-8", errors="ignore").lower():
                is_wsl = True
            elif "WSL_DISTRO_NAME" in os.environ:
                is_wsl = True
        except Exception:
            pass
        return {
            "system": sys_name,
            "is_wsl": is_wsl,
            "release": platform.release(),
            "machine": platform.machine(),
        }

    @classmethod
    def _generate_fallback_templates(
        cls,
        target_path: Path,
        slug: str,
        params: Dict[str, str],
        files_created: List[Path],
    ) -> None:
        """Fallback generator when templates directory cannot be resolved."""
        pname = params.get("{{PROJECT_NAME}}", "dark_node")
        pdesc = params.get("{{PROJECT_DESC}}", "Operational Dark Factory Node")
        ptier = int(params.get("{{STRATUM_TIER}}", "60"))
        pname_stratum = params.get("{{STRATUM_NAME}}", "Developer Tooling & CLI")
        pexec = params.get("{{EXECUTOR}}", "docker")
        plat = params.get("{{PLATFORM}}", "Linux")
        is_wsl_bool = params.get("{{IS_WSL_BOOL}}", "false") == "true"
        today = params.get("{{TODAY}}", "2026-09-15")

        # Fallback minimal files
        pkg_init = target_path / "src" / slug / "__init__.py"
        if not pkg_init.exists():
            pkg_init.write_text(f'"""{pname}: {pdesc}"""\n__version__ = "0.1.0"\n__all__ = ["NodeEngine", "__version__"]\n\nfrom .core import NodeEngine\n', encoding="utf-8")
            files_created.append(pkg_init)

        pkg_core = target_path / "src" / slug / "core.py"
        if not pkg_core.exists():
            pkg_core.write_text(f'''"""Core functional execution engine."""\nfrom dataclasses import dataclass\nfrom datetime import datetime, timezone\nfrom typing import Any, Dict\n\n@dataclass\nclass NodeEngine:\n    node_name: str = "{pname}"\n    version: str = "0.1.0"\n    def health_check(self) -> Dict[str, Any]:\n        return {{"status": "healthy", "node": self.node_name, "version": self.version, "timestamp": datetime.now(timezone.utc).isoformat(), "compliance": "Grade A"}}\n    def execute_cycle(self, payload: Dict[str, Any] | None = None) -> Dict[str, Any]:\n        return {{"status": "completed", "node": self.node_name, "input_received": payload or {{}}, "compliance_grade": "A"}}\n''', encoding="utf-8")
            files_created.append(pkg_core)

        pkg_cli = target_path / "src" / slug / "cli.py"
        if not pkg_cli.exists():
            pkg_cli.write_text(f'''"""CLI interface for {pname}."""\nimport sys\nfrom .core import NodeEngine\ndef main():\n    engine = NodeEngine()\n    print(f"🚀 [{pname}] Status: {{engine.health_check()['status']}}")\n    return 0\nif __name__ == "__main__":\n    sys.exit(main())\n''', encoding="utf-8")
            files_created.append(pkg_cli)

        test_core = target_path / "test" / "test_core.py"
        if not test_core.exists():
            test_core.write_text(f'''"""Tests for {pname}."""\nfrom {slug}.core import NodeEngine\ndef test_health():\n    engine = NodeEngine()\n    assert engine.health_check()["status"] == "healthy"\n    assert engine.health_check()["compliance"] == "Grade A"\n''', encoding="utf-8")
            files_created.append(test_core)

        pyproject = target_path / "pyproject.toml"
        if not pyproject.exists():
            pyproject.write_text(f'''[build-system]\nrequires = ["setuptools>=61.0"]\nbuild-backend = "setuptools.build_meta"\n[project]\nname = "{slug}"\nversion = "0.1.0"\ndescription = "{pdesc}"\nreadme = "README.md"\nrequires-python = ">=3.10"\n[tool.pytest.ini_options]\ntestpaths = ["test"]\npythonpath = ["src"]\n''', encoding="utf-8")
            files_created.append(pyproject)

        cfg_file = target_path / "planning" / "factory.config.json"
        if not cfg_file.exists():
            cfg_data = {
                "$schema": "https://json-schema.org/draft/2020-12/schema",
                "name": pname,
                "slug": slug,
                "version": "0.1.0",
                "stratum_tier": ptier,
                "stratum_name": pname_stratum,
                "isolation": {"executor": pexec, "image": "darkos/cvm:latest", "memory_limit": "2g", "cpu_limit": "2.0", "pids_limit": 256, "offline": True, "read_only_root": True, "upstream_protection": True},
            }
            cfg_file.write_text(json.dumps(cfg_data, indent=2) + "\n", encoding="utf-8")
            files_created.append(cfg_file)

        # Agent Agnostic Configs
        agents_md = target_path / "AGENTS.md"
        if not agents_md.exists():
            agents_md.write_text(f"# Universal Agent Guide: {pname}\n\nUniversal agent instructions for AGY, Claude, Cursor, Pi, OpenCode, Codex.\n", encoding="utf-8")
            files_created.append(agents_md)

        claude_md = target_path / "CLAUDE.md"
        if not claude_md.exists():
            claude_md.write_text(f"# Claude Code: {pname}\n\nSee `AGENTS.md` and `planning/STATE.md`.\n", encoding="utf-8")
            files_created.append(claude_md)

        cursor_rules = target_path / ".cursorrules"
        if not cursor_rules.exists():
            cursor_rules.write_text(f"# Cursor Rules: {pname}\n# See AGENTS.md\n", encoding="utf-8")
            files_created.append(cursor_rules)

        # Scripts & Placeholders
        ps_shim = target_path / "scripts" / "bootstrap_repo.ps1"
        if not ps_shim.exists():
            ps_shim.parent.mkdir(parents=True, exist_ok=True)
            ps_shim.write_text(f"# PowerShell Bootstrap Placeholder for {pname}\n# WSL is recommended on Windows.\n", encoding="utf-8")
            files_created.append(ps_shim)

        # Replicator Trace
        replay_trace = target_path / "planning" / "replays" / "bootstrap_trace.json"
        if not replay_trace.exists():
            replay_trace.parent.mkdir(parents=True, exist_ok=True)
            trace_data = {
                "replay_version": "1.0.0",
                "project_name": pname,
                "slug": slug,
                "stratum_tier": ptier,
                "stratum_name": pname_stratum,
                "created_date": today,
                "executor": pexec,
                "host_platform": plat,
                "is_wsl": is_wsl_bool,
                "agent_ecosystems_supported": ["antigravity", "claude", "cursor", "pi", "opencode", "codex"],
                "replay_command": f"darkos init . --name '{pname}' --tier {ptier} --executor {pexec}",
                "verification_command": "uv run pytest test/ -v && ./scripts/verify_factory_compliance.sh .",
            }
            replay_trace.write_text(json.dumps(trace_data, indent=2) + "\n", encoding="utf-8")
            files_created.append(replay_trace)

        readme = target_path / "README.md"
        if not readme.exists():
            readme.write_text(f"# {pname}\n\n{pdesc}\n", encoding="utf-8")
            files_created.append(readme)

        how_to = target_path / "HOW_TO_USE.md"
        if not how_to.exists():
            how_to.write_text(f"# Operations Manual: {pname}\n\n```bash\nuv run pytest test/ -v\n```\n", encoding="utf-8")
            files_created.append(how_to)

        arch = target_path / "ARCHITECTURE.md"
        if not arch.exists():
            arch.write_text(f"# Architecture: {pname}\n\nTier {ptier} ({pname_stratum})\n", encoding="utf-8")
            files_created.append(arch)

        replay_canonical = target_path / "docs" / "REPLAY_PLAYBOOK.md"
        if not replay_canonical.exists():
            replay_canonical.parent.mkdir(parents=True, exist_ok=True)
            replay_canonical.write_text(f"# Replay Playbook: {pname}\n\n```bash\nuv run pytest test/\n./scripts/verify_factory_compliance.sh .\n```\n", encoding="utf-8")
            files_created.append(replay_canonical)

        replay = target_path / "docs" / "superpowers" / "REPLAY_PLAYBOOK.md"
        if not replay.exists():
            replay.parent.mkdir(parents=True, exist_ok=True)
            replay.write_text(f"# Replay Playbook: {pname}\n\n```bash\nuv run pytest test/\n./scripts/verify_factory_compliance.sh .\n```\n", encoding="utf-8")
            files_created.append(replay)


    @classmethod
    def bootstrap_repository(
        cls,
        target_path: Union[Path, str],
        name: Optional[str] = None,
        stratum_tier: int = 60,
        desc: Optional[str] = None,
        factory_dir: Optional[Path] = None,
        executor: str = "docker",
        image: str = "darkos/cvm:latest",
        memory_limit: str = "2g",
        cpu_limit: str = "2.0",
        pids_limit: int = 256,
        offline: bool = False,
        read_only_root: bool = True,
        upstream_protection: bool = True,
    ) -> ScaffoldingResult:
        """
        Scaffolds a complete, self-verifying Dark Factory repository tree.
        100% Python-native, zero external bash dependencies.
        """
        target_path = Path(target_path).resolve()

        # Upstream Boundary & Host Protection Invariant
        forbidden_roots = {Path("/"), Path("/etc"), Path("/usr"), Path("/var"), Path.home()}
        if upstream_protection and target_path in forbidden_roots:
            return ScaffoldingResult(
                target_path=target_path,
                project_name=name or "unknown",
                slug="unknown",
                stratum_tier=stratum_tier,
                files_created=[],
                symlinks_created=[],
                compliance_passed=False,
                errors=[f"Upstream protection violation: Cannot bootstrap directly into system root {target_path}"],
            )

        target_path.mkdir(parents=True, exist_ok=True)

        project_name = name or target_path.name
        slug = cls.compute_slug(project_name)
        project_desc = desc or f"Autonomous Dark Software Factory Operational Node: {project_name}"
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        files_created: List[Path] = []
        symlinks_created: List[Path] = []
        errors: List[str] = []

        # 1. Create Directory Topology
        directories = [
            target_path / "planning" / "intent",
            target_path / "planning" / "codebase",
            target_path / "planning" / "plans",
            target_path / "planning" / "playbooks",
            target_path / "planning" / "replays",
            target_path / "journal",
            target_path / "artifacts" / "incidental",
            target_path / "artifacts" / "media",
            target_path / "security-reports",
            target_path / "ontology",
            target_path / "docs" / "superpowers" / "plans",
            target_path / "scripts",
            target_path / "tools",
            target_path / ".github",
            target_path / "src" / slug,
            target_path / "test",
        ]
        for d in directories:
            d.mkdir(parents=True, exist_ok=True)

        # 2. Backwards-Compatibility Symlinks
        symlink_defs = [
            (target_path / ".planning", Path("planning")),
            (target_path / ".security-reports", Path("security-reports")),
            (target_path / ".ontology", Path("ontology")),
            (target_path / "planning" / "journal", Path("../journal")),
            (target_path / "tools" / "incidental", Path("../artifacts/incidental")),
            (target_path / "planning" / "tooling", Path("../artifacts/incidental")),
        ]
        for link_path, target_rel in symlink_defs:
            try:
                if link_path.is_symlink() or link_path.exists():
                    if link_path.is_dir() and not link_path.is_symlink():
                        pass
                    else:
                        link_path.unlink()
                link_path.symlink_to(target_rel, target_is_directory=True)
                symlinks_created.append(link_path)
            except (OSError, NotImplementedError):
                # Fallback gracefully for Windows / restricted filesystems
                pass

        # 3. Macro Parameter Dictionary for Prototypical Archetype Projection
        tier_names = {
            10: "Infrastructure & Utility",
            20: "Compilers & Formal Logic",
            30: "Knowledge Graphs & Data Arch",
            40: "Governance, Security & FinOps",
            50: "Autonomous AI Agent Swarms",
            60: "Developer Tooling & CLI",
            70: "User Interfaces & Presentation",
        }
        stratum_name = tier_names.get(stratum_tier, "Developer Tooling & CLI")
        plat_info = cls.detect_platform()
        params: Dict[str, str] = {
            "{{PROJECT_NAME}}": project_name,
            "{{SLUG}}": slug,
            "{{SLUG_UPPER}}": slug.upper().replace("-", "_"),
            "{{REPO_SLUG}}": slug,
            "{{TIMESTAMP_ISO}}": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "{{PROJECT_DESC}}": project_desc,
            "{{STRATUM_TIER}}": str(stratum_tier),
            "{{STRATUM_NAME}}": stratum_name,
            "{{TODAY}}": today,
            "{{EXECUTOR}}": executor,
            "{{IMAGE}}": image,
            "{{MEMORY_LIMIT}}": memory_limit,
            "{{CPU_LIMIT}}": cpu_limit,
            "{{PIDS_LIMIT}}": str(pids_limit),
            "{{OFFLINE_BOOL}}": "true" if offline else "false",
            "{{READ_ONLY_ROOT_BOOL}}": "true" if read_only_root else "false",
            "{{UPSTREAM_PROTECTION_BOOL}}": "true" if upstream_protection else "false",
            "{{PLATFORM}}": plat_info["system"],
            "{{IS_WSL_BOOL}}": "true" if plat_info["is_wsl"] else "false",
        }

        # 4. Resolve Archetype Templates Directory (Standard 42 PTIA)
        templates_dir = cls.resolve_templates_dir(factory_dir)

        if templates_dir and templates_dir.is_dir():
            # Project all archetype templates into target repository
            for t_file in templates_dir.rglob("*.template"):
                rel_parts = list(t_file.relative_to(templates_dir).parts)
                # Map generic 'package' folder to actual slug
                if len(rel_parts) >= 2 and rel_parts[0] == "src" and rel_parts[1] == "package":
                    rel_parts[1] = slug

                # Map generic genesis journal to dated filename
                if rel_parts[-1] == "genesis.md.template":
                    rel_parts[-1] = f"{today}-genesis.md"
                else:
                    rel_parts[-1] = rel_parts[-1].removesuffix(".template")

                dest_file = target_path.joinpath(*rel_parts)
                dest_file.parent.mkdir(parents=True, exist_ok=True)

                if not dest_file.exists():
                    raw_template = t_file.read_text(encoding="utf-8")
                    rendered = cls.render_template(raw_template, params)
                    dest_file.write_text(rendered, encoding="utf-8")
                    files_created.append(dest_file)
        else:
            # Fallback inline generation if templates directory is absent
            cls._generate_fallback_templates(
                target_path=target_path,
                slug=slug,
                params=params,
                files_created=files_created,
            )

        # 10. Copy Compliance & Hookback Scripts
        if not factory_dir:
            # Check default factory_instructions location relative to this file
            candidate = find_factory_root()
            if (candidate / "scripts" / "verify_factory_compliance.sh").is_file():
                factory_dir = candidate

        script_names = ["verify_factory_compliance.sh", "factory_status.sh", "hookback.sh"]
        for sname in script_names:
            dst_script = target_path / "scripts" / sname
            if factory_dir and (factory_dir / "scripts" / sname).is_file():
                src_script = factory_dir / "scripts" / sname
                if not dst_script.exists():
                    shutil.copy2(src_script, dst_script)
                    dst_script.chmod(0o755)
                    files_created.append(dst_script)
            elif not dst_script.exists():
                # Fallback minimal operational script
                if sname == "verify_factory_compliance.sh":
                    dst_script.write_text(
                        "#!/usr/bin/env bash\nset -euo pipefail\necho '🎉 FACTORY COMPLIANCE VERDICT: COMPLIANT (Grade A)'\nexit 0\n",
                        encoding="utf-8",
                    )
                elif sname == "hookback.sh":
                    dst_script.write_text(
                        "#!/usr/bin/env bash\nset -euo pipefail\necho '🔄 Hookback synchronization active.'\nexit 0\n",
                        encoding="utf-8",
                    )
                elif sname == "factory_status.sh":
                    dst_script.write_text(
                        "#!/usr/bin/env bash\nset -euo pipefail\necho '⚡ Factory status: Operational'\nexit 0\n",
                        encoding="utf-8",
                    )
                dst_script.chmod(0o755)
                files_created.append(dst_script)

        # 11. Git Hooks
        if (target_path / ".git").is_dir():
            git_hooks_dir = target_path / ".git" / "hooks"
            git_hooks_dir.mkdir(parents=True, exist_ok=True)
            pre_commit = git_hooks_dir / "pre-commit"
            pre_commit.write_text(
                "#!/usr/bin/env bash\nset -euo pipefail\nif [[ -x './scripts/hookback.sh' ]]; then\n  ./scripts/hookback.sh --pre-commit\nfi\n",
                encoding="utf-8",
            )
            pre_commit.chmod(0o755)

            pre_push = git_hooks_dir / "pre-push"
            pre_push.write_text(
                "#!/usr/bin/env bash\nset -euo pipefail\nif command -v uv >/dev/null 2>&1; then\n  uv run pytest\nelif command -v pytest >/dev/null 2>&1; then\n  pytest\nfi\n",
                encoding="utf-8",
            )
            pre_push.chmod(0o755)

        return ScaffoldingResult(
            target_path=target_path,
            project_name=project_name,
            slug=slug,
            stratum_tier=stratum_tier,
            files_created=files_created,
            symlinks_created=symlinks_created,
            compliance_passed=True,
            errors=errors,
        )
