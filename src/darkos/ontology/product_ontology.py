"""
DarkOS Control Layer: Product-Specific Domain Ontology Authoring & Post-Build Hook.
Translates product INTENT.md, PROJECT.md, pyproject.toml, and Python AST into
BFO 2020, CCO, and DSF-O anchored domain ontologies (.ttl + .logic).
"""

import ast
from dataclasses import dataclass, field
from pathlib import Path
import re
import tomllib
from typing import Any, Dict, List, Optional, Tuple, Union

from .ontology import OntologySpider
from .ontology_graph import BFO, CCO, DSF, DSFO, OWL, RDF, RDFS, TypedRDFGraph
from .ontology_lifting import ASTSemanticLifter, LiftingError
from .ontology_reasoner import OntologyReasoner


@dataclass
class _ExtractedProductModel:
    """Intermediate representation of product identity, classes, and relations."""
    product_name: str
    slug: str
    description: str = ""
    version: str = "0.1.0"
    classes: List[Tuple[str, str, str]] = field(default_factory=list)  # (name, parent_curie, label)
    relations: List[Tuple[str, str, str, str]] = field(default_factory=list)  # (name, domain, range, label)


def _sanitize_identifier(raw: str) -> str:
    """Converts an arbitrary string into a valid PascalCase/alnum Turtle/OntoLogic local name."""
    cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", raw.strip()).strip("_")
    if not cleaned:
        return "Entity"
    if cleaned[0].isdigit():
        cleaned = f"N_{cleaned}"
    return cleaned


def _extract_markdown_heading_and_summary(md_path: Path) -> Tuple[str, str]:
    """Extracts first H1/H2 heading and first non-empty paragraph line from a markdown file."""
    if not md_path.is_file():
        return "", ""
    try:
        text = md_path.read_text(encoding="utf-8")
    except OSError:
        return "", ""

    heading = ""
    summary = ""
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("#") and not heading:
            heading = stripped.lstrip("#").strip()
            continue
        if not stripped.startswith("#") and not stripped.startswith("<!--") and not summary:
            summary = stripped[:240]
            break
    return heading, summary


def _extract_pyproject_metadata(repo_path: Path) -> Tuple[str, str, str]:
    """Extracts (name, description, version) from pyproject.toml if present."""
    pp = repo_path / "pyproject.toml"
    if not pp.is_file():
        return "", "", ""
    try:
        data = tomllib.loads(pp.read_text(encoding="utf-8"))
        proj = data.get("project", {})
        return (
            str(proj.get("name", "") or ""),
            str(proj.get("description", "") or ""),
            str(proj.get("version", "") or ""),
        )
    except Exception:
        return "", "", ""


def _extract_ast_entities(
    repo_path: Path,
    max_depth: int = 3,
    max_classes: int = 24,
    max_functions: int = 16,
) -> Tuple[List[Tuple[str, str, str]], List[Tuple[str, str, str, str]]]:
    """Walks Python files to extract domain classes and action relations."""
    target = repo_path / "src" if (repo_path / "src").is_dir() else repo_path
    classes: List[Tuple[str, str, str]] = []
    relations: List[Tuple[str, str, str, str]] = []
    seen_classes = set()
    seen_rels = set()

    if not target.is_dir():
        return classes, relations

    for py_file in sorted(target.rglob("*.py")):
        rel = py_file.relative_to(target)
        if len(rel.parts) > max_depth or any(p.startswith((".", "__pycache__", "venv")) for p in rel.parts):
            continue
        try:
            source = py_file.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=str(py_file))
        except (OSError, SyntaxError):
            continue

        for node in tree.body:
            if isinstance(node, ast.ClassDef) and len(classes) < max_classes:
                cname = _sanitize_identifier(node.name)
                if cname in seen_classes or cname.startswith("_"):
                    continue
                seen_classes.add(cname)
                # Anchor under CCO/DSF-O based on common naming patterns
                lname = cname.lower()
                if any(k in lname for k in ("agent", "worker", "coordinator", "swarm")):
                    parent = "cco:AutonomousSoftwareAgent"
                elif any(k in lname for k in ("command", "handler", "action", "runner", "hook")):
                    parent = "cco:Act"
                elif any(k in lname for k in ("error", "exception")):
                    parent = "bfo:Quality"
                else:
                    parent = "cco:SoftwareArtifact"
                classes.append((cname, parent, f"Domain class {node.name}"))

            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and len(relations) < max_functions:
                fname = _sanitize_identifier(node.name)
                if fname in seen_rels or fname.startswith("_"):
                    continue
                seen_rels.add(fname)
                relations.append((f"executes_{fname}", "prod:ProductSystem", "cco:Act", f"Executes {node.name}"))

    return classes, relations


