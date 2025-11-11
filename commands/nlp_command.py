"""牛老婆（koishi nlp 指令）。"""

from __future__ import annotations

import json
import random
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

TRIGGER = "牛老婆"

from ..utils import (
    DEFAULT_DB_PATH,
    camel_case,
    create_group_wife_data,
    create_interaction,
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
    extract_plain_text,
    extract_first_id_from_mentions,
    strip_command_prefix,
    COMMAND_PREFIX_PATTERN,
)


class NlpCommand(BaseCommand):
    """尝试牛走目标群友的老婆。"""

    command_name = "maimai_wifegacha_ntr"
    command_description = "牛老婆（有成功率与次数限制）"
    command_pattern = rf"^{COMMAND_PREFIX_PATTERN}{TRIGGER}\s+.*$"
    intercept_message = True

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._settings = None

    def _load_settings(self) -> None:
        if self._settings:
            return
        cfg = self.plugin_config or {}
        ntr_cfg = cfg.get("ntr", {})
        self._settings = {
            "db_path": cfg.get("database", {}).get("path", DEFAULT_DB_PATH),
            "plugin_block_groups": {str(g) for g in cfg.get("plugin", {}).get("block_groups", [])},
            "enabled": ntr_cfg.get("enabled", True),
            "block_groups": {str(g) for g in ntr_cfg.get("block_groups", [])},
            "max_attempts": int(ntr_cfg.get("max_attempts", 5)),
            "probability_mode": ntr_cfg.get("probability_mode", "direct"),
            "direct_probability": int(ntr_cfg.get("direct_probability", 50)),
        }

    async def execute(self) -> Tuple[bool, Optional[str], bool]:
        self._load_settings()
        settings = self._settings
        chat_stream = getattr(self.message, "chat_stream", None)
        group_info = getattr(chat_stream, "group_info", None)
        user_info = getattr(chat_stream, "user_info", None)
        if not chat_stream or not group_info or not user_info:
            await self.send_text("请在群聊中使用“牛老婆”。")
            return False, "not_group", True
        group_id = str(group_info.group_id)
        user_id = str(user_info.user_id)
        if group_id in settings["plugin_block_groups"]:
            return False, "blocked_group", True
        if not settings["enabled"] or group_id in settings["block_groups"]:
            await self.send_text("本群未开启牛老婆功能。")
            return False, "disabled", True

        target_id = self._extract_target_id()
        if not target_id:
            await self.send_text("请@要牛的群友。")
            return False, "no_target", True
        if target_id == user_id:
            await self.send_text("自己牛自己？不行的。")
            return False, "self_target", True

        conn = open_connection(settings["db_path"])
        try:
            allowed, limit_msg = self._enforce_command_limit(
                conn, user_id, group_id, "牛老婆"
            )
            if not allowed:
                await self.send_text(limit_msg)
                return False, "limit", True
            ensure_group_record(conn, group_id)
            ensure_user_record(conn, user_id, group_id)
            ensure_user_record(conn, target_id, group_id)
            create_interaction(conn, user_id, target_id, group_id)
            conn.commit()
            user_row = fetch_user(conn, user_id, group_id)
            target_row = fetch_user(conn, target_id, group_id)
            if not user_row or not target_row:
                await self.send_text("数据载入失败，请稍候再试。")
                return False, "missing_user", True
            now_ms = int(time.time() * 1000)
            if not is_same_day(user_row.get("operationDate"), now_ms):
                conn.execute(
                    """
                    UPDATE wifeUser SET operationDate=?, ntrCount=0, divorceCount=0, wifeName=''
                    WHERE userId=? AND groupId=?
                    """,
                    (now_ms, user_id, group_id),
                )
                user_row["ntrCount"] = 0
                user_row["wifeName"] = ""
            if user_row.get("ntrCount", 0) >= settings["max_attempts"]:
                await self.send_text("你已经没有机会了。")
                return False, "no_attempt", True
            target_wife = target_row.get("wifeName")
            if not target_wife:
                await self.send_text("对方还没有老婆。")
                return False, "target_no_wife", True
            wife_row = fetch_wife(conn, target_wife)
            if not wife_row:
                await self.send_text("未找到该老婆的数据。")
                return False, "missing_wife", True
            create_group_wife_data(conn, target_wife, group_id)
            update_wife_group_stat(conn, wife_row, group_id, "ntrCount", 1)

            my_histories = load_histories(user_row.get("wifeHistories"))
            target_histories = load_histories(target_row.get("wifeHistories"))
            lp_num = len(my_histories)
            target_wife_num = len(target_histories)
            target_entry = next((item for item in target_histories if item.get("wifeName") == target_wife), None)
            target_affection_level = target_entry.get("affectionLevel", 0) if target_entry else 0
            target_affection = target_entry.get("affection", 0) if target_entry else 0
            my_entry = next((item for item in my_histories if item.get("wifeName") == target_wife), None)
            my_affection = my_entry.get("affection", 0) if my_entry else 0

            probability = self._compute_probability(
                settings,
                lp_num,
                user_row.get("ntrSuccessCount", 0),
                target_wife_num,
                target_affection_level,
                my_affection,
                target_affection,
            )
            roll = random.randint(0, 99)

            self._bump_user_stats(conn, user_row, target_row, group_id, user_id, target_id)
            success = roll < probability
            if success:
                self._apply_success(conn, group_id, user_id, target_id, target_wife, my_histories, user_row, target_row)
                await self.send_text(
                    f"你的阴谋得逞了！{target_id} 的老婆（{target_wife}）现在是你的了🥵\n当前成功率：{probability}%"
                )
            else:
                remaining = max(0, settings["max_attempts"] - (user_row.get("ntrCount", 0) + 1))
                await self.send_text(
                    f"阴谋失败了，黄毛被干掉了！你还有 {remaining} 次机会。\n当前成功率：{probability}%"
                )
            conn.commit()
            return True, "ok", True
        finally:
            conn.close()

    def _bump_user_stats(self, conn, user_row, target_row, group_id, user_id, target_id) -> None:
        conn.execute(
            """
            UPDATE wifeUser SET
                ntrCount=COALESCE(ntrCount,0)+1,
                ntrTotalCount=COALESCE(ntrTotalCount,0)+1,
                interactionWithOtherUser=?
            WHERE userId=? AND groupId=?
            """,
            (
                self._update_interactions(user_row, target_id, group_id, "ntrCount"),
                user_id,
                group_id,
            ),
        )
        target_payload = self._update_interactions(target_row, user_id, group_id, "ntrCount")
        conn.execute(
            """
            UPDATE wifeUser SET targetNtrCount=COALESCE(targetNtrCount,0)+1,
                interactionWithOtherUser=?
            WHERE userId=? AND groupId=?
            """,
            (target_payload, target_id, group_id),
        )
        increment_group_stat(conn, group_id, "ntrTotalCount", 1)

    def _apply_success(
        self,
        conn,
        group_id: str,
        user_id: str,
        target_id: str,
        wife_name: str,
        my_histories: list,
        user_row: Dict[str, Any],
        target_row: Dict[str, Any],
    ) -> None:
        entry = ensure_history_entry(my_histories, wife_name)
        entry["isNtr"] = True
        entry["ntrGetCount"] = entry.get("ntrGetCount", 0) + 1
        conn.execute(
            """
            UPDATE wifeUser
            SET wifeHistories=?, wifeName=?, ntrSuccessCount=COALESCE(ntrSuccessCount,0)+1,
                interactionWithOtherUser=?
            WHERE userId=? AND groupId=?
            """,
            (
                json.dumps(my_histories, ensure_ascii=False),
                wife_name,
                self._update_interactions(user_row, target_id, group_id, "ntrSuccessCount"),
                user_id,
                group_id,
            ),
        )
        target_success_payload = self._update_interactions(target_row, user_id, group_id, "ntrSuccessCount")
        conn.execute(
            """
            UPDATE wifeUser
            SET wifeName='',
                targetNtrSuccessCount=COALESCE(targetNtrSuccessCount,0)+1,
                ntrCount=CASE WHEN COALESCE(ntrCount,0)>0 THEN ntrCount-1 ELSE 0 END,
                interactionWithOtherUser=?
            WHERE userId=? AND groupId=?
            """,
            (target_success_payload, target_id, group_id),
        )
        increment_group_stat(conn, group_id, "ntrSuccessCount", 1)
        wife_row = fetch_wife(conn, wife_name)
        if wife_row:
            update_wife_group_stat(conn, wife_row, group_id, "ntrFailCount", 1)

    def _compute_probability(
        self,
        settings,
        lp_num: int,
        ntr_success_count: int,
        target_wife_num: int,
        target_affection_level: int,
        affection: int,
        target_affection: int,
    ) -> int:
        if settings["probability_mode"] == "direct":
            value = settings["direct_probability"] - target_affection_level * 10
            return max(0, min(100, value))
        rate = camel_case(
            lp_num,
            ntr_success_count,
            target_wife_num,
            target_affection_level,
            0,
            affection,
            target_affection,
        )
        return int(max(0, min(100, rate)))

    def _extract_target_id(self) -> Optional[str]:
        text = strip_command_prefix(extract_plain_text(self.message))
        return extract_first_id_from_mentions(text)

    def _update_interactions(self, user_row: Dict[str, Any], target_id: str, group_id: str, field: str) -> str:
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
                    "ntrCount": 1 if field == "ntrCount" else 0,
                    "ntrSuccessCount": 1 if field == "ntrSuccessCount" else 0,
                    "exchangeCount": 0,
                }
            )
        json_data = json.dumps(interactions, ensure_ascii=False)
        user_row["interactionWithOtherUser"] = json_data
        return json_data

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
