"""Ensure groupData row exists."""

from __future__ import annotations

import logging
import sqlite3

from .db import ensure_group_record

logger = logging.getLogger(__name__)


def create_group_data(conn: sqlite3.Connection, group_id: str) -> None:
    ensure_group_record(conn, str(group_id))
    logger.debug("[wifegacha] ensure groupData row group=%s", group_id)
