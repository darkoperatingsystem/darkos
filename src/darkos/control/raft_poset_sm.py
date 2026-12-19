"""Compat shim: moved to darkos.consensus.raft_poset_sm (P1.5)."""
import sys
from ..consensus import raft_poset_sm as _m
sys.modules[__name__] = _m
