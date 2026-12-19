"""Compat shim: moved to darkos.ontology.ontology_alignment (P1.5)."""
import sys
from ..ontology import ontology_alignment as _m
sys.modules[__name__] = _m
