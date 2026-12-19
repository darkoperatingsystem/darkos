"""Compat shim: moved to darkos.telemetry.otel_tracer (P1.5)."""
import sys
from ..telemetry import otel_tracer as _m
sys.modules[__name__] = _m
