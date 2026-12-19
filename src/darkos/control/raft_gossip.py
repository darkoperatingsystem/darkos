"""Compat shim: moved to darkos.consensus.raft_gossip (P1.5)."""
import sys
from ..consensus import raft_gossip as _m
sys.modules[__name__] = _m
