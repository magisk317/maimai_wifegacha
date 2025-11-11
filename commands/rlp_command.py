""""亲亲" 指令，移植自 koishi wifegacha rlp.ts。"""

from __future__ import annotations

import json
import random
import time
from pathlib import Path
from typing import Optional, Tuple

try:  # MaiMai 运行环境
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

TRIGGER = "亲亲"

from ..utils import (
    DEFAULT_DB_PATH,
    COMMAND_PREFIX,
    COMMAND_PREFIX_PATTERN,
    affection_level,
    ensure_group_record,
    ensure_user_record,
    ensure_wife_group_entry,
    fetch_group,
    fetch_user,
    fetch_wife,
    get_wav_file,
    increment_group_stat,
    open_connection,
    save_user_histories,
    update_wife_group_stat,
    ensure_history_entry,
    load_histories,
    extract_plain_text,
    strip_command_prefix,
)


class RlpCommand(BaseCommand):
    """亲我老婆，增加好感度。"""

    command_name = "maimai_wifegacha_kiss"
    command_description = "亲我老婆以提升好感度"
    command_pattern = rf"^{COMMAND_PREFIX_PATTERN}?\s*{TRIGGER}\s*$"
    intercept_message = True

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._settings = None

    def _load_settings(self) -> None:
        if self._settings:
            return
        cfg = self.plugin_config or {}
        affection_cfg = cfg.get("affection", {})
        database_cfg = cfg.get("database", {})
        self._settings = {
            "enabled": affection_cfg.get("enabled", True),
            "cooldown": int(affection_cfg.get("cooldown", 5400)),
            "detailed": affection_cfg.get("detailed_reply", True),
            "voice_reply": affection_cfg.get("voice_reply", False),
            "voice_dir": affection_cfg.get("voice_dir"),
            "block_groups": {str(g) for g in affection_cfg.get("block_groups", [])},
            "db_path": database_cfg.get("path", DEFAULT_DB_PATH),
        }

    async def execute(self) -> Tuple[bool, Optional[str], bool]:
        self._load_settings()
        text = strip_command_prefix(extract_plain_text(self.message))
        if not text.startswith(TRIGGER):
            # fall back to raw regex
            return False, "no_match", False
        settings = self._settings
        if not settings["enabled"]:
            await self.send_text("亲亲功能未开启")
            return False, "disabled", True

        chat_stream = getattr(self.message, "chat_stream", None)
        group_info = getattr(chat_stream, "group_info", None)
        user_info = getattr(chat_stream, "user_info", None)
        if not chat_stream or not group_info or not user_info:
            await self.send_text("只能在群聊中使用亲亲~")
            return False, "not_group", True

        group_id = str(group_info.group_id)
        if group_id in settings["block_groups"]:
            return False, "blocked", True
        user_id = str(user_info.user_id)

        conn = open_connection(settings["db_path"])
        try:
            allowed, limit_msg = self._enforce_command_limit(
                conn, user_id, group_id, "亲亲"
            )
            if not allowed:
                await self.send_text(limit_msg)
                return False, "limit", True
            ensure_group_record(conn, group_id)
            ensure_user_record(conn, user_id, group_id)
            conn.commit()

            user_row = fetch_user(conn, user_id, group_id)
            group_row = fetch_group(conn, group_id)
            if not user_row or not group_row:
                await self.send_text("数据不存在，请稍后再试")
                return False, "missing_data", True
            wife_name = user_row.get("wifeName")
            if not wife_name:
                await self.send_text("你还没有老婆")
                return True, "no_wife", True
            wife_row = fetch_wife(conn, wife_name)
            if not wife_row:
                await self.send_text("未找到该老婆数据，请联系管理员")
                return False, "missing_wife", True
            ensure_wife_group_entry(conn, wife_row, group_id)

            now_ms = int(time.time() * 1000)
            last_ts = user_row.get("fuckWifeDate")
            if isinstance(last_ts, str):
                try:
                    last_ts = int(float(last_ts))
                except Exception:
                    last_ts = None
            if last_ts:
                diff_seconds = (now_ms - int(last_ts)) // 1000
            else:
                diff_seconds = settings["cooldown"] + 1

            if diff_seconds <= settings["cooldown"]:
                remain = settings["cooldown"] - diff_seconds
                minutes, seconds = divmod(remain, 60)
                await self.send_text(f"亲亲冷却中，还需{minutes}分{seconds}秒")
                return True, "cooldown", True

            delta = self._roll_affection_delta()
            histories = load_histories(user_row.get("wifeHistories"))
            target = ensure_history_entry(histories, wife_name)
            target_affection = target.get("affection", 0) + delta
            target["affection"] = target_affection
            target["affectionLevel"] = affection_level(target_affection)

            save_user_histories(conn, user_id, group_id, histories, now_ms)
            increment_group_stat(conn, group_id, "fuckTotalCount", 1)
            update_wife_group_stat(conn, wife_row, group_id, "fuckCount", 1)
            conn.commit()

            message_lines = [f"{wife_name}好感度{self._format_delta(delta)}"]
            if settings["detailed"]:
                message_lines.append(f"当前好感度：{target_affection}")
                message_lines.append(f"当前好感等级：{target['affectionLevel']}")
                message_lines.append("每级好感度会影响被牛老婆成功率")
            await self.send_text("\n".join(message_lines))
            if settings.get("voice_reply"):
                await self._send_voice_reply(wife_name)
            return True, "ok", True
        finally:
            conn.close()

    @staticmethod
    def _format_delta(delta: int) -> str:
        return f"+{delta}" if delta > 0 else str(delta)

    @staticmethod
    def _roll_affection_delta() -> int:
        roll = random.randint(1, 100)
        if roll <= 5:
            return -2
        if roll <= 15:
            return -1
        if roll <= 30:
            return 3
        if roll <= 55:
            return 2
        return 1

    async def _send_voice_reply(self, wife_name: str) -> None:
        voice_dir = self._settings.get("voice_dir")
        if not voice_dir:
            return
        random_file = get_wav_file(voice_dir)
        if not random_file:
            return
        voice_path = Path(voice_dir) / random_file
        if not voice_path.exists():
            return
        # 若运行环境暂不支持语音消息，至少提示可用文件路径
        await self.send_text(f"[语音]{wife_name}：{voice_path}")
