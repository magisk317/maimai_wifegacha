"""同步老婆数据（koishi gxlpsj 指令）。"""

from __future__ import annotations

from pathlib import Path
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

from ..utils import DEFAULT_DB_PATH, open_connection, up_wife_data, COMMAND_PREFIX_PATTERN


TRIGGER = "更新老婆数据"


class GxlpsjCommand(BaseCommand):
    """扫描资源目录并同步到 wifeData 表。"""

    command_name = "maimai_wifegacha_sync_wife_data"
    command_description = "同步老婆数据（管理员）"
    command_pattern = rf"^{COMMAND_PREFIX_PATTERN}{TRIGGER}$"
    intercept_message = True

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._settings = None

    def _load_settings(self) -> None:
        if self._settings:
            return
        cfg = self.plugin_config or {}
        database_cfg = cfg.get("database", {})
        permissions_cfg = cfg.get("permissions", {})
        assets_cfg = cfg.get("assets", {})
        self._settings = {
            "db_path": database_cfg.get("path", DEFAULT_DB_PATH),
            "assets_dir": assets_cfg.get("wifegacha_dir", "/home/user/docker/koishi/data/assets/wifegacha"),
            "resized_dir": assets_cfg.get("resized_dir"),
            "render_mix_dir": assets_cfg.get("render_mix_dir"),
            "name_sep": permissions_cfg.get("name_separator", "+"),
            "admin_ids": {str(uid) for uid in permissions_cfg.get("admin_ids", [])},
            "all_operation_ids": {str(uid) for uid in permissions_cfg.get("all_operation_ids", [])},
        }
        render_mix_dir = self._settings.get("render_mix_dir")
        if render_mix_dir:
            Path(render_mix_dir).mkdir(parents=True, exist_ok=True)

    async def execute(self) -> Tuple[bool, Optional[str], bool]:
        self._load_settings()
        settings = self._settings
        chat_stream = getattr(self.message, "chat_stream", None)
        user_info = getattr(chat_stream, "user_info", None)
        group_info = getattr(chat_stream, "group_info", None)
        group_id = str(getattr(group_info, "group_id", "") or "")
        sender_id = str(getattr(user_info, "user_id", "") or getattr(getattr(self.message, "sender", None), "user_id", ""))
        if not sender_id:
            await self.send_text("无法识别你的身份，无法同步数据。")
            return False, "no_user", True
        if sender_id not in settings["admin_ids"] and sender_id not in settings["all_operation_ids"]:
            await self.send_text("只有管理员可以执行该命令。")
            return False, "no_permission", True

        conn = open_connection(settings["db_path"])
        try:
            allowed, limit_msg = self._enforce_command_limit(
                conn, sender_id, group_id, "同步老婆数据"
            )
            if not allowed:
                await self.send_text(limit_msg)
                return False, "limit", True
            up_wife_data(
                conn,
                settings["assets_dir"],
                settings["name_sep"],
                resized_dir=settings.get("resized_dir"),
            )
            await self.send_text("老婆数据同步完成。")
            return True, "ok", True
        finally:
            conn.close()
