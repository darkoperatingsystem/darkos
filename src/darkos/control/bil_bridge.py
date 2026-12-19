"""
DarkOS Control Layer: Ontological Formal Logic Verifier (`dsfo:FormalLogicVerifierRole`)
& Ontology Translator (`dsfo:OntologyTranslatorRole`) Bridge.
Implements Standard 10 & Inv-Onto-Bind-01 (pluggable, removable ontological role resolution).
"""

import logging
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Union

from .provider_status import provider_list
from .substrate_registry import SubstrateProvider, SubstrateRegistry, SubstrateRole, default_registry
from ..substrates.build import locate_binary
from ..substrates.errors import SubstrateUnavailable
from ..substrates.translator import ChildTranslator
from ..substrates.verifier import NativeVerifier

log = logging.getLogger(__name__)


def _verifier_provider(registry: Optional[SubstrateRegistry] = None) -> Optional[SubstrateProvider]:
    return (registry or default_registry()).resolve_primary(SubstrateRole.FORMAL_LOGIC_VERIFIER)


def _translator_provider(registry: Optional[SubstrateRegistry] = None) -> Optional[SubstrateProvider]:
    return (registry or default_registry()).resolve_primary(SubstrateRole.ONTOLOGY_TRANSLATOR)


class BilLogicBridge:
    """Ontological bridge binding to `dsfo:FormalLogicVerifierRole` and `dsfo:OntologyTranslatorRole`."""

    @classmethod
    def get_bil_binary(cls, registry: Optional[SubstrateRegistry] = None) -> Optional[Path]:
        """Locates an already built, trusted binary for the active verifier. Never builds (`darkos substrate build verifier`)."""
        return locate_binary(_verifier_provider(registry))

    @classmethod
    def check_invariants(cls, spec_or_path: Union[str, Path], max_bound: int = 16, registry: Optional[SubstrateRegistry] = None) -> Dict[str, Any]:
        """Verifies a specification via `dsfo:FormalLogicVerifierRole` and structural bound rules."""
        provider = _verifier_provider(registry)
        if provider and provider.adapter is not None:
            res = dict(provider.adapter(spec_or_path, max_bound=max_bound))
            res.setdefault("mode", "live")
            return res

        source_path: Optional[Path] = None
        if isinstance(spec_or_path, Path) or (
            isinstance(spec_or_path, str) and "\n" not in spec_or_path and Path(spec_or_path).is_file()
        ):
            p = Path(spec_or_path).resolve()
            if not p.is_file():
                return {"valid": False, "errors": [f"Specification file not found: {p}"], "max_bound": max_bound, "mode": "stub"}
            source_path, text = p, p.read_text(encoding="utf-8")
        else:
            text = str(spec_or_path)

        errors: List[str] = []
        if not text.strip():
            errors.append("Empty BIL specification")

        depth = 0
        for ch in text:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth < 0:
                    errors.append("Unbalanced closing parenthesis in BIL formula")
                    break
        if depth > 0:
            errors.append("Unclosed parenthesis in BIL formula")
        if max_bound <= 0 or max_bound > 65536:
            errors.append(f"Invalid domain bound {max_bound}: must be in [1, 65536]")

        normalized = " ".join(text.lower().split())
        if "false" in normalized and ("invariant false" in normalized or "(assert false)" in normalized):
            errors.append("Unsatisfiable invariant clause detected: explicit false assertion")

        invariants_found = len(
            re.findall(r"\b(invariant|forall|exists|assert|implies|requires|ensures|spec|concept)\b", text, flags=re.IGNORECASE)
        )

        bil_bin = cls.get_bil_binary(registry=registry)
        native_output: Optional[str] = None
        is_native_program = bool(
            source_path and source_path.suffix == ".bil" and re.search(r"\b(concept|type|fn|spec|module|let)\b", text)
        )
        if bil_bin and not errors and is_native_program and source_path:
            try:
                rc, native_output = NativeVerifier(bil_bin).check(source_path)
                if rc != 0:
                    errors.append(f"bil check failed: {native_output}")
            except SubstrateUnavailable as exc:
                log.warning("bil native check unavailable: %s", exc)
                errors.append(f"bil execution error: {exc}")

        result: Dict[str, Any] = {
            "valid": len(errors) == 0,
            "role_iri": SubstrateRole.FORMAL_LOGIC_VERIFIER,
            "provider_id": provider.provider_id if provider and provider.is_available else "structural-fallback",
            "invariants_count": invariants_found,
            "max_bound": max_bound,
            "source": str(source_path) if source_path else "<inline>",
            "engine": "bil-native" if bil_bin else "bil-structural-verifier",
            "mode": "live" if native_output is not None else "stub",
            "errors": errors,
        }
        if native_output is not None:
            result["native_output"] = native_output
        return result

    @classmethod
    def _invoke_native_translator(cls, clif_text: str, registry: Optional[SubstrateRegistry] = None) -> Optional[str]:
        """Invokes the active `dsfo:OntologyTranslatorRole` provider without writing .pyc files."""
        provider = _translator_provider(registry)
        if not provider:
            return None
        if provider.adapter is not None:
            return str(provider.adapter(clif_text))
        if not provider.python_src_dir or not provider.python_src_dir.is_dir():
            return None
        try:
            return ChildTranslator(provider.python_src_dir).translate(clif_text)
        except SubstrateUnavailable as exc:
            log.warning("clif2ontologic unavailable, using structural translation: %s", exc)
            return None

    @classmethod
    def translate_clif_to_ontologic(
        cls,
        clif_text_or_path: Union[str, Path],
        output_path: Optional[Union[str, Path]] = None,
        registry: Optional[SubstrateRegistry] = None,
    ) -> Dict[str, Any]:
        """Translates Common Logic (.clif) into OntoLogic (.logic) via `dsfo:OntologyTranslatorRole`."""
        provider = _translator_provider(registry)
        if isinstance(clif_text_or_path, Path) or (
            isinstance(clif_text_or_path, str) and "\n" not in clif_text_or_path and Path(clif_text_or_path).is_file()
        ):
            p = Path(clif_text_or_path).resolve()
            if not p.is_file():
                return {"success": False, "error": f"CLIF file not found: {p}", "logic_output": "", "mode": "stub"}
            clif_text = p.read_text(encoding="utf-8")
        else:
            clif_text = str(clif_text_or_path)

        if not clif_text.strip():
            return {"success": False, "error": "Empty CLIF input", "logic_output": "", "mode": "stub"}

        title_match = re.search(r"\(\s*cl-text\s+([^\s\)]+)", clif_text)
        module_name = title_match.group(1) if title_match else "ClifTranslatedDomain"
        forall_matches = re.findall(r"\(\s*forall\s*\(([^\)]+)\)\s*(\([^\)]+(?:\([^\)]*\)[^\)]*)*\))\s*\)", clif_text)
        comments = re.findall(r"\(\s*cl-comment\s+'([^']+)'\s*\)", clif_text)

        native_logic = cls._invoke_native_translator(clif_text, registry)
        lines = ["// Auto-generated by DarkOS OntologyTranslatorRole Bridge", f"// Module: {module_name}"]
        lines.extend(f"// Comment: {c}" for c in comments)
        lines.extend(["", f"Ontology {module_name} {{"])
        for idx, (vars_str, body_str) in enumerate(forall_matches, start=1):
            lines.append(f"  Axiom clif_axiom_{idx}: forall ({' '.join(vars_str.split())}) -> {' '.join(body_str.split())};")
        if not forall_matches:
            lines.append(f"  Axiom clif_axiom_1: {' '.join(clif_text.split())};")
        lines.append("}")
        if native_logic:
            lines.extend(["", "// --- Native Provider S-Expression Lowering ---", native_logic.strip()])
        logic_out = "\n".join(lines) + "\n"

        if output_path:
            out_p = Path(output_path).resolve()
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(logic_out, encoding="utf-8")

        return {
            "success": True,
            "role_iri": SubstrateRole.ONTOLOGY_TRANSLATOR,
            "provider_id": provider.provider_id if provider and provider.is_available else "structural-fallback",
            "module_name": module_name,
            "axioms_translated": max(len(forall_matches), 1),
            "engine": "clif2ontologic-native" if native_logic else "clif2ontologic-structural",
            "mode": "live" if native_logic else "stub",
            "logic_output": logic_out,
            "output_path": str(Path(output_path).resolve()) if output_path else None,
        }

    @classmethod
    def get_status(cls, registry: Optional[SubstrateRegistry] = None) -> Dict[str, Any]:
        """Returns status of `dsfo:FormalLogicVerifierRole` and `dsfo:OntologyTranslatorRole` providers."""
        verifier, translator = _verifier_provider(registry), _translator_provider(registry)
        bil_bin = cls.get_bil_binary(registry=registry)
        verifier_live = bool(verifier and (verifier.adapter is not None or bil_bin is not None))
        translator_live = bool(
            translator and (translator.adapter is not None or (translator.python_src_dir and translator.python_src_dir.is_dir()))
        )
        return {
            "verifier_role_iri": SubstrateRole.FORMAL_LOGIC_VERIFIER,
            "translator_role_iri": SubstrateRole.ONTOLOGY_TRANSLATOR,
            "mode": "live" if (verifier_live or translator_live) else "stub",
            "active_verifier": verifier.provider_id if verifier and verifier.is_available else None,
            "active_translator": translator.provider_id if translator and translator.is_available else None,
            "providers": provider_list([(SubstrateRole.FORMAL_LOGIC_VERIFIER, verifier), (SubstrateRole.ONTOLOGY_TRANSLATOR, translator)]),
            # Deprecated legacy keys (use `providers`); removal planned in release N+1.
            "bil_checkout_present": bool(verifier and verifier.is_available),
            "bil_path": str(verifier.root_path) if verifier else "",
            "bil_binary": str(bil_bin) if bil_bin else None,
            "clif2ontologic_present": bool(translator and translator.is_available),
            "clif2ontologic_path": str(translator.root_path) if translator else "",
        }
