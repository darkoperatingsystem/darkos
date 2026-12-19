"""Compat shim: moved to darkos.consensus.raft_storage (P1.5)."""
import sys
from ..consensus import raft_storage as _m
sys.modules[__name__] = _m
