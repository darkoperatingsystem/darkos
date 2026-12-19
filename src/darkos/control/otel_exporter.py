"""Compat shim: moved to darkos.telemetry.otel_exporter (P1.5)."""
import sys
from ..telemetry import otel_exporter as _m
sys.modules[__name__] = _m
