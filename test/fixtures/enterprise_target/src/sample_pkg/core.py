"""Core metric computation for enterprise sample package."""

from typing import Dict, List
from .math import MathHelper


class MetricEngine:
    """Computes summary statistics over numeric sequences."""

    def __init__(self, name: str = "default") -> None:
        self.name = name

    def compute_metrics(self, values: List[float]) -> Dict[str, float]:
        """Calculates count, sum, and mean over values."""
        if not values:
            return {"count": 0.0, "total": 0.0, "mean": 0.0}
        total = sum(values)
        count = float(len(values))
        mean = MathHelper.safe_divide(total, count)
        return {"count": count, "total": total, "mean": mean}
