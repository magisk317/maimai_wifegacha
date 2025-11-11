"""删除老婆（koishi sclp 指令）。"""

from __future__ import annotations

import json
import logging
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

TRIGGER = "删除老婆"

from ..utils import (
    DEFAULT_DB_PATH,
    has_permission,
    load_histories,
    open_connection,
    extract_plain_text,
    strip_command_prefix,
    COMMAND_PREFIX_PATTERN,
)

logger = logging.getLogger(__name__)


class SclpCommand(BaseCommand):
    """删除老婆数据并清理当前用户的记录。"""

    command_name = "maimai_wifegacha_remove_wife"
    command_description = "删除老婆（管理员）"
    command_pattern = rf"^{COMMAND_PREFIX_PATTERN}{TRIGGER}\s+.+"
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
        plugin_cfg = cfg.get("plugin", {})
        self._settings = {
            "db_path": database_cfg.get("path", DEFAULT_DB_PATH),
            "permissions": permissions_cfg,
            "assets_dir": assets_cfg.get("wifegacha_dir", "/home/user/docker/koishi/data/assets/wifegacha"),
            "name_sep": permissions_cfg.get("name_separator", "+"),
            "blocked_groups": {str(g) for g in plugin_cfg.get("block_groups", [])},
        }

    async def execute(self) -> Tuple[bool, Optional[str], bool]:
        self._load_settings()
        settings = self._settings
        chat_stream = getattr(self.message, "chat_stream", None)
        group_info = getattr(chat_stream, "group_info", None)
        user_info = getattr(chat_stream, "user_info", None)
        sender_id = str(getattr(user_info, "user_id", "") or getattr(getattr(self.message, "sender", None), "user_id", ""))
        if not sender_id:
            await self.send_text("无法识别你的身份，无法删除老婆。")
            return False, "no_user", True
        group_id = str(getattr(group_info, "group_id", "")) if group_info else None
        if group_id and group_id in settings["blocked_groups"]:
            return False, "blocked_group", True
        if not has_permission(sender_id, settings["permissions"], "delete"):
            await self.send_text("你没有权限删除老婆。")
            return False, "no_permission", True

        target_name = self._extract_name()
        if not target_name:
            await self.send_text("用法：删除老婆 老婆名（可含来源+分隔符）")
            return False, "bad_args", True

        conn = open_connection(settings["db_path"])
        try:
            allowed, limit_msg = self._enforce_command_limit(
                conn, sender_id, group_id, "删除老婆"
            )
            if not allowed:
                await self.send_text(limit_msg)
                return False, "limit", True
            row = conn.execute("SELECT id, filepath FROM wifeData WHERE name=?", (target_name,)).fetchone()
            if not row:
                await self.send_text("未找到该老婆。")
                return False, "not_found", True
            file_path = Path(row["filepath"]) if row["filepath"] else None
            if file_path and file_path.exists():
                try:
                    file_path.unlink()
                except Exception as exc:  # pragma: no cover
                    logger.warning("删除老婆文件失败: %s", exc)
            conn.execute("DELETE FROM wifeData WHERE id=?", (row["id"],))

            affected_rows = conn.execute(
                "SELECT id, wifeName, wifeHistories FROM wifeUser WHERE wifeName=? OR wifeHistories LIKE ?",
                (target_name, f"%{target_name}%"),
            ).fetchall()
            for user_row in affected_rows:
                histories = load_histories(user_row["wifeHistories"])
                filtered = [item for item in histories if item.get("wifeName") != target_name]
                update_fields = {}
                if filtered != histories:
                    try:
                        update_fields["wifeHistories"] = json.dumps(filtered, ensure_ascii=False)
                    except TypeError:
                        continue
                if user_row.get("wifeName") == target_name:
                    update_fields["wifeName"] = ""
                if update_fields:
                    assignments = ", ".join(f"{k}=?" for k in update_fields)
                    conn.execute(
                        f"UPDATE wifeUser SET {assignments} WHERE id=?",
                        (*update_fields.values(), user_row["id"]),
                    )
            conn.commit()
            await self.send_text(f"老婆已删除：{target_name}")
            return True, "ok", True
        finally:
            conn.close()

    def _extract_name(self) -> Optional[str]:
        text = strip_command_prefix(extract_plain_text(self.message))
        if not text:
            return None
        parts = [p for p in text.replace("\n", " ").split() if p]
        if len(parts) < 2:
            return None
        raw = parts[1]
        sep = self._settings["name_sep"]
        if sep in raw:
            return raw.split(sep, 1)[1]
        return raw
