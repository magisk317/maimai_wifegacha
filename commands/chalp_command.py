"""查老婆指令 (from koishi chalp)."""

from __future__ import annotations

import re
from typing import Optional, Tuple

try:  # 运行在 MaiMBot 内部时可用
    from src.plugin_system import BaseCommand, CommandInfo
except Exception:  # 便于在 IDE 中静态检查
    class BaseCommand:  # type: ignore
        async def send_text(self, *_args, **_kwargs):
            raise NotImplementedError

    class CommandInfo:  # type: ignore
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

from ..base import WifeGachaCommand

BaseCommand = WifeGachaCommand

from ..utils import (
    DEFAULT_DB_PATH,
    ensure_group_record,
    ensure_user_record,
    fetch_user,
    fetch_wife,
    open_connection,
    extract_plain_text,
    extract_first_id_from_mentions,
    strip_command_prefix,
    COMMAND_PREFIX_PATTERN,
)


TRIGGER = "查老婆"


class ChalpCommand(BaseCommand):
    """查询自己或目标的老婆信息。"""

    command_name = "maimai_wifegacha_query"
    command_description = "查看自己的老婆或@目标的老婆"
    command_pattern = rf"^{COMMAND_PREFIX_PATTERN}{TRIGGER}(?:\s+.*)?$"
    intercept_message = True

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._settings = None

    def _load_settings(self) -> None:
        if self._settings:
            return
        cfg = self.plugin_config or {}
        cfg_section = cfg.get("query", {})
        db_cfg = cfg.get("database", {})
        self._settings = {
            "enabled": cfg_section.get("enabled", True),
            "block_groups": {str(g) for g in cfg_section.get("block_groups", [])},
            "db_path": db_cfg.get("path", DEFAULT_DB_PATH),
        }

    async def execute(self) -> Tuple[bool, Optional[str], bool]:
        self._load_settings()
        settings = self._settings
        if not settings["enabled"]:
            return False, "query_disabled", True
        chat_stream = getattr(self.message, "chat_stream", None)
        group_info = getattr(chat_stream, "group_info", None)
        user_info = getattr(chat_stream, "user_info", None)
        if not chat_stream or not group_info or not user_info:
            await self.send_text("只能在群聊里查老婆呀~")
            return False, "not_group", True
        group_id = str(group_info.group_id)
        if group_id in settings["block_groups"]:
            return False, "blocked_group", True
        requester_id = str(user_info.user_id)
        target_id = self._extract_target_id(requester_id)
        if not target_id:
            await self.send_text("未找到查询对象")
            return False, "no_target", True

        conn = open_connection(settings["db_path"])
        try:
            allowed, limit_msg = self._enforce_command_limit(
                conn, requester_id, group_id, "查老婆"
            )
            if not allowed:
                await self.send_text(limit_msg)
                return False, "limit", True
            ensure_group_record(conn, group_id)
            ensure_user_record(conn, target_id, group_id)
            conn.commit()
            user_row = fetch_user(conn, target_id, group_id)
            if not user_row:
                await self.send_text("数据不存在，请稍后再试")
                return False, "missing_data", True
            wife_name = user_row.get("wifeName")
            if not wife_name:
                if target_id == requester_id:
                    await self.send_text("你还没有老婆")
                else:
                    await self.send_text("Ta 还没有老婆")
                return True, "no_wife", True
            wife_row = fetch_wife(conn, wife_name)
            come_from = wife_row.get("comeFrom") if wife_row else ""
            if target_id == requester_id:
                prefix = "你的老婆是"
            else:
                prefix = "Ta 的老婆是"
            reply = f"{prefix} {wife_name}"
            if come_from:
                reply += f"，来自《{come_from}》"
            await self.send_text(reply)
            return True, "ok", True
        finally:
            conn.close()

    def _extract_target_id(self, default_user_id: str) -> Optional[str]:
        text = strip_command_prefix(extract_plain_text(self.message))
        if not text:
            return default_user_id
        target = extract_first_id_from_mentions(text)
        if target:
            return target
        arg = text.replace(TRIGGER, "", 1).strip()
        if arg:
            digits = re.findall(r"(\d{5,})", arg)
            if digits:
                return digits[0]
        return default_user_id
