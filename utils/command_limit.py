"""Command usage limiting helpers for MaiMai wifegacha commands."""

from __future__ import annotations

import sqlite3
import time
from datetime import datetime, timezone
from typing import Tuple

LIMIT_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS maimai_wifegacha_command_limit (
    user_id        TEXT    NOT NULL,
    group_id       TEXT    NOT NULL,
    command_name   TEXT    NOT NULL,
    last_used_ts   INTEGER NOT NULL DEFAULT 0,
    daily_count    INTEGER NOT NULL DEFAULT 0,
    day_key        TEXT    NOT NULL,
    PRIMARY KEY (user_id, group_id, command_name)
)
"""


def _ensure_table(conn: sqlite3.Connection) -> None:
    conn.execute(LIMIT_TABLE_SQL)


def _today_key() -> str:
    return datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d")


def check_command_limit(
    conn: sqlite3.Connection,
    user_id: str,
    group_id: str,
    command_name: str,
    daily_limit: int,
    cooldown: int,
    label: str,
) -> Tuple[bool, str]:
    """Return (allowed, message)."""

    _ensure_table(conn)
    now = int(time.time())
    today = _today_key()

    row = conn.execute(
        """
        SELECT last_used_ts, daily_count, day_key
        FROM maimai_wifegacha_command_limit
        WHERE user_id = ? AND group_id = ? AND command_name = ?
        """,
        (user_id, group_id, command_name),
    ).fetchone()

    if row is None:
        conn.execute(
            """
            INSERT INTO maimai_wifegacha_command_limit
            (user_id, group_id, command_name, last_used_ts, daily_count, day_key)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (user_id, group_id, command_name, 0, 0, today),
        )
        conn.commit()
        row = (0, 0, today)

    last_used_ts, daily_count, day_key = row

    if day_key != today:
        daily_count = 0
        day_key = today

    if daily_limit > 0 and daily_count >= daily_limit:
        return False, f"{label}每天最多{daily_limit}次，请明天再来~"

    if cooldown > 0 and last_used_ts:
        elapsed = now - int(last_used_ts)
        if elapsed < cooldown:
            remain = cooldown - elapsed
            minutes, seconds = divmod(remain, 60)
            if minutes:
                return False, f"{label}太频繁了，请{minutes}分{seconds}秒后再试~"
            return False, f"{label}太频繁了，请{seconds}秒后再试~"

    conn.execute(
        """
        UPDATE maimai_wifegacha_command_limit
        SET last_used_ts = ?, daily_count = daily_count + 1, day_key = ?
        WHERE user_id = ? AND group_id = ? AND command_name = ?
        """,
        (now, day_key, user_id, group_id, command_name),
    )
    conn.commit()

    return True, ""
