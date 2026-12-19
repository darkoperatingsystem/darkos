"""Compat shim: moved to darkos.supplychain.signing_gate (P1.5)."""
import sys
from ..supplychain import signing_gate as _m
sys.modules[__name__] = _m
