"""Ensure bilateral interactionWithOtherUser entries exist."""

from __future__ import annotations

import json
import logging
import sqlite3
from typing import Any, Dict, List

from .db import ensure_user_record, fetch_user

logger = logging.getLogger(__name__)


def _load_list(raw: Any) -> List[Dict[str, Any]]:
    if not raw:
        return []
    if isinstance(raw, list):
        return list(raw)
    if isinstance(raw, str):
        try:
            data = json.loads(raw)
            return data if isinstance(data, list) else []
        except Exception:
            return []
    return []


def _dump_list(data: List[Dict[str, Any]]) -> str:
    return json.dumps(data, ensure_ascii=False)


def create_interaction(conn: sqlite3.Connection, user_id: str, other_user_id: str, group_id: str) -> None:
    """Mimic Koishi createInteraction by ensuring双方交互计数."""
    if not user_id or not other_user_id:
        return
    ensure_user_record(conn, str(user_id), str(group_id))
    ensure_user_record(conn, str(other_user_id), str(group_id))

    user = fetch_user(conn, str(user_id), str(group_id))
    target = fetch_user(conn, str(other_user_id), str(group_id))
    if not user or not target:
        logger.warning("[wifegacha] cannot create interaction, missing user rows")
        return

    updated = False
    user_interactions = _load_list(user.get("interactionWithOtherUser"))
    if not any(
        item.get("otherUserId") == str(other_user_id) and item.get("groupId") == str(group_id)
        for item in user_interactions
    ):
        user_interactions.append(
            {
                "otherUserId": str(other_user_id),
                "groupId": str(group_id),
                "ntrCount": 0,
                "ntrSuccessCount": 0,
                "exchangeCount": 0,
            }
        )
        updated = True
    if updated:
        conn.execute(
            "UPDATE wifeUser SET interactionWithOtherUser=? WHERE userId=? AND groupId=?",
            (_dump_list(user_interactions), str(user_id), str(group_id)),
        )

    target_updated = False
    target_interactions = _load_list(target.get("interactionWithOtherUser"))
    if not any(
        item.get("otherUserId") == str(user_id) and item.get("groupId") == str(group_id)
        for item in target_interactions
    ):
        target_interactions.append(
            {
                "otherUserId": str(user_id),
                "groupId": str(group_id),
                "ntrCount": 0,
                "ntrSuccessCount": 0,
                "exchangeCount": 0,
            }
        )
        target_updated = True
    if target_updated:
        conn.execute(
            "UPDATE wifeUser SET interactionWithOtherUser=? WHERE userId=? AND groupId=?",
            (_dump_list(target_interactions), str(other_user_id), str(group_id)),
        )

    if updated or target_updated:
        logger.debug(
            "[wifegacha] ensure interaction pair user=%s other=%s group=%s",
            user_id,
            other_user_id,
            group_id,
        )
