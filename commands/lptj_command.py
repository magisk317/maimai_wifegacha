"""老婆图鉴指令 (koishi lptj)."""

from __future__ import annotations

import asyncio
import base64
import logging
from typing import List, Optional, Sequence, Tuple

try:
    from src.plugin_system import BaseCommand, CommandInfo
except Exception:
    class BaseCommand:  # type: ignore
        async def send_text(self, *_args, **_kwargs):
            raise NotImplementedError

    class CommandInfo:  # type: ignore
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

from ..base import WifeGachaCommand

BaseCommand = WifeGachaCommand

TRIGGER = "老婆图鉴"
logger = logging.getLogger("maimai_wifegacha.lptj")

from ..utils import (
    DEFAULT_DB_PATH,
    COMMAND_PREFIX_PATTERN,
    ensure_group_record,
    ensure_user_record,
    fetch_user,
    load_histories,
    open_connection,
    sprit,
)


class LptjCommand(BaseCommand):
    """老婆图鉴（文字版）。"""

    command_name = "maimai_wifegacha_album"
    command_description = "查看个人老婆图鉴"
    command_pattern = rf"^{COMMAND_PREFIX_PATTERN}?\s*{TRIGGER}(?:\s+.*)?$"
    intercept_message = True

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._settings = None

    def _load_settings(self) -> None:
        if self._settings:
            return
        cfg = self.plugin_config or {}
        section = cfg.get("album", {})
        db_cfg = cfg.get("database", {})
        permissions_cfg = cfg.get("permissions", {})
        assets_cfg = cfg.get("assets", {})
        resized_dir = assets_cfg.get("resized_dir")
        resized_color = str(resized_dir) + "/color" if resized_dir else None
        resized_gray = str(resized_dir) + "/gray" if resized_dir else None
        self._settings = {
            "enabled": section.get("enabled", True),
            "block_groups": {str(g) for g in section.get("block_groups", [])},
            "include_ntr": section.get("include_ntr", False),
            "db_path": db_cfg.get("path", DEFAULT_DB_PATH),
            "image_collage": section.get("image_collage", True),
            "color_dir": section.get("color_dir", resized_color),
            "gray_dir": section.get("gray_dir", resized_gray),
            "render_dir": assets_cfg.get("render_mix_dir"),
            "name_separator": permissions_cfg.get("name_separator", "+"),
        }

    async def execute(self) -> Tuple[bool, Optional[str], bool]:
        self._load_settings()
        settings = self._settings
        if not settings["enabled"]:
            return False, "album_disabled", True
        chat_stream = getattr(self.message, "chat_stream", None)
        group_info = getattr(chat_stream, "group_info", None)
        user_info = getattr(chat_stream, "user_info", None)
        if not chat_stream or not group_info or not user_info:
            await self.send_text("只能在群聊中查看图鉴")
            return False, "not_group", True
        group_id = str(group_info.group_id)
        if group_id in settings["block_groups"]:
            return False, "blocked_group", True
        user_id = str(user_info.user_id)

        conn = open_connection(settings["db_path"])
        try:
            allowed, limit_msg = self._enforce_command_limit(
                conn, user_id, group_id, "老婆图鉴"
            )
            if not allowed:
                await self.send_text(limit_msg)
                return False, "limit", True
            ensure_group_record(conn, group_id)
            ensure_user_record(conn, user_id, group_id)
            conn.commit()
            total_wives = self._fetch_total_wife_count(conn)
            user_row = fetch_user(conn, user_id, group_id)
            if not user_row:
                await self.send_text("数据不存在，请稍后再试")
                return False, "missing_data", True
            histories = load_histories(user_row.get("wifeHistories"))
            if not histories:
                await self.send_text("还没有收藏任何老婆~")
                return True, "empty", True
            include_ntr = settings.get("include_ntr", False)
            owned_names = self._collect_album_names(histories, include_ntr)
            collage_b64 = await self._build_album_image(owned_names)
            await self.send_text(
                "你的老婆图鉴已出炉~\n"
                f"老婆收集进度：{len(owned_names)}/{total_wives}",
                use_reply_anchor=True,
            )
            if collage_b64:
                await self.send_image(collage_b64, set_reply=False, reply_message=None)
            else:
                await self.send_text(self._format_text_album(histories, include_ntr))
            return True, "ok", True
        finally:
            conn.close()

    def _collect_album_names(self, histories, include_ntr: bool) -> List[str]:
        names: List[str] = []
        for item in histories:
            if not include_ntr and item.get("isNtr"):
                continue
            name = item.get("wifeName")
            if not name:
                continue
            names.append(name)
        return names

    async def _build_album_image(self, names: Sequence[str]) -> Optional[str]:
        if not names or not self._settings.get("image_collage"):
            return None
        loop = asyncio.get_running_loop()
        kwargs = {
            "name_separator": self._settings.get("name_separator", "+"),
        }
        if self._settings.get("color_dir"):
            kwargs["color_dir"] = self._settings["color_dir"]
        if self._settings.get("gray_dir"):
            kwargs["gray_dir"] = self._settings["gray_dir"]
        if self._settings.get("render_dir"):
            kwargs["render_dir"] = self._settings["render_dir"]
        try:
            image_bytes = await loop.run_in_executor(
                None,
                lambda: sprit.generate_mixed_background_image(names, **kwargs),
            )
            return base64.b64encode(image_bytes).decode("utf-8")
        except Exception as exc:
            logger.warning("生成老婆图鉴失败，将退回文字模式: %s", exc)
            return None

    def _format_text_album(self, histories, include_ntr: bool) -> str:
        lines = ["老婆图鉴："]
        for item in histories:
            if not include_ntr and item.get("isNtr"):
                continue
            name = item.get("wifeName", "未知")
            affection = item.get("affection", 0)
            level = item.get("affectionLevel", 0)
            extra = []
            if include_ntr and item.get("ntrGetCount"):
                extra.append(f"牛到手 {item['ntrGetCount']} 次")
            if item.get("exchangeGetCount"):
                extra.append(f"交换 {item['exchangeGetCount']} 次")
            display = f"- {name} | 好感度 {affection} | 等级 {level}"
            if extra:
                display += " | " + "，".join(extra)
            lines.append(display)
        return "\n".join(lines)

    @staticmethod
    def _fetch_total_wife_count(conn) -> int:
        row = conn.execute("SELECT COUNT(1) AS cnt FROM wifeData").fetchone()
        if not row:
            return 0
        return int(row[0] if isinstance(row, tuple) else row["cnt"])
