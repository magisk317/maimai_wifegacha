"""离婚（koishi lh 指令）。"""

from __future__ import annotations

import json
import time
from typing import Any, Dict, Optional, Tuple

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

TRIGGER = "离婚"

from ..utils import (
    DEFAULT_DB_PATH,
    create_group_wife_data,
    ensure_group_record,
    ensure_history_entry,
    ensure_user_record,
    fetch_user,
    fetch_wife,
    increment_group_stat,
    is_same_day,
    load_histories,
    open_connection,
    update_wife_group_stat,
    COMMAND_PREFIX_PATTERN,
)


class LhCommand(BaseCommand):
    """解除当前老婆并扣减好感。"""

    command_name = "maimai_wifegacha_divorce"
    command_description = "离婚，刷新老婆状态"
    command_pattern = rf"^{COMMAND_PREFIX_PATTERN}{TRIGGER}$"
    intercept_message = True

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._settings = None

    def _load_settings(self) -> None:
        if self._settings:
            return
        cfg = self.plugin_config or {}
        divorce_cfg = cfg.get("divorce", {})
        self._settings = {
            "db_path": cfg.get("database", {}).get("path", DEFAULT_DB_PATH),
            "plugin_block_groups": {str(g) for g in cfg.get("plugin", {}).get("block_groups", [])},
            "enabled": divorce_cfg.get("enabled", True),
            "block_groups": {str(g) for g in divorce_cfg.get("block_groups", [])},
            "limit": int(divorce_cfg.get("limit", 10)),
            "cooldown": int(divorce_cfg.get("cooldown", 10)),
        }

    async def execute(self) -> Tuple[bool, Optional[str], bool]:
        self._load_settings()
        settings = self._settings
        chat_stream = getattr(self.message, "chat_stream", None)
        group_info = getattr(chat_stream, "group_info", None)
        user_info = getattr(chat_stream, "user_info", None)
        if not chat_stream or not group_info or not user_info:
            await self.send_text(f"请在群聊中使用“{TRIGGER}”。")
            return False, "not_group", True
        group_id = str(group_info.group_id)
        user_id = str(user_info.user_id)
        if group_id in settings["plugin_block_groups"]:
            return False, "blocked_group", True
        if not settings["enabled"] or group_id in settings["block_groups"]:
            await self.send_text("本群已禁用离婚功能。")
            return False, "disabled", True

        conn = open_connection(settings["db_path"])
        try:
            allowed, limit_msg = self._enforce_command_limit(
                conn, user_id, group_id, "离婚"
            )
            if not allowed:
                await self.send_text(limit_msg)
                return False, "limit", True
            ensure_group_record(conn, group_id)
            ensure_user_record(conn, user_id, group_id)
            conn.commit()
            user_row = fetch_user(conn, user_id, group_id)
            if not user_row:
                await self.send_text("未找到你的数据。")
                return False, "missing_user", True
            if not user_row.get("wifeName"):
                await self.send_text("你还没有老婆。")
                return False, "no_wife", True
            now_ms = int(time.time() * 1000)
            if not is_same_day(user_row.get("operationDate"), now_ms):
                conn.execute(
                    """
                    UPDATE wifeUser
                    SET operationDate=?, divorceCount=0, ntrCount=0
                    WHERE userId=? AND groupId=?
                    """,
                    (now_ms, user_id, group_id),
                )
                user_row["divorceCount"] = 0
            if user_row.get("divorceCount", 0) >= settings["limit"]:
                await self.send_text(f"你已经离婚 {settings['limit']} 次了，够了吧。")
                return False, "limit", True
            last_divorce = self._normalize_ts(user_row.get("divorceDate"))
            cooldown = settings["cooldown"]
            if last_divorce:
                diff = (now_ms - last_divorce) // 1000
                if diff < cooldown:
                    remain = cooldown - diff
                    minutes, seconds = divmod(remain, 60)
                    await self.send_text(f"离婚冷却中，{minutes}分{seconds}秒后再来。")
                    return False, "cooldown", True
            wife_name = user_row["wifeName"]
            wife_row = fetch_wife(conn, wife_name)
            if not wife_row:
                await self.send_text("老婆数据缺失，无法离婚。")
                return False, "missing_wife", True
            create_group_wife_data(conn, wife_name, group_id)

            histories = load_histories(user_row.get("wifeHistories"))
            history_entry = ensure_history_entry(histories, wife_name)
            history_entry["affection"] = max(0, history_entry.get("affection", 0) - 1)
            history_entry["divorceCount"] = history_entry.get("divorceCount", 0) + 1

            total_affection = max(0, int(user_row.get("totalAffection") or 0) - 1)
            conn.execute(
                """
                UPDATE wifeUser
                SET wifeHistories=?, wifeName='', divorceCount=COALESCE(divorceCount,0)+1,
                    divorceDate=?, totalAffection=?
                WHERE userId=? AND groupId=?
                """,
                (json.dumps(histories, ensure_ascii=False), now_ms, total_affection, user_id, group_id),
            )
            increment_group_stat(conn, group_id, "divorceTotalCount", 1)
            update_wife_group_stat(conn, wife_row, group_id, "divorceCount", 1)
            conn.commit()
            await self.send_text(f"你和 {wife_name} 离婚了，她对你的好感度 -1。")
            return True, "ok", True
        finally:
            conn.close()

    @staticmethod
    def _normalize_ts(value: Any) -> Optional[int]:
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return int(value)
        try:
            return int(float(value))
        except Exception:
            return None
