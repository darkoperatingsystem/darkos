"""Compat shim: moved to darkos.supplychain.sbom_generators (P1.5)."""
import sys
from ..supplychain import sbom_generators as _m
sys.modules[__name__] = _m
