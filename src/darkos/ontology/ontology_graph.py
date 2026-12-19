"""
DarkOS Control Layer: Typed In-Memory RDF Triplestore.
Implements W3C RDF concepts, 3-way SPO/POS/OSP indexing, and capacity limits.
"""

from collections import defaultdict
from typing import Any, Dict, Iterator, NamedTuple, Optional, Set, Tuple, Union


class GraphError(Exception):
    """Base exception for ontology graph operations."""


class GraphCapacityError(GraphError):
    """Raised when graph exceeds capacity limit (Inv-Graph-02)."""


class NodeValidationError(GraphError):
    """Raised when node format or URI violates RDF specification (Inv-Graph-03)."""


class Node:
    """Base class for RDF nodes."""
    def __init__(self, value: Any) -> None:
        self.value = value

    def n3(self) -> str:
        return str(self.value)

    def __eq__(self, other: Any) -> bool:
        return isinstance(other, self.__class__) and self.value == other.value

    def __hash__(self) -> int:
        return hash((self.__class__.__name__, self.value))

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}({self.value!r})"

    def __str__(self) -> str:
        return str(self.value)


class URIRef(Node):
    """W3C RDF URI Reference."""
    def __init__(self, value: str) -> None:
        if not isinstance(value, str) or not value or " " in value or "\n" in value:
            raise NodeValidationError(f"Invalid URIRef: {value!r} (Inv-Graph-03)")
        super().__init__(value)

    def n3(self) -> str:
        return f"<{self.value}>"


class BNode(Node):
    """W3C RDF Blank Node."""
    def __init__(self, value: str) -> None:
        if not isinstance(value, str) or not value:
            raise NodeValidationError(f"Invalid BNode: {value!r} (Inv-Graph-03)")
        super().__init__(value)

    def n3(self) -> str:
        return f"_:{self.value}"


