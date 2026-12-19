"""Compat shim: moved to darkos.telemetry.otel_cockpit_stream (P1.5)."""
import sys
from ..telemetry import otel_cockpit_stream as _m
sys.modules[__name__] = _m
