"""添加老婆（koishi tjlp 指令）。"""

from __future__ import annotations

import html
import json
import logging
import re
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

TRIGGER = "添加老婆"

from ..utils import (
    DEFAULT_DB_PATH,
    has_permission,
    open_connection,
    extract_plain_text,
    strip_command_prefix,
    COMMAND_PREFIX_PATTERN,
)

logger = logging.getLogger(__name__)


MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5MB 安全上限


class TjlpCommand(BaseCommand):
    """向老婆池新增老婆（来源+名称+图片）。"""

    command_name = "maimai_wifegacha_add_wife"
    command_description = "添加老婆（管理员）"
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
            await self.send_text("无法识别你的身份，无法添加老婆。")
            return False, "no_user", True
        group_id = str(getattr(group_info, "group_id", "")) if group_info else None
        if group_id and group_id in settings["blocked_groups"]:
            return False, "blocked_group", True
        if not has_permission(sender_id, settings["permissions"], "upload"):
            await self.send_text("你没有权限添加老婆。")
            return False, "no_permission", True

        parsed = self._parse_args()
        if not parsed:
            await self.send_text("用法：添加老婆 原作+角色 图片URL/CQ码")
            return False, "bad_args", True
        label, image_payload = parsed
        sep = settings["name_sep"]
        if sep not in label:
            await self.send_text(f"老婆名称格式错误，请使用“{sep}”分隔来源和名称。")
            return False, "bad_format", True
        come_from, wife_name = label.split(sep, 1)
        image_url = self._extract_image_url(image_payload)
        if not image_url:
            await self.send_text("未检测到图片 URL，请附上图片链接或 CQ:image。")
            return False, "no_image", True

        data = await self._download_image(image_url)
        if not data:
            await self.send_text("图片下载失败，请稍后再试。")
            return False, "download_failed", True

        assets_dir = Path(settings["assets_dir"])
        assets_dir.mkdir(parents=True, exist_ok=True)
        suffix = ".png"
        file_path = assets_dir / f"{label}{suffix}"
        if file_path.exists():
            await self.send_text("该文件已存在，请检查是否重复添加。")
            return False, "file_exists", True
        file_path.write_bytes(data)

        conn = open_connection(settings["db_path"])
        try:
            allowed, limit_msg = self._enforce_command_limit(
                conn, sender_id, group_id, "添加老婆"
            )
            if not allowed:
                await self.send_text(limit_msg)
                return False, "limit", True
            exists = conn.execute("SELECT id FROM wifeData WHERE name=?", (wife_name,)).fetchone()
            if exists:
                await self.send_text("该老婆已存在，如需更新请使用“更新老婆”。")
                return False, "duplicate", True
            conn.execute(
                """
                INSERT INTO wifeData (name, comeFrom, filepath, createdAt, updatedAt, groupData)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    wife_name,
                    come_from,
                    str(file_path),
                    int(time.time() * 1000),
                    int(time.time() * 1000),
                    json.dumps([], ensure_ascii=False),
                ),
            )
            conn.commit()
            await self.send_text(f"老婆添加成功：{wife_name}")
            return True, "ok", True
        finally:
            conn.close()

    def _parse_args(self) -> Optional[Tuple[str, str]]:
        text = strip_command_prefix(extract_plain_text(self.message)).replace("\n", " ").strip()
        if not text:
            return None
        parts = [p for p in text.split() if p]
        if len(parts) < 3:
            return None
        label = parts[1]
        image_part = " ".join(parts[2:])
        return label, image_part

    @staticmethod
    def _extract_image_url(blob: str) -> Optional[str]:
        if not blob:
            return None
        cq_match = re.search(r"url=([^,\]]+)", blob)
        if cq_match:
            return html.unescape(cq_match.group(1))
        img_tag = re.search(r'<img\s+src="([^"]+)"', blob)
        if img_tag:
            return html.unescape(img_tag.group(1))
        url_match = re.search(r"(https?://[^\s\]]+)", blob)
        if url_match:
            return url_match.group(1).strip()
        return None

    async def _download_image(self, url: str) -> Optional[bytes]:
        try:
            import httpx  # type: ignore
        except Exception as exc:  # pragma: no cover - dependency missing
            logger.warning("未安装 httpx，无法下载图片: %s", exc)
            return None
        try:
            async with httpx.AsyncClient(timeout=20) as client:
                resp = await client.get(url)
                content_length = resp.headers.get("Content-Length")
                if content_length and int(content_length) > MAX_IMAGE_BYTES:
                    await self.send_text("图片过大，请压缩后再上传。")
                    return None
                resp.raise_for_status()
                if len(resp.content) > MAX_IMAGE_BYTES:
                    await self.send_text("图片过大，请压缩后再上传。")
                    return None
                return resp.content
        except Exception as exc:  # pragma: no cover - 网络异常
            logger.warning("下载老婆图片失败 url=%s err=%s", url, exc)
            return None
