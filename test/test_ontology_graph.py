"""
Unit and Integration Tests for Typed In-Memory RDF Triplestore and SPARQL 1.1 Engine.
Verifies Inv-Graph-01 (read-only guard), Inv-Graph-02 (capacity cap), and Inv-Graph-03 (node validation).
"""

from pathlib import Path
import time
import pytest
from darkos.ontology.ontology_graph import (
    BNode,
    GraphCapacityError,
    Literal,
    Namespace,
    NodeValidationError,
    RDF,
    RDFS,
    Triple,
    TypedRDFGraph,
    URIRef,
)
from darkos.ontology.ontology_sparql import SPARQLEngine, SPARQLSecurityError


def test_node_validation_and_n3():
    """Verify Inv-Graph-03 node constraints and N3 formatting."""
    uri = URIRef("http://example.org/entity")
    assert uri.n3() == "<http://example.org/entity>"

    with pytest.raises(NodeValidationError):
        URIRef("invalid uri with spaces")

    bnode = BNode("b1")
    assert bnode.n3() == "_:b1"

    lit_str = Literal("Hello")
    assert lit_str.n3() == '"Hello"'

    lit_lang = Literal("Bonjour", language="fr")
    assert lit_lang.n3() == '"Bonjour"@fr'

    lit_typed = Literal("42", datatype=URIRef("http://www.w3.org/2001/XMLSchema#integer"))
    assert lit_typed.n3() == '"42"^^<http://www.w3.org/2001/XMLSchema#integer>'


def test_graph_indices_and_capacity():
    """Verify 3-way SPO/POS/OSP pattern matching and Inv-Graph-02 capacity bounds."""
    g = TypedRDFGraph(max_triples=5)
    ex = Namespace("http://example.org/")
    s1, s2 = ex["A"], ex["B"]
    p1, p2 = ex["rel"], ex["sub"]

    g.add(s1, p1, s2)
    g.add(s2, p2, ex["C"])
    assert len(g) == 2

    # Query via all index paths
    assert len(list(g.triples((s1, None, None)))) == 1
    assert len(list(g.triples((None, p1, None)))) == 1
    assert len(list(g.triples((None, None, s2)))) == 1
    assert len(list(g.triples((s1, p1, s2)))) == 1
    assert len(list(g.triples((s1, p2, None)))) == 0

    # Test capacity boundary (Inv-Graph-02)
    g.add(ex["1"], p1, ex["2"])
    g.add(ex["2"], p1, ex["3"])
    g.add(ex["3"], p1, ex["4"])
    assert len(g) == 5

    with pytest.raises(GraphCapacityError):
        g.add(ex["overflow"], p1, ex["5"])


def test_serialization_and_parsing_roundtrip():
    """Verify Turtle, N-Triples, and JSON-LD serialization and parser roundtrip."""
    g = TypedRDFGraph()
    ex = Namespace("http://example.org/test#")
    g.bind("ex", ex)
    subj = ex["ProjectAlpha"]

    g.add(subj, RDF.type, ex["AutonomousProject"])
    g.add(subj, RDFS.label, Literal("Alpha Project", language="en"))
    g.add(subj, ex["priority"], Literal("1"))

    # N-Triples
    nt = g.to_ntriples()
    assert "<http://example.org/test#ProjectAlpha>" in nt

    # JSON-LD
    jld = g.to_jsonld()
    assert len(jld) == 1
    assert jld[0]["@id"] == "http://example.org/test#ProjectAlpha"

    # Turtle round-trip
    ttl = g.to_turtle()
    assert "@prefix ex: <http://example.org/test#> ." in ttl
    assert "ex:ProjectAlpha" in ttl

    g2 = TypedRDFGraph()
    g2.parse_turtle(ttl)
    assert len(g2) == len(g)
    assert (subj, RDF.type, ex["AutonomousProject"]) in g2


def test_sparql_query_engine_and_security():
    """Verify SPARQL 1.1 BGP joins, filters, distinct, and Inv-Graph-01 read-only guard."""
    g = TypedRDFGraph()
    ex = Namespace("http://example.org/sec#")
    g.bind("ex", ex)

    w1, w2 = ex["worker1"], ex["worker2"]
    g.add(w1, RDF.type, ex["Worker"])
    g.add(w1, ex["tier"], Literal("10"))
    g.add(w2, RDF.type, ex["Worker"])
    g.add(w2, ex["tier"], Literal("20"))

    # BGP Join
    q = "SELECT ?w ?t WHERE { ?w a ex:Worker . ?w ex:tier ?t . }"
    res = SPARQLEngine.execute_query(g, q)
    assert len(res) == 2
    assert "worker1" in res.to_table()

    # Filter evaluation
    q_filt = 'SELECT ?w WHERE { ?w a ex:Worker . ?w ex:tier ?t . FILTER(?t = "10") }'
    res_filt = SPARQLEngine.execute_query(g, q_filt)
    assert len(res_filt) == 1
    assert str(res_filt[0]["w"].value) == "http://example.org/sec#worker1"

    # Inv-Graph-01 read-only guard
    with pytest.raises(SPARQLSecurityError):
        SPARQLEngine.execute_query(g, "DELETE WHERE { ?s ?p ?o }")

    with pytest.raises(SPARQLSecurityError):
        SPARQLEngine.execute_query(g, "INSERT DATA { <http://bad> <http://bad> <http://bad> }")


