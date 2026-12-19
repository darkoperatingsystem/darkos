"""Compat shim: moved to darkos.isolation.executor (P1.5)."""
import sys
from ..isolation import executor as _m
sys.modules[__name__] = _m
