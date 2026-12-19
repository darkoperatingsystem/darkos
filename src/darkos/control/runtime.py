"""Compat shim: moved to darkos.isolation.runtime (P1.5)."""
import sys
from ..isolation import runtime as _m
sys.modules[__name__] = _m