class Literal(Node):
    """W3C RDF Literal with datatype and language support."""
    def __init__(
        self,
        value: Any,
        datatype: Optional[URIRef] = None,
        language: Optional[str] = None,
    ) -> None:
        super().__init__(value)
        self.datatype = datatype
        self.language = language

    def n3(self) -> str:
        esc = str(self.value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
        if self.language:
            return f'"{esc}"@{self.language}'
        if self.datatype:
            return f'"{esc}"^^<{self.datatype.value}>'
        return f'"{esc}"'

    def __eq__(self, other: Any) -> bool:
        return (
            isinstance(other, Literal)
            and self.value == other.value
            and self.datatype == other.datatype
            and self.language == other.language
        )

    def __hash__(self) -> int:
        return hash((self.__class__.__name__, str(self.value), self.datatype, self.language))


class Namespace:
    """Convenience factory for URIRefs within an IRI namespace."""
    def __init__(self, base_uri: str) -> None:
        self.base_uri = base_uri

    def __getitem__(self, item: str) -> URIRef:
        return URIRef(f"{self.base_uri}{item}")

    def __getattr__(self, item: str) -> URIRef:
        return URIRef(f"{self.base_uri}{item}")

    def __call__(self, item: str) -> URIRef:
        return URIRef(f"{self.base_uri}{item}")


RDF = Namespace("http://www.w3.org/1999/02/22-rdf-syntax-ns#")
RDFS = Namespace("http://www.w3.org/2000/01/rdf-schema#")
OWL = Namespace("http://www.w3.org/2002/07/owl#")
XSD = Namespace("http://www.w3.org/2001/XMLSchema#")
BFO = Namespace("http://purl.obolibrary.org/obo/BFO_")
CCO = Namespace("http://www.ontologyrepository.com/CommonCoreOntologies/")
DSF = Namespace("http://bsommers.github.io/factory_instructions/domain#")
DSFO = Namespace("https://darkos.org/ontology/dsfo#")


class Triple(NamedTuple):
    """Typed RDF Triple (Subject, Predicate, Object)."""
    s: Node
    p: URIRef
    o: Node

    def n3(self) -> str:
        return f"{self.s.n3()} {self.p.n3()} {self.o.n3()} ."


class TypedRDFGraph:
    """In-memory RDF graph with 3-way SPO/POS/OSP indices and capacity limits."""

    def __init__(self, max_triples: int = 250_000) -> None:
        self.max_triples = max_triples
        self._triples: Set[Triple] = set()
        self._spo: Dict[Node, Dict[URIRef, Set[Node]]] = defaultdict(lambda: defaultdict(set))
        self._pos: Dict[URIRef, Dict[Node, Set[Node]]] = defaultdict(lambda: defaultdict(set))
        self._osp: Dict[Node, Dict[Node, Set[URIRef]]] = defaultdict(lambda: defaultdict(set))
        self._prefixes: Dict[str, str] = {
            "rdf": str(RDF.base_uri), "rdfs": str(RDFS.base_uri), "owl": str(OWL.base_uri),
            "xsd": str(XSD.base_uri), "bfo": str(BFO.base_uri), "cco": str(CCO.base_uri),
            "dsf": str(DSF.base_uri), "dsfo": str(DSFO.base_uri),
        }

    def bind(self, prefix: str, namespace: Union[str, Namespace]) -> None:
        self._prefixes[prefix] = namespace.base_uri if isinstance(namespace, Namespace) else str(namespace)

    @property
    def prefixes(self) -> Dict[str, str]:
        return dict(self._prefixes)

    def add(self, s_or_t: Union[Triple, Node], p: Optional[URIRef] = None, o: Optional[Node] = None) -> None:
        triple = s_or_t if isinstance(s_or_t, Triple) else Triple(s_or_t, p, o)  # type: ignore[arg-type]
        if triple in self._triples:
            return
        if len(self._triples) >= self.max_triples:
            raise GraphCapacityError(f"Graph capacity exceeded: {self.max_triples} triples (Inv-Graph-02)")

        self._triples.add(triple)
        self._spo[triple.s][triple.p].add(triple.o)
        self._pos[triple.p][triple.o].add(triple.s)
        self._osp[triple.o][triple.s].add(triple.p)

    def remove(self, s: Optional[Node] = None, p: Optional[URIRef] = None, o: Optional[Node] = None) -> int:
        to_remove = list(self.triples((s, p, o)))
        for t in to_remove:
            self._triples.discard(t)
            self._spo[t.s][t.p].discard(t.o)
            self._pos[t.p][t.o].discard(t.s)
            self._osp[t.o][t.s].discard(t.p)
        return len(to_remove)

    def triples(self, pattern: Tuple[Optional[Node], Optional[Node], Optional[Node]]) -> Iterator[Triple]:
        s, p, o = pattern
        p_uri = p if isinstance(p, URIRef) else None
        if s is not None and p_uri is not None and o is not None:
            t = Triple(s, p_uri, o)
            if t in self._triples:
                yield t
        elif s is not None and p_uri is not None:
            for obj in self._spo.get(s, {}).get(p_uri, set()):
                yield Triple(s, p_uri, obj)
        elif p_uri is not None and o is not None:
            for subj in self._pos.get(p_uri, {}).get(o, set()):
                yield Triple(subj, p_uri, o)
        elif s is not None and o is not None:
            for pred in self._osp.get(o, {}).get(s, set()):
                yield Triple(s, pred, o)
        elif s is not None:
            for pred, objs in self._spo.get(s, {}).items():
                for obj in objs:
                    yield Triple(s, pred, obj)
        elif p_uri is not None:
            for obj, subjs in self._pos.get(p_uri, {}).items():
                for subj in subjs:
                    yield Triple(subj, p_uri, obj)
        elif o is not None:
            for subj, preds in self._osp.get(o, {}).items():
                for pred in preds:
                    yield Triple(subj, pred, o)
        else:
            yield from self._triples

    def __len__(self) -> int:
        return len(self._triples)

    def __iter__(self) -> Iterator[Triple]:
        return iter(self._triples)

    def __contains__(self, triple: Triple) -> bool:
        return triple in self._triples

    def parse_turtle(self, content: str) -> None:
        from .ontology_graph_io import parse_turtle_content
        parse_turtle_content(self, content)

    def to_turtle(self) -> str:
        from .ontology_graph_io import serialize_turtle
        return serialize_turtle(self)

    def to_ntriples(self) -> str:
        from .ontology_graph_io import serialize_ntriples
        return serialize_ntriples(self)

    def to_jsonld(self) -> list:
        from .ontology_graph_io import serialize_jsonld
        return serialize_jsonld(self)

    def to_oxigraph(self) -> Any:
        """Exports graph to a pyoxigraph.Store if available (optional fast-path)."""
        try:
            import pyoxigraph as oxi  # type: ignore
        except ImportError:
            return None
        store = oxi.Store()
        nt = self.to_ntriples()
        if nt.strip():
            store.load(nt.encode("utf-8"), "application/n-triples")
        return store

