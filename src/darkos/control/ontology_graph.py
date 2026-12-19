"""Compat shim: moved to darkos.ontology.ontology_graph (P1.5)."""
import sys
from ..ontology import ontology_graph as _m
sys.modules[__name__] = _m
