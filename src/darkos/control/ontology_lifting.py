"""Compat shim: moved to darkos.ontology.ontology_lifting (P1.5)."""
import sys
from ..ontology import ontology_lifting as _m
sys.modules[__name__] = _m
