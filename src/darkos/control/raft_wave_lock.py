"""Compat shim: moved to darkos.consensus.raft_wave_lock (P1.5)."""
import sys
from ..consensus import raft_wave_lock as _m
sys.modules[__name__] = _m
