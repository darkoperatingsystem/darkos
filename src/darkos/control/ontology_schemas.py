"""Compat shim: moved to darkos.ontology.ontology_schemas (P1.5)."""
import sys
from ..ontology import ontology_schemas as _m
sys.modules[__name__] = _m
