"""Compat shim: moved to darkos.telemetry.otel_hooks (P1.5)."""
import sys
from ..telemetry import otel_hooks as _m
sys.modules[__name__] = _m
