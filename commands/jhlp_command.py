"""交换老婆（koishi jhlp 指令）。"""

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

from ..utils import (
    DEFAULT_DB_PATH,
    create_interaction,
    ensure_group_record,
    ensure_history_entry,
    ensure_user_record,
    load_histories,
    open_connection,
    increment_group_stat,
    extract_plain_text,
    extract_first_id_from_mentions,
    strip_command_prefix,
    COMMAND_PREFIX_PATTERN,
    cleanup_exchange_store,
    set_exchange_request,
    pop_exchange_request,
)

DEFAULT_REQUEST_TTL = 30  # seconds


TRIGGER = "交换老婆"


class JhlpCommand(BaseCommand):
    """发起/响应交换老婆请求。"""

    command_name = "maimai_wifegacha_exchange_wife"
    command_description = "发起或响应交换老婆"
    command_pattern = rf"^{COMMAND_PREFIX_PATTERN}{TRIGGER}(?:\s+.*)?$"
    intercept_message = True

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._settings = None

    def _load_settings(self) -> None:
        if self._settings:
            return
        cfg = self.plugin_config or {}
        self._settings = {
            "db_path": cfg.get("database", {}).get("path", DEFAULT_DB_PATH),
            "plugin_block_groups": {str(g) for g in cfg.get("plugin", {}).get("block_groups", [])},
            "enabled": cfg.get("exchange", {}).get("enabled", True),
            "block_groups": {str(g) for g in cfg.get("exchange", {}).get("block_groups", [])},
            "request_ttl": max(5, int(cfg.get("exchange", {}).get("request_ttl", DEFAULT_REQUEST_TTL))),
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
        if not settings["enabled"]:
            await self.send_text("交换老婆功能未开启。")
            return False, "disabled", True
        if group_id in settings["block_groups"]:
            await self.send_text("本群已禁用交换老婆功能。")
            return False, "exchange_blocked", True

        action, target_id = self._parse_args(user_id)
        if not target_id:
            await self.send_text("请@要交换的群友。")
            return False, "no_target", True
        if target_id == user_id:
            await self.send_text("不能和自己交换老婆。")
            return False, "same_user", True

        self._cleanup_requests()
        conn = open_connection(settings["db_path"])
        try:
            allowed, limit_msg = self._enforce_command_limit(
                conn, user_id, group_id, "交换老婆"
            )
            if not allowed:
                await self.send_text(limit_msg)
                return False, "limit", True
            ensure_group_record(conn, group_id)
            ensure_user_record(conn, user_id, group_id)
            ensure_user_record(conn, target_id, group_id)
            create_interaction(conn, user_id, target_id, group_id)
            conn.commit()

            if action == "request":
                await self._handle_request(conn, group_id, user_id, target_id)
            elif action == "accept":
                await self._handle_response(conn, group_id, user_id, target_id, accept=True)
            else:
                await self._handle_response(conn, group_id, user_id, target_id, accept=False)
            return True, "ok", True
        finally:
            conn.close()

    async def _handle_request(self, conn, group_id: str, requester_id: str, target_id: str) -> None:
        user_row = self._fetch_user(conn, requester_id, group_id)
        target_row = self._fetch_user(conn, target_id, group_id)
        if not user_row.get("wifeName"):
            await self.send_text("你还没有老婆，不能发起交换。")
            return
        if not target_row.get("wifeName"):
            await self.send_text("对方还没有老婆。")
            return
        ttl = self._settings["request_ttl"]
        set_exchange_request(group_id, target_id, requester_id, ttl)
        await self.send_text(
            f"已向 {target_id} 发起交换请求，请让对方在{ttl}秒内输入“{TRIGGER} 同意 @{requester_id}”或“{TRIGGER} 拒绝 @{requester_id}”。"
        )

    async def _handle_response(self, conn, group_id: str, responder_id: str, mention_id: str, accept: bool) -> None:
        request = pop_exchange_request(group_id, responder_id)
        if not request:
            await self.send_text("未找到对应的交换请求或请求已失效。")
            return
        expires_at = request.get("expires", 0)
        requester = request.get("requester")
        if requester != mention_id or expires_at < time.time():
            remaining = max(0, int(expires_at - time.time()))
            if remaining > 0 and requester:
                set_exchange_request(group_id, responder_id, requester, remaining)
            await self.send_text("未找到对应的交换请求或请求已失效。")
            return
        if not accept:
            await self.send_text("你已拒绝此次交换请求。")
            return

        user_row = self._fetch_user(conn, mention_id, group_id)
        target_row = self._fetch_user(conn, responder_id, group_id)
        if not user_row.get("wifeName") or not target_row.get("wifeName"):
            await self.send_text("其中一方没有老婆，无法完成交换。")
            return

        self._exchange_wives(conn, group_id, mention_id, responder_id, user_row, target_row)
        conn.commit()
        await self.send_text("交换成功！祝你们幸福～")

    def _exchange_wives(
        self,
        conn,
        group_id: str,
        requester_id: str,
        target_id: str,
        requester_row: Dict[str, Any],
        target_row: Dict[str, Any],
    ) -> None:
        requester_histories = load_histories(requester_row.get("wifeHistories"))
        target_histories = load_histories(target_row.get("wifeHistories"))
        target_wife = target_row.get("wifeName", "")
        requester_wife = requester_row.get("wifeName", "")

        req_entry = ensure_history_entry(requester_histories, target_wife)
        req_entry["getNum"] = req_entry.get("getNum", 0) + 1
        req_entry["isNtr"] = False
        req_entry["exchangeGetCount"] = req_entry.get("exchangeGetCount", 0) + 1

        tgt_entry = ensure_history_entry(target_histories, requester_wife)
        tgt_entry["getNum"] = tgt_entry.get("getNum", 0) + 1
        tgt_entry["isNtr"] = False
        tgt_entry["exchangeGetCount"] = tgt_entry.get("exchangeGetCount", 0) + 1

        conn.execute(
            """
            UPDATE wifeUser
            SET wifeHistories=?, wifeName=?, exchangeCount=COALESCE(exchangeCount,0)+1,
                interactionWithOtherUser=?
            WHERE userId=? AND groupId=?
            """,
            (
                json.dumps(requester_histories, ensure_ascii=False),
                target_wife,
                self._bump_interaction(requester_row, target_id, group_id, "exchangeCount"),
                requester_id,
                group_id,
            ),
        )
        conn.execute(
            """
            UPDATE wifeUser
            SET wifeHistories=?, wifeName=?, exchangeCount=COALESCE(exchangeCount,0)+1,
                interactionWithOtherUser=?
            WHERE userId=? AND groupId=?
            """,
            (
                json.dumps(target_histories, ensure_ascii=False),
                requester_wife,
                self._bump_interaction(target_row, requester_id, group_id, "exchangeCount"),
                target_id,
                group_id,
            ),
        )
        increment_group_stat(conn, group_id, "exchangeCount", 1)

    def _bump_interaction(self, user_row: Dict[str, Any], target_id: str, group_id: str, field: str) -> str:
        interactions = self._load_list(user_row.get("interactionWithOtherUser"))
        for item in interactions:
            if item.get("otherUserId") == target_id and str(item.get("groupId")) == str(group_id):
                item[field] = item.get(field, 0) + 1
                break
        else:
            interactions.append(
                {
                    "otherUserId": target_id,
                    "groupId": group_id,
                    "ntrCount": 0,
                    "ntrSuccessCount": 0,
                    "exchangeCount": 1 if field == "exchangeCount" else 0,
                }
            )
        return json.dumps(interactions, ensure_ascii=False)

    def _fetch_user(self, conn, user_id: str, group_id: str) -> Dict[str, Any]:
        row = conn.execute(
            "SELECT * FROM wifeUser WHERE userId=? AND groupId=?",
            (user_id, group_id),
        ).fetchone()
        return dict(row) if row else {}

    def _parse_args(self, user_id: str) -> Tuple[str, Optional[str]]:
        text = strip_command_prefix(extract_plain_text(self.message))
        cleaned = text.replace("\n", " ")
        parts = [p for p in cleaned.split() if p]
        if len(parts) < 2:
            return "request", None
        action = "request"
        idx = 1
        if parts[1] in {"同意", "拒绝"}:
            action = "accept" if parts[1] == "同意" else "reject"
            idx = 2
        target_segment = " ".join(parts[idx:]) if idx < len(parts) else ""
        target_id = self._extract_target_id(target_segment)
        if action == "request" and not target_id:
            target_id = self._extract_target_id(" ".join(parts[1:]))
        return action, target_id

    @staticmethod
    def _extract_target_id(text: str) -> Optional[str]:
        return extract_first_id_from_mentions(text)

    def _cleanup_requests(self) -> None:
        cleanup_exchange_store()

    @staticmethod
    def _load_list(raw: Any) -> list:
        if not raw:
            return []
        if isinstance(raw, list):
            return raw
        try:
            data = json.loads(raw)
            return data if isinstance(data, list) else []
        except Exception:
            return []
