"""Compat shim: moved to darkos.ontology.ontology_reasoner (P1.5)."""
import sys
from ..ontology import ontology_reasoner as _m
sys.modules[__name__] = _m