def _build_product_model(repo_path: Path) -> _ExtractedProductModel:
    """Synthesizes product identity, domain classes, and relations from repo artifacts."""
    pp_name, pp_desc, pp_ver = _extract_pyproject_metadata(repo_path)
    intent_title, intent_sum = _extract_markdown_heading_and_summary(repo_path / "planning" / "INTENT.md")
    proj_title, proj_sum = _extract_markdown_heading_and_summary(repo_path / "planning" / "PROJECT.md")

    product_name = pp_name or proj_title or intent_title or repo_path.name
    slug = _sanitize_identifier(product_name).lower()
    description = pp_desc or intent_sum or proj_sum or f"Domain ontology for {product_name}"
    version = pp_ver or "0.1.0"

    ast_classes, ast_relations = _extract_ast_entities(repo_path)

    # Core BFO 2020 / CCO / DSF-O anchored product classes
    base_classes: List[Tuple[str, str, str]] = [
        ("ProductSystem", "dsf:DarkSoftwareFactory", f"{product_name} System"),
        ("ProductComponent", "cco:Artifact", f"{product_name} Component"),
        ("ProductProcess", "bfo:Process", f"{product_name} Process"),
        ("ProductSpecification", "cco:DirectiveICE", f"{product_name} Specification"),
    ]
    existing_names = {c[0] for c in base_classes}
    for cls_tuple in ast_classes:
        if cls_tuple[0] not in existing_names:
            base_classes.append(cls_tuple)
            existing_names.add(cls_tuple[0])

    base_relations: List[Tuple[str, str, str, str]] = [
        ("hasComponent", "prod:ProductSystem", "prod:ProductComponent", "has component"),
        ("realizesSpecification", "prod:ProductProcess", "prod:ProductSpecification", "realizes specification"),
        ("governedBy", "prod:ProductSystem", "dsf:OperationalStandard", "governed by standard"),
    ]
    existing_rels = {r[0] for r in base_relations}
    for rel_tuple in ast_relations:
        if rel_tuple[0] not in existing_rels:
            base_relations.append(rel_tuple)
            existing_rels.add(rel_tuple[0])

    return _ExtractedProductModel(
        product_name=product_name,
        slug=slug,
        description=description,
        version=version,
        classes=base_classes,
        relations=base_relations,
    )


