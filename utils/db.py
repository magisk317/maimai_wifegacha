"""SQLite helpers for accessing existing wifegacha data."""

from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

DEFAULT_DB_PATH = "/home/user/docker/koishi/data/data/koishi.db"


def open_connection(db_path: str) -> sqlite3.Connection:
    path = Path(db_path or DEFAULT_DB_PATH)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def _load_json(raw: Any, default):
    if raw in (None, "", "null"):
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


def ensure_user_record(conn: sqlite3.Connection, user_id: str, group_id: str) -> None:
    cur = conn.execute(
        "SELECT id FROM wifeUser WHERE userId=? AND groupId=?",
        (user_id, group_id),
    )
    if cur.fetchone():
        return
    yesterday = int((time.time() - 86400) * 1000)
    conn.execute(
        """
        INSERT INTO wifeUser (
            userId, groupId, wifeName, operationDate, ntrOrdinal,
            fuckWifeDate, lpdaDate, divorceDate, wifeHistories,
            interactionWithOtherUser, createdAt, ntrCount, ntrTotalCount,
            ntrSuccessCount, drawCount, exchangeCount, divorceCount,
            totalAffection, targetNtrCount, targetNtrSuccessCount
        ) VALUES (?, ?, '', ?, 0, ?, ?, ?, ?, ?, ?, 0, 0, 0, 0, 0, 0, 0, 0, 0)
        """,
        (
            user_id,
            group_id,
            yesterday,
            yesterday,
            yesterday,
            yesterday,
            json.dumps([], ensure_ascii=False),
            json.dumps([], ensure_ascii=False),
            int(time.time() * 1000),
        ),
    )


def ensure_group_record(conn: sqlite3.Connection, group_id: str) -> None:
    cur = conn.execute("SELECT id FROM groupData WHERE groupId=?", (group_id,))
    if cur.fetchone():
        return
    conn.execute(
        """
        INSERT INTO groupData (groupId, drawCount, ntrTotalCount, ntrSuccessCount,
                               exchangeCount, divorceTotalCount, fuckTotalCount)
        VALUES (?, 0, 0, 0, 0, 0, 0)
        """,
        (group_id,),
    )


def fetch_user(conn: sqlite3.Connection, user_id: str, group_id: str) -> Optional[Dict[str, Any]]:
    cur = conn.execute(
        "SELECT * FROM wifeUser WHERE userId=? AND groupId=?",
        (user_id, group_id),
    )
    row = cur.fetchone()
    return dict(row) if row else None


def fetch_group(conn: sqlite3.Connection, group_id: str) -> Optional[Dict[str, Any]]:
    cur = conn.execute("SELECT * FROM groupData WHERE groupId=?", (group_id,))
    row = cur.fetchone()
    return dict(row) if row else None


def fetch_wife(conn: sqlite3.Connection, wife_name: str) -> Optional[Dict[str, Any]]:
    cur = conn.execute("SELECT * FROM wifeData WHERE name=?", (wife_name,))
    row = cur.fetchone()
    return dict(row) if row else None


def ensure_wife_group_entry(conn: sqlite3.Connection, wife_row: Dict[str, Any], group_id: str) -> Dict[str, Any]:
    group_data = _load_json(wife_row.get("groupData"), [])
    found = False
    for item in group_data:
        if item.get("groupId") == group_id:
            found = True
            break
    if not found:
        group_data.append(
            {
                "groupId": group_id,
                "drawCount": 0,
                "ntrCount": 0,
                "fuckCount": 0,
                "divorceCount": 0,
                "ntrFailCount": 0,
            }
        )
        conn.execute(
            "UPDATE wifeData SET groupData=? WHERE id=?",
            (json.dumps(group_data, ensure_ascii=False), wife_row["id"]),
        )
        wife_row["groupData"] = json.dumps(group_data, ensure_ascii=False)
    return group_data


def update_wife_group_stat(
    conn: sqlite3.Connection,
    wife_row: Dict[str, Any],
    group_id: str,
    key: str,
    delta: int,
) -> None:
    group_data = _load_json(wife_row.get("groupData"), [])
    for item in group_data:
        if item.get("groupId") == group_id:
            item[key] = item.get(key, 0) + delta
            break
    else:
        group_data.append(
            {
                "groupId": group_id,
                "drawCount": 0,
                "ntrCount": 0,
                "fuckCount": delta if key == "fuckCount" else 0,
                "divorceCount": 0,
                "ntrFailCount": 0,
            }
        )
    conn.execute(
        "UPDATE wifeData SET groupData=? WHERE id=?",
        (json.dumps(group_data, ensure_ascii=False), wife_row["id"]),
    )


def save_user_histories(
    conn: sqlite3.Connection,
    user_id: str,
    group_id: str,
    histories: Any,
    fuck_date_ms: int,
) -> None:
    conn.execute(
        "UPDATE wifeUser SET wifeHistories=?, fuckWifeDate=? WHERE userId=? AND groupId=?",
        (
            json.dumps(histories, ensure_ascii=False),
            fuck_date_ms,
            user_id,
            group_id,
        ),
    )


def increment_group_stat(conn: sqlite3.Connection, group_id: str, column: str, delta: int = 1) -> None:
    conn.execute(
        f"UPDATE groupData SET {column} = COALESCE({column}, 0) + ? WHERE groupId=?",
        (delta, group_id),
    )
