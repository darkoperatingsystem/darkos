"""
DarkOS Anti-Replay Verification Engine.
Implements Sliding-Window Deduplication, Monotonic Sequence Gating, and Timestamp Clamping.
"""

from __future__ import annotations

from collections import deque
import time
from typing import Dict, Optional, Set, Tuple
import uuid

from .identity import CryptoError
from .wire import DAWP2Frame


class ReplayError(CryptoError):
    """Raised when an inbound wire frame is identified as an invalid or replayed message."""


class ReplayDetector:
    """Detects and drops replayed, reordered, or time-skewed DAWP-2 wire frames."""

    def __init__(self, max_drift_seconds: float = 5.0, capacity: int = 1024) -> None:
        self.max_drift_us = int(max_drift_seconds * 1_000_000)
        self.capacity = capacity
        self.seen_tokens: Set[uuid.UUID] = set()
        self.order: deque = deque()
        self.last_seq_nums: Dict[str, int] = {}

    def verify_frame(
        self, frame: DAWP2Frame, reference_time_us: Optional[int] = None
    ) -> Tuple[bool, Optional[str]]:
        """
        Evaluate frame against anti-replay invariants:
        1. Timestamp skew clamp (|now - ts| <= max_drift).
        2. Strictly monotonic sequence number per peer source.
        3. Causality token uniqueness in sliding window ring buffer.
        """
        now_us = reference_time_us if reference_time_us is not None else int(time.time() * 1_000_000)

        # 1. Timestamp drift clamp
        if abs(now_us - frame.timestamp_us) > self.max_drift_us:
            return False, f"TIMESTAMP_SKEW_EXCEEDED: frame delta {abs(now_us - frame.timestamp_us)}us exceeds limit {self.max_drift_us}us"

        # 2. Causality token deduplication
        if frame.causality_token in self.seen_tokens:
            return False, f"REPLAY_ATTACK_DETECTED: causality token {frame.causality_token} already seen"

        # 3. Monotonic sequence counter
        src_key = str(frame.source_id)
        last_seq = self.last_seq_nums.get(src_key)
        if last_seq is not None and frame.seq_num <= last_seq:
            return False, f"NON_MONOTONIC_SEQUENCE: frame seq {frame.seq_num} <= last seen {last_seq}"

        # Record valid token into sliding window
        if len(self.order) >= self.capacity:
            oldest = self.order.popleft()
            self.seen_tokens.discard(oldest)

        self.order.append(frame.causality_token)
        self.seen_tokens.add(frame.causality_token)
        self.last_seq_nums[src_key] = frame.seq_num

        return True, None

    def reset(self) -> None:
        """Reset internal history and tracking buffers."""
        self.seen_tokens.clear()
        self.order.clear()
        self.last_seq_nums.clear()
