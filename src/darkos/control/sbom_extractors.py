"""Compat shim: moved to darkos.supplychain.sbom_extractors (P1.5)."""
import sys
from ..supplychain import sbom_extractors as _m
sys.modules[__name__] = _m
