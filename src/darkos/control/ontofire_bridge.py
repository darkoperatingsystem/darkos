"""Compat shim: moved to darkos.ontology.ontofire_bridge (P1.5)."""
import sys
from ..ontology import ontofire_bridge as _m
sys.modules[__name__] = _m
