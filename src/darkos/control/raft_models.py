"""Compat shim: moved to darkos.consensus.raft_models (P1.5)."""
import sys
from ..consensus import raft_models as _m
sys.modules[__name__] = _m
