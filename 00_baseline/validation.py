"""Small numeric validation primitives shared with transitional callers."""

import math


def finite_number(name: str, value, minimum: float = 0, *, positive: bool = False) -> float:
    """要求数值有限且不低于下界；不把布尔值当成数值。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be numeric")
    if not math.isfinite(value) or value < minimum or (positive and value == minimum):
        raise ValueError(f"invalid {name}: {value}")
    return float(value)


__all__ = ["finite_number"]
