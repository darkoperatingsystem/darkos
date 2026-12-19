"""Compat shim: moved to darkos.supplychain.signing_payload (P1.5)."""
import sys
from ..supplychain import signing_payload as _m
sys.modules[__name__] = _m
