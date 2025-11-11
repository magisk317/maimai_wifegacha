"""Ensure wifeUser row exists (alias of koishi createUserData)."""

from __future__ import annotations

import logging
import sqlite3

from .db import ensure_user_record

logger = logging.getLogger(__name__)


def create_user_data(conn: sqlite3.Connection, user_id: str, group_id: str) -> None:
    """Ensure the current user has a wifeUser row."""
    ensure_user_record(conn, str(user_id), str(group_id))
    logger.debug("[wifegacha] ensure wifeUser row user=%s group=%s", user_id, group_id)
