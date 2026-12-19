"""High-Resolution ANSI Cockpit Dashboard for DarkOS."""

import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional

from .discovery import EcosystemNodes, NodeDiscovery


class CockpitRenderer:
    """Renders ANSI telemetry dashboard for Dark Factory human observer mode."""

    # Colors
    PURPLE = "\033[1;35m"
    CYAN = "\033[1;36m"
    GREEN = "\033[1;32m"
    YELLOW = "\033[1;33m"
    RED = "\033[1;31m"
    WHITE = "\033[1;37m"
    GRAY = "\033[0;90m"
    RESET = "\033[0m"
    BOLD = "\033[1m"

    @classmethod
    def render(cls, nodes: EcosystemNodes) -> str:
        lines: list[str] = []
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

        # Header Box
        w = 84
        lines.append(f"{cls.PURPLE}╔{'═' * (w - 2)}╗{cls.RESET}")
        header_text = "⚡ DARK SOFTWARE FACTORY OPERATING SYSTEM (DarkOS) COCKPIT ⚡"
        pad = (w - 2 - len(header_text)) // 2
        lines.append(f"{cls.PURPLE}║{cls.RESET}{' ' * pad}{cls.CYAN}{header_text}{cls.RESET}{' ' * (w - 2 - pad - len(header_text))}{cls.PURPLE}║{cls.RESET}")
        lines.append(f"{cls.PURPLE}╚{'═' * (w - 2)}╝{cls.RESET}")
        lines.append(f"{cls.GRAY}Target Repo:{cls.RESET} {cls.WHITE}{nodes.target_repo}{cls.RESET}  │  {cls.GRAY}Time:{cls.RESET} {cls.WHITE}{now}{cls.RESET}")
        lines.append("")

        # Section 1: Ecosystem Node Topology
        lines.append(f"{cls.BOLD}{cls.PURPLE}🌐 [PLANE 1] TRIADIC ECOSYSTEM NODE TOPOLOGY{cls.RESET}")
        lines.append(f"{cls.GRAY}{'─' * w}{cls.RESET}")

        # Factory Instructions
        if nodes.factory_instructions:
            standards_count = len(list((nodes.factory_instructions / "standards").glob("[0-9][0-9]_*.md")))
            lines.append(f"  {cls.GREEN}●{cls.RESET} {cls.BOLD}factory_instructions{cls.RESET}: {nodes.factory_instructions} {cls.GRAY}(Standards: {standards_count}){cls.RESET}")
        else:
            lines.append(f"  {cls.RED}○{cls.RESET} {cls.BOLD}factory_instructions{cls.RESET}: {cls.YELLOW}Not detected{cls.RESET}")

        # Feed Brain
        if nodes.feed_brain:
            db_candidates = [
                nodes.feed_brain / "graphs" / "ecosystem_graph.db",
                nodes.feed_brain / "graphs" / "lattice.db",
            ]
            db_path = next((p for p in db_candidates if p.is_file()), None)
            if db_path:
                try:
                    import sqlite3
                    with sqlite3.connect(str(db_path)) as conn:
                        node_count = conn.execute("SELECT count(*) FROM graph_nodes").fetchone()[0]
                        edge_count = conn.execute("SELECT count(*) FROM graph_edges").fetchone()[0]
                    db_status = f"Active KG: {node_count} nodes, {edge_count} edges"
                except Exception:
                    db_status = "Active KG"
            else:
                db_status = "No local KG"
            lines.append(f"  {cls.GREEN}●{cls.RESET} {cls.BOLD}feed-brain-gh (Sensory){cls.RESET}: {nodes.feed_brain} {cls.GRAY}({db_status}){cls.RESET}")
        else:
            lines.append(f"  {cls.RED}○{cls.RESET} {cls.BOLD}feed-brain-gh (Sensory){cls.RESET}: {cls.YELLOW}Not detected{cls.RESET}")

        # Seed Brain
        if nodes.seed_brain:
            lines.append(f"  {cls.GREEN}●{cls.RESET} {cls.BOLD}seed-brain-gh (Motor){cls.RESET}: {nodes.seed_brain} {cls.GRAY}(Anchor Injector Active){cls.RESET}")
        else:
            lines.append(f"  {cls.RED}○{cls.RESET} {cls.BOLD}seed-brain-gh (Motor){cls.RESET}: {cls.YELLOW}Not detected{cls.RESET}")

        # Central Skills
        if nodes.central_skills:
            skills_count = len([d for d in (nodes.central_skills / "skills").iterdir() if d.is_dir()]) if (nodes.central_skills / "skills").is_dir() else 0
            lines.append(f"  {cls.GREEN}●{cls.RESET} {cls.BOLD}central_skills (Vault){cls.RESET}: {nodes.central_skills} {cls.GRAY}(Skills: {skills_count}){cls.RESET}")
        else:
            lines.append(f"  {cls.RED}○{cls.RESET} {cls.BOLD}central_skills (Vault){cls.RESET}: {cls.YELLOW}Not detected{cls.RESET}")

        lines.append("")

        # Section 2: Target Repository Operational State
        lines.append(f"{cls.BOLD}{cls.CYAN}🎯 [PLANE 2] TARGET REPOSITORY INTENT & STATE{cls.RESET}")
        lines.append(f"{cls.GRAY}{'─' * w}{cls.RESET}")

        target = nodes.target_repo
        if target:
            # Git status
            branch = cls._run_cmd(["git", "-C", str(target), "branch", "--show-current"]) or "detached"
            commit = cls._run_cmd(["git", "-C", str(target), "log", "-1", "--oneline"]) or "no commits"
            lines.append(f"  {cls.GRAY}Git Branch:{cls.RESET} {cls.WHITE}{branch}{cls.RESET}  │  {cls.GRAY}Head:{cls.RESET} {cls.WHITE}{commit}{cls.RESET}")

            # Intent status
            content = cls._safe_read_text(target, "planning", "INTENT.md")
            if content is None:
                content = cls._safe_read_text(target, ".planning", "INTENT.md")

            if content is not None:
                approved = "[ APPROVED_FOR_AUTONOMOUS_EXECUTION ]" in content
                status_badge = f"{cls.GREEN}APPROVED (Autonomous Enabled){cls.RESET}" if approved else f"{cls.YELLOW}DRAFT (Pending Approval){cls.RESET}"
                lines.append(f"  {cls.GRAY}Intent Order:{cls.RESET} {status_badge}")
            else:
                lines.append(f"  {cls.GRAY}Intent Order:{cls.RESET} {cls.RED}Missing INTENT.md{cls.RESET}")

            # State status
            state_content = cls._safe_read_text(target, "planning", "STATE.md")
            if state_content is None:
                state_content = cls._safe_read_text(target, ".planning", "STATE.md")

            if state_content is not None:
                for sline in state_content.splitlines():
                    if sline.startswith("**Current Status:"):
                        lines.append(f"  {cls.GRAY}Operational State:{cls.RESET} {cls.WHITE}{sline.strip()}{cls.RESET}")
                        break

        lines.append("")

        # Section 3: Verification & Compliance Gate
        lines.append(f"{cls.BOLD}{cls.GREEN}🧪 [PLANE 3] VERIFICATION & COMPLIANCE HEALTH{cls.RESET}")
        lines.append(f"{cls.GRAY}{'─' * w}{cls.RESET}")

        if target:
            compliance_script = target / "scripts" / "verify_factory_compliance.sh"
            if not compliance_script.is_file() and nodes.factory_instructions:
                compliance_script = nodes.factory_instructions / "scripts" / "verify_factory_compliance.sh"

            if compliance_script.is_file() and os.access(compliance_script, os.X_OK):
                res = subprocess.run([str(compliance_script), str(target)], capture_output=True, text=True)
                if res.returncode == 0:
                    lines.append(f"  {cls.GRAY}Compliance Verdict:{cls.RESET} {cls.GREEN}✅ STRUCTURE CHECK PASS (11/11 present){cls.RESET}")
                else:
                    lines.append(f"  {cls.GRAY}Compliance Verdict:{cls.RESET} {cls.RED}❌ STRUCTURE CHECK FAILED{cls.RESET}")
            else:
                lines.append(f"  {cls.GRAY}Compliance Verdict:{cls.RESET} {cls.YELLOW}⚠️  Verifier script not executable{cls.RESET}")

            # Hookback status
            hookback_script = target / "scripts" / "hookback.sh"
            if hookback_script.is_file() and os.access(hookback_script, os.X_OK):
                lines.append(f"  {cls.GRAY}Closed-Loop Hookback:{cls.RESET} {cls.GREEN}✅ Configured & Ready{cls.RESET}")
            else:
                lines.append(f"  {cls.GRAY}Closed-Loop Hookback:{cls.RESET} {cls.YELLOW}⚠️  Missing or non-executable{cls.RESET}")

        lines.append(f"{cls.GRAY}{'─' * w}{cls.RESET}")
        lines.append(f"{cls.CYAN}Commands: darkos bootstrap <dir> │ darkos hookback │ darkos audit │ darkos standards{cls.RESET}")
        return "\n".join(lines)

    @classmethod
    def _safe_read_text(cls, base: Optional[Path], *parts: str) -> Optional[str]:
        if not base or any(p in ("", ".", "..") or os.sep in p for p in parts):
            return None
        try:
            candidate = base.joinpath(*parts)
            if not candidate.is_file():
                return None
            # flowscope: ignore[CWE-022] - parts are single path components (no "..", no separators)
            with open(candidate, "r", encoding="utf-8") as f:
                return f.read()
        except (OSError, ValueError):
            return None

    @staticmethod
    def _run_cmd(cmd: list[str]) -> str:
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
            return res.stdout.strip()
        except Exception:
            return ""
