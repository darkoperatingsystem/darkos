"""Compat shim: moved to darkos.ontology.ontology_smt (P1.5)."""
import sys
from ..ontology import ontology_smt as _m
sys.modules[__name__] = _m
