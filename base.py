"""Plugin-specific base classes for maimai wifegacha commands."""

from __future__ import annotations

import logging
from typing import Any, Optional

try:
    from src.plugin_system import BaseCommand, CommandInfo
except Exception:  # pragma: no cover - allow IDE/type checking without MaiBot runtime
    class BaseCommand:  # type: ignore
        async def send_text(self, *_args, **_kwargs):
            raise NotImplementedError

    class CommandInfo:  # type: ignore
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

from .utils import build_reply_anchor, check_command_limit


class WifeGachaCommand(BaseCommand):
    """Base command that automatically replies to the triggering message."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._reply_anchor_cached: Optional[Any] = None
        self._logger = logging.getLogger("maimai_wifegacha.command")

    def _get_reply_anchor(self):
        if self._reply_anchor_cached is False:
            return None
        if self._reply_anchor_cached is None:
            anchor = build_reply_anchor(getattr(self, "message", None))
            self._reply_anchor_cached = anchor if anchor is not None else False
            msg_info = getattr(getattr(self, "message", None), "message_info", None)
            msg_id = getattr(msg_info, "message_id", None)
            stream_id = getattr(getattr(self.message, "chat_stream", None), "stream_id", None)
            if anchor:
                self._logger.info(
                    "[wifegacha] reply anchor ready msg_id=%s stream_id=%s", msg_id, stream_id
                )
            else:
                self._logger.info(
                    "[wifegacha] reply anchor missing msg_id=%s stream_id=%s", msg_id, stream_id
                )
        return None if self._reply_anchor_cached is False else self._reply_anchor_cached

    async def send_text(
        self,
        content: str,
        set_reply: bool = False,
        reply_message=None,
        storage_message: bool = True,
        **kwargs,
    ) -> bool:
        """Ensure replies quote the original message unless explicitly disabled."""
        use_reply_anchor = kwargs.pop("use_reply_anchor", True)
        anchor = reply_message
        if anchor is None and use_reply_anchor:
            anchor = self._get_reply_anchor()
        if anchor is not None and not set_reply:
            set_reply = True
            self._logger.info(
                "[wifegacha] set_reply=True via base send_text, content_preview=%s",
                content[:30],
            )
        elif use_reply_anchor:
            self._logger.info(
                "[wifegacha] no anchor available, fallback plain send, content_preview=%s",
                content[:30],
            )
        return await super().send_text(
            content,
            set_reply=set_reply,
            reply_message=anchor,
            storage_message=storage_message,
        )

    def _get_limit_settings(self) -> tuple[int, int]:
        cfg = (self.plugin_config or {}).get("limits", {})
        daily = int(cfg.get("daily_limit", 5))
        cooldown = int(cfg.get("cooldown", 60))
        return max(0, daily), max(0, cooldown)

    def _is_privileged(self, user_id: str) -> bool:
        """Return True if user should bypass global limits."""
        cfg = (self.plugin_config or {}).get("permissions", {}) or {}
        uid = str(user_id)
        admin_ids = {str(i) for i in cfg.get("admin_ids", [])}
        if uid in admin_ids:
            return True
        elevated = {str(i) for i in cfg.get("all_operation_ids", [])}
        return uid in elevated

    def _enforce_command_limit(
        self,
        conn,
        user_id: str,
        group_id: Optional[str],
        label: str,
    ):
        if self._is_privileged(user_id):
            return True, ""
        daily, cooldown = self._get_limit_settings()
        group = str(group_id) if group_id is not None else ""
        return check_command_limit(
            conn,
            str(user_id),
            group,
            self.command_name,
            daily,
            cooldown,
            label,
        )
