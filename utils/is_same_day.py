"""Date helpers replicating koishi isSameDay behaviour."""

from __future__ import annotations

import datetime as _dt
from typing import Optional, Union

Number = Union[int, float]


def _to_millis(value: Optional[Union[str, Number]]) -> Optional[int]:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return int(value)
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def is_same_day(stored_ts: Optional[Union[str, Number]], now_ts: Optional[int] = None) -> bool:
    """Return True if two timestamps (ms) fall on the same calendar day (local time)."""
    ts = _to_millis(stored_ts)
    if ts is None:
        return False
    now_ms = _to_millis(now_ts) or int(_dt.datetime.now().timestamp() * 1000)

    stored_date = _dt.datetime.fromtimestamp(ts / 1000).date()
    now_date = _dt.datetime.fromtimestamp(now_ms / 1000).date()
    return stored_date == now_date
