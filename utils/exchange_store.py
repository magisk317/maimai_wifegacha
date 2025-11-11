"""Persistent exchange request storage."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Dict, Optional, Tuple

STORE_PATH = Path(__file__).resolve().parents[1] / ".exchange_requests.json"


def _load() -> Dict[str, dict]:
    if not STORE_PATH.exists():
        return {}
    try:
        return json.loads(STORE_PATH.read_text(encoding="utf-8"))  # type: ignore[return-value]
    except Exception:
        return {}


def _save(data: Dict[str, dict]) -> None:
    STORE_PATH.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def cleanup(now: Optional[float] = None) -> None:
    snapshot = _load()
    changed = False
    current = now or time.time()
    for key in list(snapshot.keys()):
        if snapshot[key].get("expires", 0) < current:
            snapshot.pop(key, None)
            changed = True
    if changed:
        _save(snapshot)


def set_request(group_id: str, responder_id: str, requester_id: str, ttl_seconds: int) -> None:
    snapshot = _load()
    key = f"{group_id}:{responder_id}"
    snapshot[key] = {"requester": requester_id, "expires": time.time() + ttl_seconds}
    _save(snapshot)


def pop_request(group_id: str, responder_id: str) -> Optional[dict]:
    snapshot = _load()
    key = f"{group_id}:{responder_id}"
    entry = snapshot.pop(key, None)
    _save(snapshot)
    return entry
