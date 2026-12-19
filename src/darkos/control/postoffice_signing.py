"""Compat shim: moved to darkos.mesh.postoffice_signing (P1.5)."""
import sys
from ..mesh import postoffice_signing as _m
sys.modules[__name__] = _m
