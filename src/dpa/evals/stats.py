"""Small-sample honesty: a score on 39 questions is an estimate, not a fact.

The Wilson interval is used because the plain normal interval collapses to zero width at 100%,
which is exactly where this golden set sits (39/39 would read as "100% +/- 0").
"""
from __future__ import annotations

import math

Z95 = 1.959964


def wilson_interval(successes: int, n: int, z: float = Z95) -> tuple[float, float] | None:
    """95% confidence range for a pass rate. None when there is nothing to measure."""
    if n <= 0:
        return None
    if not 0 <= successes <= n:
        raise ValueError("successes must be between 0 and n")
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    lo = 0.0 if successes == 0 else max(0.0, centre - half)
    hi = 1.0 if successes == n else min(1.0, centre + half)
    return round(lo, 4), round(hi, 4)
