"""
Unit and Integration Tests for AST-to-RDF Semantic Lifting and Multi-Schema Alignment.
Verifies Inv-Lifting-01 (file size cap), Inv-Lifting-02 (JSON schema validation), and SPARQL queryability.
"""

import json
from pathlib import Path
import pytest
from darkos.ontology.ontology_alignment import AlignmentError, SchemaAligner
from darkos.ontology.ontology_graph import DSFO, RDF, TypedRDFGraph
from darkos.ontology.ontology_lifting import ASTSemanticLifter, LiftingError
from darkos.ontology.ontology_sparql import SPARQLEngine


def test_ast_lifting_classes_and_functions():
    """Verify lossless extraction of classes, functions, and docstrings from Python AST."""
    code = '''
"""Sample module docstring."""
import os
from pathlib import Path

class WorkerNode:
    """Represents a swarm worker node."""
    def __init__(self, node_id: str):
        self.node_id = node_id

    def execute_task(self, task_name: str) -> bool:
        """Executes a named wave task."""
        return True
'''
    g = TypedRDFGraph()
    ASTSemanticLifter.lift_code(code, filename="worker.py", graph=g)

    # SPARQL: Query extracted classes
    q_cls = "SELECT ?c ?name WHERE { ?c a dsfo:ClassDefinition . ?c dsfo:name ?name . }"
    res_cls = SPARQLEngine.execute_query(g, q_cls)
    assert len(res_cls) == 1
    assert str(res_cls[0]["name"].value) == "WorkerNode"

    # SPARQL: Query extracted functions
    q_fn = "SELECT ?f ?name WHERE { ?f a dsfo:FunctionDefinition . ?f dsfo:name ?name . }"
    res_fn = SPARQLEngine.execute_query(g, q_fn)
    fn_names = {str(r["name"].value) for r in res_fn}
    assert "__init__" in fn_names
    assert "execute_task" in fn_names


def test_ast_lifting_file_and_cap(tmp_path: Path):
    """Verify lifting from file and enforcement of Inv-Lifting-01 file size cap."""
    f = tmp_path / "test_script.py"
    f.write_text("def hello(): return 42\n", encoding="utf-8")

    g = TypedRDFGraph()
    ASTSemanticLifter.lift_file(f, graph=g)
    assert len(g) > 0

    # Test file size cap
    orig_cap = ASTSemanticLifter.MAX_FILE_SIZE_BYTES
    try:
        ASTSemanticLifter.MAX_FILE_SIZE_BYTES = 10
        with pytest.raises(LiftingError, match="exceeds 10 bytes"):
            ASTSemanticLifter.lift_file(f)
    finally:
        ASTSemanticLifter.MAX_FILE_SIZE_BYTES = orig_cap


def test_sarif_vulnerability_alignment():
    """Verify SARIF static analysis reports are translated into dsfo:SecurityVulnerability."""
    sarif = {
        "runs": [{
            "tool": {"driver": {"name": "SecurityScanner"}},
            "results": [{
                "ruleId": "SEC-001",
                "level": "error",
                "message": {"text": "SQL injection detected in handler"},
                "locations": [{
                    "physicalLocation": {
                        "artifactLocation": {"uri": "src/api/handler.py"},
                        "region": {"startLine": 88}
                    }
                }]
            }]
        }]
    }
    g = TypedRDFGraph()
    SchemaAligner.align_sarif(sarif, graph=g)

    q = """
    SELECT ?v ?rule ?sev ?line WHERE {
        ?v a dsfo:SecurityVulnerability .
        ?v dsfo:ruleId ?rule .
        ?v dsfo:severityLevel ?sev .
        ?v dsfo:startLine ?line .
    }
    """
    res = SPARQLEngine.execute_query(g, q)
    assert len(res) == 1
    assert str(res[0]["rule"].value) == "SEC-001"
    assert str(res[0]["sev"].value) == "error"
    assert str(res[0]["line"].value) == "88"


def test_sbom_spdx_and_cyclonedx_alignment():
    """Verify SPDX and CycloneDX SBOM manifests translate to dsfo:PackageDependency."""
    spdx = {
        "packages": [
            {"name": "fastapi", "versionInfo": "0.110.0", "licenseConcluded": "MIT"},
            {"name": "pydantic", "versionInfo": "2.6.0", "licenseDeclared": "MIT"},
        ]
    }
    g_spdx = TypedRDFGraph()
    SchemaAligner.align_sbom(spdx, graph=g_spdx)

    q = "SELECT ?p ?name WHERE { ?p a dsfo:PackageDependency . ?p dsfo:packageName ?name . }"
    res_spdx = SPARQLEngine.execute_query(g_spdx, q)
    names = {str(r["name"].value) for r in res_spdx}
    assert "fastapi" in names
    assert "pydantic" in names

    cyclonedx = {
        "components": [
            {"name": "uvicorn", "version": "0.28.0", "purl": "pkg:pypi/uvicorn@0.28.0"}
        ]
    }
    g_cdx = TypedRDFGraph()
    SchemaAligner.align_sbom(cyclonedx, graph=g_cdx)
    res_cdx = SPARQLEngine.execute_query(g_cdx, q)
    assert len(res_cdx) == 1
    assert str(res_cdx[0]["name"].value) == "uvicorn"

    with pytest.raises(AlignmentError):
        SchemaAligner.align_sbom({"invalid": "data"})


def test_complexity_budget_phase_54_5():
    """Verify Standard 31 complexity budget (<= 250 LOC) for all Phase 54.5 files."""
    files = [
        "src/darkos/control/ontology_lifting.py",
        "src/darkos/control/ontology_alignment.py",
        "src/darkos/commands/ontology_lifting_cmd.py",
        "src/darkos/commands/ontology.py",
        "test/test_ontology_lifting.py",
    ]
    for rel_path in files:
        f = Path(rel_path)
        assert f.is_file(), f"Missing file: {rel_path}"
        loc = len(f.read_text(encoding="utf-8").splitlines())
        assert loc <= 250, f"{rel_path} exceeds 250 LOC budget: {loc}"
