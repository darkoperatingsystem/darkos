"""
DarkOS Control Layer: Ontological Semantic Firewall Bridge Interface.
Provides integration with bare-metal ontofire binary for SHACL shape validation
and RFC 6902 JSON Patch payload repairs.
"""

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Any, Dict, List, Optional, Union

from ..state_paths import darkos_paths

MISSING_ONTOFIRE_HINT = (
    "Ontological firewall unavailable: ontofire binary not found. "
    "Build it with `cargo build --release` in ontological-firewall, or set ONTOFIRE_BIN."
)


def firewall_checkout() -> Path:
    """The ontological-firewall checkout inside the ecosystem tree (DARKOS_ECOSYSTEM_ROOT)."""
    return darkos_paths().ecosystem_root / "ontologies-semantics" / "ontological-firewall"


class OntoFireBridge:
    """Bridge interface to the Ontological Firewall (ontofire) sovereign semantic engine."""

    @classmethod
    def get_ontofire_binary(cls) -> Optional[Path]:
        """Locates the compiled ontofire binary."""
        env_bin = os.environ.get("ONTOFIRE_BIN")
        checkout = firewall_checkout()
        candidates = [
            env_bin,
            shutil.which("ontofire"),
            str(checkout / "target" / "release" / "ontofire"),
            str(checkout / "target" / "debug" / "ontofire"),
            str(Path.home() / ".cargo" / "bin" / "ontofire"),
        ]
        for c in candidates:
            if c and Path(c).is_file() and os.access(c, os.X_OK):
                return Path(c).resolve()
        return None

    @classmethod
    def get_shapes_dir(cls) -> Optional[Path]:
        """Locates the default canonical SHACL shapes directory."""
        env_dir = os.environ.get("ONTOFIRE_SHAPES_DIR")
        candidates = [
            env_dir,
            str(firewall_checkout() / "shapes"),
            str(Path.cwd() / "shapes"),
            str(Path.cwd() / "ontology" / "shapes"),
        ]
        for c in candidates:
            if c and Path(c).is_dir():
                return Path(c).resolve()
        return None

    @classmethod
    def get_ontologies_dir(cls) -> Optional[Path]:
        """Locates the default canonical ontologies directory."""
        env_dir = os.environ.get("ONTOFIRE_ONTOLOGY_DIR")
        candidates = [
            env_dir,
            str(firewall_checkout() / "ontologies"),
            str(Path.cwd() / "ontologies"),
            str(Path.cwd() / "ontology"),
        ]
        for c in candidates:
            if c and Path(c).is_dir():
                return Path(c).resolve()
        return None

    @classmethod
    def resolve_shape(cls, shape: Union[str, Path]) -> Optional[Path]:
        """Resolves a shape path by checking exact path or searching default shapes dir."""
        sp = Path(shape)
        if sp.is_file():
            return sp.resolve()
        shapes_dir = cls.get_shapes_dir()
        if shapes_dir:
            cand = shapes_dir / sp.name
            if cand.is_file():
                return cand.resolve()
            if not sp.name.endswith(".ttl"):
                cand_ttl = shapes_dir / f"{sp.name}.shacl.ttl"
                if cand_ttl.is_file():
                    return cand_ttl.resolve()
                cand_ttl2 = shapes_dir / f"{sp.name}.ttl"
                if cand_ttl2.is_file():
                    return cand_ttl2.resolve()
        return None

    @classmethod
    def validate_payload(
        cls,
        payload_or_path: Union[str, Path, Dict[str, Any]],
        shape_path: Optional[Union[str, Path]] = None,
        ontology_path: Optional[Union[str, Path]] = None,
        fail_on_warning: bool = False,
        quiet: bool = True,
    ) -> Dict[str, Any]:
        """Validates a payload against formal ontologies and SHACL shapes via ontofire."""
        binary = cls.get_ontofire_binary()
        if not binary:
            return {
                "is_valid": False,
                "violations_count": 1,
                "violations": [{"claim": MISSING_ONTOFIRE_HINT, "failed_rule": "ontofire"}],
                "duration_ms": 0.0,
                "raw_report": {},
                "returncode": 1,
                "skipped": False,
            }

        temp_file = None
        target_path: Path

        if isinstance(payload_or_path, dict):
            fd, tmp = tempfile.mkstemp(suffix=".json")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(payload_or_path, f, indent=2)
            temp_file = tmp
            target_path = Path(tmp)
        elif isinstance(payload_or_path, (str, Path)):
            p = Path(payload_or_path)
            if p.is_file():
                target_path = p.resolve()
            else:
                text_content = str(payload_or_path)
                suffix = ".ttl" if ("@prefix" in text_content or " a " in text_content) else ".json"
                fd, tmp = tempfile.mkstemp(suffix=suffix)
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    f.write(text_content)
                temp_file = tmp
                target_path = Path(tmp)
        else:
            return {
                "is_valid": False,
                "violations_count": 1,
                "violations": [{"claim": f"Unsupported payload type: {type(payload_or_path)}"}],
                "duration_ms": 0.0,
                "raw_report": {},
                "returncode": 1,
                "skipped": False,
            }

        try:
            cmd = [str(binary), "check", "--format", "json"]
            if shape_path:
                resolved_shape = cls.resolve_shape(shape_path)
                cmd.extend(["-s", str(resolved_shape or shape_path)])
            if ontology_path:
                cmd.extend(["-o", str(ontology_path)])
            if fail_on_warning:
                cmd.append("--fail-on-warning")
            if quiet:
                cmd.append("--quiet")
            cmd.append(str(target_path))

            res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=30)
            parsed: Dict[str, Any] = {}
            if res.stdout.strip():
                try:
                    parsed = json.loads(res.stdout)
                except ValueError:
                    pass

            if parsed and "summary" in parsed:
                summary = parsed.get("summary", {})
                is_valid = summary.get("invalid_files", 0) == 0 and res.returncode == 0
                violations = []
                for file_res in parsed.get("results", []):
                    for v in file_res.get("report", {}).get("violations", []):
                        violations.append(v)

                return {
                    "is_valid": is_valid,
                    "violations_count": len(violations),
                    "violations": violations,
                    "duration_ms": summary.get("total_duration_ms", 0.0),
                    "raw_report": parsed,
                    "returncode": res.returncode,
                    "skipped": False,
                }
            else:
                return {
                    "is_valid": res.returncode == 0,
                    "violations_count": 0 if res.returncode == 0 else 1,
                    "violations": [{"claim": res.stderr.strip() or res.stdout.strip()}] if res.returncode != 0 else [],
                    "duration_ms": 0.0,
                    "raw_report": {"stdout": res.stdout, "stderr": res.stderr},
                    "returncode": res.returncode,
                    "skipped": False,
                }
        finally:
            if temp_file and os.path.exists(temp_file):
                try:
                    os.remove(temp_file)
                except OSError:
                    pass

    @classmethod
    def repair_payload(
        cls,
        payload_path: Union[str, Path],
        in_place: bool = False,
        shape_path: Optional[Union[str, Path]] = None,
        ontology_path: Optional[Union[str, Path]] = None,
    ) -> Dict[str, Any]:
        """Computes and applies RFC 6902 JSON Patch repairs to a target file via ontofire."""
        binary = cls.get_ontofire_binary()
        if not binary:
            return {"success": False, "error": MISSING_ONTOFIRE_HINT}

        p = Path(payload_path).resolve()
        if not p.is_file():
            return {"success": False, "error": f"Payload file not found: {p}"}

        cmd = [str(binary), "repair"]
        if in_place:
            cmd.append("--in-place")
        else:
            cmd.append("--dry-run")
        if shape_path:
            resolved_shape = cls.resolve_shape(shape_path)
            cmd.extend(["-s", str(resolved_shape or shape_path)])
        if ontology_path:
            cmd.extend(["-o", str(ontology_path)])
        cmd.append(str(p))

        try:
            res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=30)
            return {
                "success": res.returncode == 0,
                "output": res.stdout.strip(),
                "error": res.stderr.strip() if res.returncode != 0 else None,
            }
        except Exception as e:
            return {"success": False, "error": str(e)}
