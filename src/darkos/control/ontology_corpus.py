"""Compat shim: moved to darkos.ontology.ontology_corpus (P1.5)."""
import sys
from ..ontology import ontology_corpus as _m
sys.modules[__name__] = _m
