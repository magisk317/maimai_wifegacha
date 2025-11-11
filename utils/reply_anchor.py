"""Locate DatabaseMessages rows for replying, falling back to on-the-fly serialization."""

from __future__ import annotations

import time
from typing import Any, Optional

try:
    from src.chat.message_receive.message import MessageRecv
    from src.common.data_models.database_data_model import DatabaseMessages
    from src.plugin_system.apis import message_api
    from src.common.logger import get_logger
except Exception:  # pragma: no cover - allow IDE linting without MaiBot runtime
    MessageRecv = Any  # type: ignore
    DatabaseMessages = Any  # type: ignore
    message_api = None  # type: ignore

    def get_logger(_name):  # type: ignore
        return None


logger = get_logger("maimai_wifegacha.reply_anchor")


def build_reply_anchor(message: MessageRecv) -> Optional[DatabaseMessages]:
    """Find the stored DatabaseMessages row for `message`, fallback to synthetic one."""
    if message is None:
        return None
    chat_stream = getattr(message, "chat_stream", None)
    info = getattr(message, "message_info", None)
    if not chat_stream or not info:
        return None

    stream_id = getattr(chat_stream, "stream_id", None)
    msg_id = getattr(info, "message_id", None)
    if not stream_id or not msg_id:
        return None

    # 1. Try querying历史记录，以获取真实 DatabaseMessages（平台引用更稳定）
    anchor = _lookup_from_database(stream_id, str(msg_id), info)
    if anchor:
        if logger:
            logger.info("[wifegacha] reply anchor resolved via DB msg_id=%s", msg_id)
        return anchor

    # 2. Fallback: 手工构造（字段尽量完整，供 send_api 使用）
    if logger:
        logger.info("[wifegacha] reply anchor fallback build msg_id=%s", msg_id)
    return _build_from_message(message, stream_id, info)


def _lookup_from_database(stream_id: str, msg_id: str, info: Any) -> Optional[DatabaseMessages]:
    if message_api is None:
        return None
    try:
        base_ts = float(getattr(info, "time", 0) or time.time())
    except Exception:
        base_ts = time.time()
    start_ts = base_ts - 300
    end_ts = base_ts + 5
    try:
        records = message_api.get_messages_by_time_in_chat_inclusive(
            chat_id=str(stream_id),
            start_time=start_ts,
            end_time=end_ts,
            limit=40,
            limit_mode="latest",
            filter_mai=False,
            filter_command=False,
        )
    except Exception:
        if logger:
            logger.info("[wifegacha] reply anchor DB lookup failed stream_id=%s", stream_id)
        return None

    for record in reversed(records):
        if getattr(record, "message_id", None) == msg_id:
            if logger:
                logger.info("[wifegacha] DB anchor matched stream_id=%s msg_id=%s", stream_id, msg_id)
            return record
    return None


def _build_from_message(message: MessageRecv, stream_id: str, info: Any) -> Optional[DatabaseMessages]:
    user_info = getattr(info, "user_info", None)
    group_info = getattr(info, "group_info", None)
    chat_stream = getattr(message, "chat_stream", None)
    if not user_info or not chat_stream:
        return None
    chat_user_info = getattr(chat_stream, "user_info", None)
    try:
        return DatabaseMessages(
            message_id=str(getattr(info, "message_id", "")),
            time=float(getattr(info, "time", 0) or 0.0),
            chat_id=str(stream_id),
            processed_plain_text=getattr(message, "processed_plain_text", "") or "",
            display_message="",
            user_id=str(getattr(user_info, "user_id", "") or ""),
            user_nickname=getattr(user_info, "user_nickname", "") or "",
            user_cardname=getattr(user_info, "user_cardname", None),
            user_platform=getattr(user_info, "platform", "") or "",
            chat_info_group_id=str(getattr(group_info, "group_id", "")) if group_info else None,
            chat_info_group_name=getattr(group_info, "group_name", "") if group_info else None,
            chat_info_group_platform=getattr(group_info, "group_platform", None) if group_info else None,
            chat_info_user_id=str(getattr(chat_user_info, "user_id", "")) if chat_user_info else "",
            chat_info_user_nickname=(getattr(chat_user_info, "user_nickname", "") or "")
            if chat_user_info
            else "",
            chat_info_user_cardname=getattr(chat_user_info, "user_cardname", None) if chat_user_info else None,
            chat_info_user_platform=(getattr(chat_user_info, "platform", "") or "")
            if chat_user_info
            else "",
            chat_info_stream_id=str(stream_id),
            chat_info_platform=getattr(chat_stream, "platform", "") or "",
            chat_info_create_time=float(getattr(chat_stream, "create_time", 0) or 0.0),
            chat_info_last_active_time=float(getattr(chat_stream, "last_active_time", 0) or 0.0),
        )
    except Exception as exc:
        if logger:
            logger.warning(
                "[wifegacha] build_from_message failed stream=%s err=%s", stream_id, exc
            )
        return None
