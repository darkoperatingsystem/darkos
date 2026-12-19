"""Compat shim: moved to darkos.telemetry.otel_prometheus (P1.5)."""
import sys
from ..telemetry import otel_prometheus as _m
sys.modules[__name__] = _m
