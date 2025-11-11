"""Probability helper for牛老婆成功率 (port from camelCase.ts)."""

from __future__ import annotations

import math
from typing import Union

Number = Union[int, float]


def camel_case(
    lp_num: Number,
    ntr_success_count: Number,
    target_wife_num: Number,
    target_affection_level: Number,
    target_today_affection: Number = 0,  # kept for parity, currently unused
    affection: Number = 0,
    target_wife_affection: Number = 0,
) -> float:
    """Return success rate (0-100) following original JS atan formula."""
    try:
        delta = float(target_wife_affection) - float(affection)
    except (TypeError, ValueError):
        delta = 0.0
    base = 50.0 + (100.0 * math.atan(delta / 10.0)) / math.pi
    # Clamp between 0-100
    if base < 0:
        base = 0.0
    if base > 100:
        base = 100.0
    return round(base, 2)
