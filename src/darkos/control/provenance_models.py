"""Compat shim: moved to darkos.supplychain.provenance_models (P1.5)."""
import sys
from ..supplychain import provenance_models as _m
sys.modules[__name__] = _m
