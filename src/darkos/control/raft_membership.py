"""Compat shim: moved to darkos.consensus.raft_membership (P1.5)."""
import sys
from ..consensus import raft_membership as _m
sys.modules[__name__] = _m
