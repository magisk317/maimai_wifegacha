"""Ensure wifeData.groupData has an entry for current group."""

from __future__ import annotations

import logging
import sqlite3

from .db import ensure_wife_group_entry, fetch_wife

logger = logging.getLogger(__name__)


def create_group_wife_data(conn: sqlite3.Connection, wife_name: str, group_id: str) -> None:
    wife = fetch_wife(conn, wife_name)
    if not wife:
        logger.warning("[wifegacha] missing wifeData when ensuring group entry: %s", wife_name)
        return
    ensure_wife_group_entry(conn, wife, str(group_id))
    logger.debug("[wifegacha] ensure wifeData.groupData entry wife=%s group=%s", wife_name, group_id)
