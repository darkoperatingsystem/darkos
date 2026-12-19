"""Compat shim: moved to darkos.ontology.ontology (P1.5)."""
import sys
from ..ontology import ontology as _m
sys.modules[__name__] = _m
