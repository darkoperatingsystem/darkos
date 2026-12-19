"""Compat shim: moved to darkos.ontology.ontology_sparql (P1.5)."""
import sys
from ..ontology import ontology_sparql as _m
sys.modules[__name__] = _m
