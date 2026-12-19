"""Compat shim: moved to darkos.telemetry.otel_metrics (P1.5)."""
import sys
from ..telemetry import otel_metrics as _m
sys.modules[__name__] = _m
