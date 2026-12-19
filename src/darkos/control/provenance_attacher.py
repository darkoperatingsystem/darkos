"""Compat shim: moved to darkos.supplychain.provenance_attacher (P1.5)."""
import sys
from ..supplychain import provenance_attacher as _m
sys.modules[__name__] = _m
