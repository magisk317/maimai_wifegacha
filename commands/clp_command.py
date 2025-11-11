"""抽老婆指令（koishi wifegacha -> MaiMai）。"""

from __future__ import annotations

import base64
import logging
import random
import time
from pathlib import Path
from typing import Optional, Tuple

try:
    from src.plugin_system import BaseCommand, CommandInfo
    from src.common.data_models.message_data_model import ReplyContentType
except Exception:
    class BaseCommand:  # type: ignore
        async def send_text(self, *_args, **_kwargs):
            raise NotImplementedError

    class CommandInfo:  # type: ignore
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

    class ReplyContentType:  # type: ignore
        TEXT = "text"
        IMAGE = "image"

from ..base import WifeGachaCommand

BaseCommand = WifeGachaCommand

from ..utils import (
    DEFAULT_DB_PATH,
    ensure_group_record,
    ensure_user_record,
    ensure_wife_group_entry,
    fetch_group,
    fetch_user,
    fetch_wife,
    increment_group_stat,
    open_connection,
    save_user_histories,
    update_wife_group_stat,
    ensure_history_entry,
    load_histories,
    COMMAND_PREFIX_PATTERN,
    resolve_wife_image,
)


TRIGGER = "抽老婆"
logger = logging.getLogger("maimai_wifegacha.clp")


