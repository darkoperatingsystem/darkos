"""Compat shim: moved to darkos.telemetry.otel_logger (P1.5)."""
import sys
from ..telemetry import otel_logger as _m
sys.modules[__name__] = _m
