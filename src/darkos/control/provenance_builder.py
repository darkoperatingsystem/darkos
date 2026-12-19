"""Compat shim: moved to darkos.supplychain.provenance_builder (P1.5)."""
import sys
from ..supplychain import provenance_builder as _m
sys.modules[__name__] = _m
