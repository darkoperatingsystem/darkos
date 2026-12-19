"""Substrate adapter layer: child-process invokers and role adapters (never imports foreign code in-process)."""

from .errors import SubstrateUnavailable

__all__ = ["SubstrateUnavailable"]
