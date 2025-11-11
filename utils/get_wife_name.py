"""Group-level wife name pool helpers (port of checkGroupDate)."""

from __future__ import annotations

import random
import sqlite3
import time
from typing import Dict, List, Optional

from .db import fetch_user
from .is_same_day import is_same_day

_wife_name_cache: Dict[str, List[str]] = {}


def _load_available_wives(conn: sqlite3.Connection, group_id: str) -> List[str]:
    all_wives = [
        row["name"]
        for row in conn.execute("SELECT name FROM wifeData WHERE COALESCE(name, '') != ''")
        if row["name"]
    ]
    assigned = {
        row["wifeName"]
        for row in conn.execute(
            "SELECT wifeName FROM wifeUser WHERE groupId=? AND COALESCE(wifeName, '') != ''",
            (group_id,),
        )
        if row["wifeName"]
    }
    return [name for name in all_wives if name not in assigned]


def _ensure_group_cache(conn: sqlite3.Connection, group_id: str) -> List[str]:
    group_id = str(group_id)
    if group_id not in _wife_name_cache:
        _wife_name_cache[group_id] = _load_available_wives(conn, group_id)
    return _wife_name_cache[group_id]


def refresh_group_pool(conn: sqlite3.Connection, group_id: str) -> None:
    """Force refresh of cached pool for a given group."""
    _wife_name_cache[str(group_id)] = _load_available_wives(conn, str(group_id))


def check_group_date(conn: sqlite3.Connection, group_id: str, user_id: str, now_ms: Optional[int] = None) -> Optional[str]:
    """Return a random wife name for the day, mimicking Koishi behaviour."""
    user_row = fetch_user(conn, str(user_id), str(group_id))
    if not user_row:
        return None
    now_ts = now_ms or int(time.time() * 1000)

    if is_same_day(user_row.get("operationDate"), now_ts):
        if user_row.get("wifeName"):
            return None
        pool = _ensure_group_cache(conn, str(group_id))
        if not pool:
            return None
        index = random.randrange(len(pool))
        return pool.pop(index)

    # Reset daily fields and rebuild available list
    conn.execute(
        """
        UPDATE wifeUser
        SET operationDate=?, ntrCount=0, divorceCount=0, wifeName=''
        WHERE userId=? AND groupId=?
        """,
        (now_ts, str(user_id), str(group_id)),
    )
    refresh_group_pool(conn, str(group_id))
    return check_group_date(conn, group_id, user_id, now_ts)
