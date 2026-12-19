"""Compat shim: moved to darkos.isolation.executor_types (P1.5)."""
import sys
from ..isolation import executor_types as _m
sys.modules[__name__] = _m