def _render_product_ttl(model: _ExtractedProductModel) -> str:
    """Renders BFO 2020 / CCO / DSF-O anchored Turtle (.ttl) compatible with OntologyReasoner."""
    prod_ns = f"http://bsommers.github.io/{model.slug}/product#"
    esc_desc = model.description.replace('"', '\\"')
    lines = [
        f"@prefix rdf: <{RDF.base_uri}> .",
        f"@prefix rdfs: <{RDFS.base_uri}> .",
        f"@prefix owl: <{OWL.base_uri}> .",
        f"@prefix bfo: <{BFO.base_uri}> .",
        f"@prefix cco: <{CCO.base_uri}> .",
        f"@prefix dsf: <{DSF.base_uri}> .",
        f"@prefix dsfo: <{DSFO.base_uri}> .",
        f"@prefix prod: <{prod_ns}> .",
        "",
        f"<{prod_ns}> a owl:Ontology ;",
        f'    rdfs:label "{model.product_name} Product Domain Ontology" ;',
        f'    rdfs:comment "{esc_desc}" ;',
        f'    owl:versionInfo "{model.version}" ;',
        f'    owl:imports <https://darkos.org/ontology/dsfo> .',
        "",
        "# Upper / Mid-Level Anchors",
        'dsf:DarkSoftwareFactory a owl:Class ; rdfs:subClassOf cco:EngineeredSystem ; rdfs:label "Dark Software Factory" .',
        'cco:SoftwareArtifact a owl:Class ; rdfs:subClassOf bfo:GenericallyDependentContinuant ; rdfs:label "Software Artifact" .',
        'cco:AutonomousSoftwareAgent a owl:Class ; rdfs:subClassOf cco:Agent ; rdfs:label "Autonomous Software Agent" .',
        'cco:EngineeredSystem a owl:Class ; rdfs:subClassOf bfo:MaterialEntity ; rdfs:label "Engineered System" .',
        'cco:Artifact a owl:Class ; rdfs:subClassOf bfo:MaterialEntity ; rdfs:label "Artifact" .',
        'cco:Agent a owl:Class ; rdfs:subClassOf bfo:MaterialEntity ; rdfs:label "Agent" .',
        'cco:Act a owl:Class ; rdfs:subClassOf bfo:Process ; rdfs:label "Act" .',
        'cco:DirectiveICE a owl:Class ; rdfs:subClassOf bfo:InformationContentEntity ; rdfs:label "Directive ICE" .',
        "",
        "# Product Domain Classes",
    ]
    for cname, parent, label in model.classes:
        esc_label = label.replace('"', '\\"')
        lines.append(
            f"prod:{cname} a owl:Class ;\n"
            f"    rdfs:subClassOf {parent} ;\n"
            f'    rdfs:label "{esc_label}" .'
        )

    lines.append("")
    lines.append("# Product Domain Object Properties")
    for rname, dom, rng, label in model.relations:
        esc_label = label.replace('"', '\\"')
        lines.append(
            f"prod:{rname} a owl:ObjectProperty ;\n"
            f"    rdfs:domain {dom} ;\n"
            f"    rdfs:range {rng} ;\n"
            f'    rdfs:label "{esc_label}" .'
        )

    return "\n".join(lines) + "\n"


def _render_product_logic(model: _ExtractedProductModel) -> str:
    """Renders OntoLogic DSL (.logic) specification for the product domain."""
    prod_ns = f"http://bsommers.github.io/{model.slug}/product#"
    lines = [
        ";; ============================================================================",
        f";; TIER 4: Product Domain Ontology for {model.product_name}",
        ";; Anchored in BFO 2020, CCO, and DSF-O",
        ";; ============================================================================",
        "",
        '(import "factory_domain.logic")',
        "",
        f'(namespace prod "{prod_ns}")',
        "",
        ";; Product Domain Concepts",
    ]
    for cname, parent, _label in model.classes:
        lines.append(f"(def-concept prod:{cname} {parent})")

    lines.append("")
    lines.append(";; Product Domain Relations")
    for rname, dom, rng, _label in model.relations:
        lines.append(f"(def-relation prod:{rname} {dom} {rng})")

    return "\n".join(lines) + "\n"


