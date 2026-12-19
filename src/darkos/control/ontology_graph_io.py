"""Compat shim: moved to darkos.ontology.ontology_graph_io (P1.5)."""
import sys
from ..ontology import ontology_graph_io as _m
sys.modules[__name__] = _m
