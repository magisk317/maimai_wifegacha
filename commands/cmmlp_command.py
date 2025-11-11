"""重命名老婆（来自 Koishi cmmlp 指令）。"""

from __future__ import annotations

import time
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

from ..utils import (
    DEFAULT_DB_PATH,
    has_permission,
    open_connection,
    extract_plain_text,
    strip_command_prefix,
    COMMAND_PREFIX_PATTERN,
)


TRIGGER = "重命名"


class CmmlpCommand(BaseCommand):
    """重命名老婆图片与数据库记录。"""

    command_name = "maimai_wifegacha_rename_wife"
    command_description = "重命名老婆（来源+名字）"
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
            await self.send_text("无法识别你的身份，无法执行重命名。")
            return False, "no_user", True
        group_id = str(getattr(group_info, "group_id", "")) if group_info else None
        if group_id and group_id in settings["blocked_groups"]:
            return False, "blocked_group", True
        if not has_permission(sender_id, settings["permissions"], "rename"):
            await self.send_text("你没有权限执行重命名。")
            return False, "no_permission", True

        labels = self._extract_labels()
        if not labels:
            await self.send_text(f"用法：{TRIGGER} 原作+旧名 新原作+新名（使用配置中的分隔符）")
            return False, "bad_args", True
        old_label, new_label = labels
        sep = settings["name_sep"]
        if sep not in old_label or sep not in new_label:
            await self.send_text(f"老婆名称格式错误，请使用“{sep}”分隔来源和名称。")
            return False, "bad_format", True
        if old_label == new_label:
            await self.send_text("新名称与旧名称相同，无需重命名。")
            return False, "same_name", True

        old_from, old_name = self._split_label(old_label, sep)
        new_from, new_name = self._split_label(new_label, sep)
        conn = open_connection(settings["db_path"])
        try:
            allowed, limit_msg = self._enforce_command_limit(
                conn, sender_id, group_id, "重命名老婆"
            )
            if not allowed:
                await self.send_text(limit_msg)
                return False, "limit", True
            row = conn.execute("SELECT id, filepath FROM wifeData WHERE name=?", (old_name,)).fetchone()
            if not row:
                await self.send_text("未找到该老婆，请确认名称是否正确。")
                return False, "not_found", True
            old_path = Path(row["filepath"]) if row["filepath"] else None
            suffix = old_path.suffix if old_path and old_path.suffix else ".png"
            assets_dir = Path(settings["assets_dir"])
            assets_dir.mkdir(parents=True, exist_ok=True)
            new_filename = f"{new_label}{suffix}"
            new_path = assets_dir / new_filename
            if new_path.exists() and (not old_path or new_path != old_path):
                await self.send_text("目标文件已存在，请选择不同的名称。")
                return False, "file_exists", True
            if old_path and old_path.exists():
                old_path.rename(new_path)
            else:
                # 文件缺失时直接使用新文件名占位
                new_path.touch()
            conn.execute(
                "UPDATE wifeData SET name=?, comeFrom=?, filepath=?, updatedAt=? WHERE id=?",
                (new_name, new_from, str(new_path), int(time.time() * 1000), row["id"]),
            )
            conn.commit()
            await self.send_text(f"重命名成功：{old_name} → {new_name}")
            return True, "ok", True
        finally:
            conn.close()

    def _extract_labels(self) -> Optional[Tuple[str, str]]:
        text = strip_command_prefix(extract_plain_text(self.message)).replace("\n", " ").strip()
        if not text:
            return None
        parts = [p for p in text.split() if p]
        if len(parts) < 3:
            return None
        return parts[1], parts[2]

    @staticmethod
    def _split_label(label: str, sep: str) -> Tuple[str, str]:
        parts = label.split(sep, 1)
        if len(parts) == 1:
            return "", parts[0]
        return parts[0], parts[1]
