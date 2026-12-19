"""Math utilities for enterprise sample package."""


class MathHelper:
    """Helper class for mathematical operations."""

    @staticmethod
    def safe_divide(a: float, b: float, default: float = 0.0) -> float:
        """Safely divides a by b, returning default if b is zero."""
        if b == 0.0:
            return default
        return a / b