def run_post_build_ontology_hook(
    repo_path: Union[Path, str],
    dry_run: bool = False,
    lint: bool = True,
) -> Dict[str, Any]:
    """
    Runs post-build ontology synchronization for a repository:
    1. OntologySpider.spider_repository
    2. ASTSemanticLifter.lift_directory (on src/ if present, else repo_path, max_depth=3)
    3. Optional OntoLogic lint & OntologyReasoner consistency check
    """
    root = Path(repo_path).resolve()
    errors: List[str] = []
    files_written: List[str] = []
    triples_count = 0
    lint_ok = True

    if not root.is_dir():
        return {
            "mode": "dry_run" if dry_run else "applied",
            "repo": str(root),
            "files_written": [],
            "triples_count": 0,
            "lint_ok": False,
            "errors": [f"Repository path not found: {root}"],
        }

    # 1. Spider repository
    try:
        spider_res = OntologySpider.spider_repository(root, dry_run=dry_run)
        files_written.extend(spider_res.get("files_written", []))
    except Exception as exc:
        errors.append(f"OntologySpider failed: {exc}")

    # 2. Lift Python AST
    lift_target = root / "src" if (root / "src").is_dir() else root
    graph = TypedRDFGraph()
    try:
        ASTSemanticLifter.lift_directory(lift_target, graph=graph, repo_name=root.name, max_depth=3)
        triples_count = len(graph)
    except LiftingError as exc:
        errors.append(f"ASTSemanticLifter failed: {exc}")
    except Exception as exc:
        errors.append(f"ASTSemanticLifter unexpected error: {exc}")

    # 3. Optional lint & DL reasoner check
    if lint:
        reasoner = OntologyReasoner()
        ttl_file = root / "ontology" / "component_schema.ttl"
        if ttl_file.is_file():
            try:
                reasoner.parse_turtle(ttl_file.read_text(encoding="utf-8"))
                consistency = reasoner.check_consistency()
                if not consistency.is_consistent:
                    lint_ok = False
                    errors.extend(consistency.violations)
            except Exception as exc:
                lint_ok = False
                errors.append(f"OntologyReasoner check failed: {exc}")

        logic_file = root / "ontology" / "component.logic"
        if not dry_run and logic_file.is_file() and OntologySpider.get_ontologic_binary() is not None:
            lint_res = OntologySpider.lint_with_ontologic(logic_file)
            if not lint_res.get("success", False):
                lint_ok = False
                errors.append(f"OntoLogic lint failed: {lint_res.get('error') or 'unknown error'}")

    if errors:
        lint_ok = False

    return {
        "mode": "dry_run" if dry_run else "applied",
        "repo": str(root),
        "files_written": files_written,
        "triples_count": triples_count,
        "lint_ok": lint_ok,
        "errors": errors,
    }


def propose_product_ontology(
    repo_path: Union[Path, str],
    write: bool = True,
) -> Dict[str, Any]:
    """
    Extracts product identity, domain classes, and relations from planning/INTENT.md,
    planning/PROJECT.md, pyproject.toml, and Python AST, and emits BFO 2020/CCO/DSF-O
    anchored ontology/product_domain.ttl and ontology/product_domain.logic.
    """
    root = Path(repo_path).resolve()
    model = _build_product_model(root)
    ttl_content = _render_product_ttl(model)
    logic_content = _render_product_logic(model)

    onto_dir = root / "ontology"
    ttl_path = onto_dir / "product_domain.ttl"
    logic_path = onto_dir / "product_domain.logic"
    files_written: List[str] = []

    if write:
        onto_dir.mkdir(parents=True, exist_ok=True)
        ttl_path.write_text(ttl_content, encoding="utf-8")
        logic_path.write_text(logic_content, encoding="utf-8")
        files_written = [str(ttl_path), str(logic_path)]

    # Validate via in-process OntologyReasoner
    reasoner = OntologyReasoner()
    reasoner.parse_turtle(ttl_content)
    consistency = reasoner.check_consistency()

    # Validate via OntoLogic compiler if written and binary is available
    ontologic_lint: Optional[Dict[str, Any]] = None
    if write and OntologySpider.get_ontologic_binary() is not None:
        ontologic_lint = OntologySpider.lint_with_ontologic(logic_path)

    return {
        "product_name": model.product_name,
        "repo": str(root),
        "write": write,
        "files_written": files_written,
        "ttl_path": str(ttl_path),
        "logic_path": str(logic_path),
        "classes_count": len(model.classes),
        "relations_count": len(model.relations),
        "consistency": {
            "is_consistent": consistency.is_consistent,
            "total_classes": consistency.total_classes,
            "violations": consistency.violations,
        },
        "ontologic_lint": ontologic_lint,
    }


__all__ = [
    "run_post_build_ontology_hook",
    "propose_product_ontology",
]
