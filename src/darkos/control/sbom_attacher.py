"""Compat shim: moved to darkos.supplychain.sbom_attacher (P1.5)."""
import sys
from ..supplychain import sbom_attacher as _m
sys.modules[__name__] = _m
