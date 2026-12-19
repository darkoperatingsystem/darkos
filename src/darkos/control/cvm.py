"""Compat shim: moved to darkos.isolation.cvm (P1.5)."""
import sys
from ..isolation import cvm as _m
sys.modules[__name__] = _m