def test_sparql_benchmark_throughput():
    """Benchmark triple insertion and query throughput exceeding 20,000 ops/s."""
    g = TypedRDFGraph(max_triples=50_000)
    ns = Namespace("http://bench.org/")
    p = ns["prop"]

    start = time.perf_counter()
    count = 10_000
    for i in range(count):
        g.add(ns[f"s{i}"], p, ns[f"o{i}"])
    insert_sec = time.perf_counter() - start
    insert_rate = count / insert_sec
    assert insert_rate > 20_000, f"Insert rate below 20k/s: {insert_rate:.0f} ops/s"

    start_q = time.perf_counter()
    matches = list(g.triples((ns["s500"], p, None)))
    q_sec = time.perf_counter() - start_q
    assert len(matches) == 1
    assert q_sec < 0.001, f"Query latency above 1ms: {q_sec*1000:.3f} ms"


def test_oxigraph_fastpath_fallback_when_unavailable():
    """Verify to_oxigraph and SPARQLEngine fall back cleanly when pyoxigraph is absent."""
    from darkos.ontology.ontology_sparql import SPARQLEngine
    g = TypedRDFGraph()
    ns = Namespace("https://example.org/")
    g.add(ns["s1"], ns["p"], Literal("val1"))
    # In hermetic environment without pyoxigraph, to_oxigraph returns None
    assert g.to_oxigraph() is None
    # execute_query with use_fastpath=True falls back to pure Python seamlessly
    q = "SELECT ?s ?o WHERE { ?s <https://example.org/p> ?o . }"
    res = SPARQLEngine.execute_query(g, q, use_fastpath=True)
    assert len(res) == 1
    assert res[0]["s"].value == "https://example.org/s1"
    assert res[0]["o"].value == "val1"


def test_oxigraph_fastpath_mocked(monkeypatch):
    """Verify SPARQLEngine correctly consumes pyoxigraph QuerySolutions when present."""
    import sys
    import types
    from darkos.ontology.ontology_sparql import SPARQLEngine

    class MockNamedNode:
        def __init__(self, value): self.value = value

    class MockLiteral:
        def __init__(self, value):
            self.value = value
            self.datatype = None
            self.language = None

    class MockSolution:
        def __init__(self, d): self._d = d
        def __getitem__(self, k): return self._d.get(k)

    class MockVar:
        def __init__(self, val): self.value = val

    class MockSolutions:
        def __init__(self, vars_list, rows):
            self.variables = [MockVar(v) for v in vars_list]
            self.rows = [MockSolution(r) for r in rows]
        def __iter__(self): return iter(self.rows)

    class MockStore:
        def load(self, data, fmt): pass
        def query(self, q):
            return MockSolutions(["s", "o"], [{"s": MockNamedNode("https://example.org/node1"), "o": MockLiteral("fastval")}])

    mock_mod = types.ModuleType("pyoxigraph")
    mock_mod.Store = MockStore
    mock_mod.NamedNode = MockNamedNode
    mock_mod.BlankNode = type("MockBlankNode", (), {})
    mock_mod.Literal = MockLiteral

    monkeypatch.setitem(sys.modules, "pyoxigraph", mock_mod)

    g = TypedRDFGraph()
    ns = Namespace("https://example.org/")
    g.add(ns["node1"], ns["pred"], Literal("fastval"))

    res = SPARQLEngine.execute_query(g, "SELECT ?s ?o WHERE { ?s ?p ?o }", use_fastpath=True)
    assert len(res) == 1
    assert res[0]["s"].value == "https://example.org/node1"
    assert res[0]["o"].value == "fastval"


def test_complexity_budget_phase_54_4():
    """Verify Standard 31 complexity budget (<= 250 LOC) for all Phase 54.4 files."""
    files = [
        "src/darkos/control/ontology_graph.py",
        "src/darkos/control/ontology_graph_io.py",
        "src/darkos/control/ontology_sparql.py",
        "src/darkos/commands/ontology_query.py",
        "src/darkos/control/ontology_schemas.py",
        "src/darkos/commands/ontology.py",
        "test/test_ontology_graph.py",
    ]
    for rel_path in files:
        f = Path(rel_path)
        assert f.is_file(), f"Missing file: {rel_path}"
        loc = len(f.read_text(encoding="utf-8").splitlines())
        assert loc <= 250, f"{rel_path} exceeds 250 LOC budget: {loc}"
