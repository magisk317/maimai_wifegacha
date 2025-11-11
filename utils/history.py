"""History helpers shared by commands."""

from __future__ import annotations

import json
import time
from typing import Any, List, Dict


def load_histories(raw: Any) -> List[Dict[str, Any]]:
    if not raw:
        return []
    if isinstance(raw, list):
        return raw
    try:
        data = json.loads(raw)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def ensure_history_entry(histories: List[Dict[str, Any]], wife_name: str) -> Dict[str, Any]:
    for item in histories:
        if item.get("wifeName") == wife_name:
            return item
    entry = {
        "wifeName": wife_name,
        "getWifeDate": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()),
        "getNum": 0,
        "isNtr": False,
        "ntrGetCount": 0,
        "exchangeGetCount": 0,
        "divorceCount": 0,
        "affection": 0,
        "affectionLevel": 0,
        "lastDrawTs": int(time.time()),
    }
    histories.append(entry)
    return entry
