"""Compat shim: moved to darkos.mesh.mgtls_pki (P1.5)."""
import sys
from ..mesh import mgtls_pki as _m
sys.modules[__name__] = _m