class ClpCommand(BaseCommand):
    """抽老婆（抽一个老婆）。"""

    command_name = "maimai_wifegacha_draw"
    command_description = "抽一个老婆"
    command_pattern = rf"^{COMMAND_PREFIX_PATTERN}?\s*{TRIGGER}\s*$"
    intercept_message = True

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._settings = None

    def _load_settings(self) -> None:
        if self._settings:
            return
        cfg = self.plugin_config or {}
        draw_cfg = cfg.get("draw", {})
        db_cfg = cfg.get("database", {})
        assets_cfg = cfg.get("assets", {})
        image_sources = draw_cfg.get("image_sources") or ["render_mix", "resized", "wifegacha"]
        cleaned_sources = [src for src in image_sources if src in {"render_mix", "resized", "wifegacha"}]
        if not cleaned_sources:
            cleaned_sources = ["render_mix", "resized", "wifegacha"]
        self._settings = {
            "enabled": draw_cfg.get("enabled", True),
            "block_groups": {str(g) for g in draw_cfg.get("block_groups", [])},
            "db_path": db_cfg.get("path", DEFAULT_DB_PATH),
            "image_reply": draw_cfg.get("image_reply", True),
            "image_sources": cleaned_sources,
            "asset_paths": {
                "render_mix": assets_cfg.get("render_mix_dir"),
                "resized": assets_cfg.get("resized_dir"),
                "wifegacha": assets_cfg.get("wifegacha_dir"),
            },
        }

    async def execute(self) -> Tuple[bool, Optional[str], bool]:
        self._load_settings()
        settings = self._settings
        if not settings["enabled"]:
            return False, "draw_disabled", True
        chat_stream = getattr(self.message, "chat_stream", None)
        group_info = getattr(chat_stream, "group_info", None)
        user_info = getattr(chat_stream, "user_info", None)
        if not chat_stream or not group_info or not user_info:
            await self.send_text("只能在群里抽老婆呀~")
            return False, "not_group", True
        group_id = str(group_info.group_id)
        if group_id in settings["block_groups"]:
            return False, "blocked_group", True
        user_id = str(user_info.user_id)

        conn = open_connection(settings["db_path"])
        try:
            allowed, limit_msg = self._enforce_command_limit(
                conn, user_id, group_id, "抽老婆"
            )
            if not allowed:
                await self.send_text(limit_msg)
                return False, "limit", True
            ensure_group_record(conn, group_id)
            ensure_user_record(conn, user_id, group_id)
            conn.commit()

            wife_row = self._draw_random_wife(conn)
            if not wife_row:
                await self.send_text("老婆池为空，请先导入数据")
                return False, "no_wife_pool", True

            wife_name = wife_row["name"]
            come_from = wife_row.get("comeFrom") or ""

            user_row = fetch_user(conn, user_id, group_id)
            group_row = fetch_group(conn, group_id)
            if not user_row or not group_row:
                await self.send_text("数据不存在，请稍后再试")
                return False, "missing_data", True

            histories = load_histories(user_row.get("wifeHistories"))
            history_entry = ensure_history_entry(histories, wife_name)
            prev_draw_ts = history_entry.get("lastDrawTs")
            prev_count = history_entry.get("getNum", 0)
            current_draw_ts = int(time.time())
            history_entry["getNum"] = prev_count + 1
            history_entry["isNtr"] = False
            history_entry["lastDrawTs"] = current_draw_ts

            conn.execute(
                "UPDATE wifeUser SET wifeName=?, drawCount=COALESCE(drawCount,0)+1 WHERE userId=? AND groupId=?",
                (wife_name, user_id, group_id),
            )
            save_user_histories(conn, user_id, group_id, histories, int(time.time() * 1000))
            increment_group_stat(conn, group_id, "drawCount", 1)
            update_wife_group_stat(conn, wife_row, group_id, "drawCount", 1)
            conn.commit()

            if prev_count >= 1:
                reply = f"重复了。\n你今天抽到的老婆是: {wife_name}"
                if prev_draw_ts:
                    reply += f"\n上次抽到时间：{self._format_timestamp(prev_draw_ts)}"
            else:
                reply = f"出新了！\n你今天抽到的老婆是: {wife_name}"
            if come_from:
                reply += f"\n来自《{come_from}》"
            anchor = self._get_reply_anchor()
            image_payload = None
            if self._settings.get("image_reply"):
                image_payload = await self._prepare_wife_image(wife_name, come_from)
            await self.send_text(
                reply,
                reply_message=anchor,
                set_reply=bool(anchor),
                use_reply_anchor=False,
            )
            if image_payload:
                await self.send_image(
                    image_payload,
                    set_reply=False,
                    reply_message=None,
                    storage_message=True,
                )
            return True, "ok", True
        finally:
            conn.close()

    @staticmethod
    def _format_timestamp(ts: int) -> str:
        try:
            return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(int(ts)))
        except Exception:
            return str(ts)

    @staticmethod
    def _draw_random_wife(conn):
        cur = conn.execute("SELECT id, name, comeFrom, groupData FROM wifeData ORDER BY RANDOM() LIMIT 1")
        row = cur.fetchone()
        return dict(row) if row else None

    async def _prepare_wife_image(self, wife_name: str, come_from: str) -> Optional[str]:
        image_path = self._find_image_path(wife_name, come_from)
        if not image_path:
            logger.debug("[clp] no image for %s (%s)", wife_name, come_from)
            return None
        try:
            image_bytes = Path(image_path).read_bytes()
            image_base64 = base64.b64encode(image_bytes).decode("utf-8")
            logger.debug(
                "[clp] prepared image len=%s preview=%s path=%s",
                len(image_base64),
                image_base64[:40],
                image_path,
            )
            return image_base64
        except Exception as exc:
            logger.warning("[clp] send image failed for %s err=%s", wife_name, exc)
            return None

    def _find_image_path(self, wife_name: str, come_from: Optional[str]) -> Optional[str]:
        asset_paths = self._settings.get("asset_paths", {})
        candidates = []
        if come_from:
            candidates.append(f"{come_from}+{wife_name}")
            candidates.append(f"{wife_name}+{come_from}")
        candidates.append(wife_name)
        ordered_names = []
        seen = set()
        for item in candidates:
            if item and item not in seen:
                seen.add(item)
                ordered_names.append(item)
        for source in self._settings.get("image_sources", []):
            root = asset_paths.get(source)
            if not root:
                continue
            for candidate in ordered_names:
                path = resolve_wife_image(candidate, root)
                if path:
                    logger.debug("[clp] image hit %s -> %s", candidate, path)
                    return str(path)
        logger.debug("[clp] image miss for %s candidates=%s", wife_name, ordered_names)
        return None
