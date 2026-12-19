"""Compat shim: moved to darkos.mesh.mesh_postoffice (P1.5)."""
import sys
from ..mesh import mesh_postoffice as _m
sys.modules[__name__] = _m
