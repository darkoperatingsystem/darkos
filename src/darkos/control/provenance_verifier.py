"""Compat shim: moved to darkos.supplychain.provenance_verifier (P1.5)."""
import sys
from ..supplychain import provenance_verifier as _m
sys.modules[__name__] = _m
