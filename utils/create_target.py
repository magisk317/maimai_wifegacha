"""Ensure target user exists (alias of koishi createTarget)."""

from __future__ import annotations

import logging
import sqlite3

from .db import ensure_user_record

logger = logging.getLogger(__name__)


def create_target(conn: sqlite3.Connection, target_user_id: str, group_id: str) -> None:
    ensure_user_record(conn, str(target_user_id), str(group_id))
    logger.debug("[wifegacha] ensure target wifeUser row user=%s group=%s", target_user_id, group_id)
