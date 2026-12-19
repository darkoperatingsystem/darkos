"""Compat shim: moved to darkos.supplychain.signing_engine (P1.5)."""
import sys
from ..supplychain import signing_engine as _m
sys.modules[__name__] = _m
