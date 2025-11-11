"""用户档案（koishi yhda 指令）。"""

from __future__ import annotations

import json
import re
import time
from typing import Any, Dict, List, Optional, Tuple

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

TRIGGER = "用户档案"

from ..utils import (
    DEFAULT_DB_PATH,
    ensure_group_record,
    ensure_user_record,
    fetch_group,
    fetch_user,
    open_connection,
    extract_plain_text,
    strip_command_prefix,
    COMMAND_PREFIX_PATTERN,
)


class YhdaCommand(BaseCommand):
    """查看个人或目标用户档案。"""

    command_name = "maimai_wifegacha_user_archive"
    command_description = "查看用户档案（含群统计）"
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
            "archives_cooldown": int(cfg.get("archives", {}).get("cooldown", 10)),
            "plugin_block_groups": {str(g) for g in cfg.get("plugin", {}).get("block_groups", [])},
            "ntr": {
                "enabled": cfg.get("ntr", {}).get("enabled", True),
                "block_groups": {str(g) for g in cfg.get("ntr", {}).get("block_groups", [])},
            },
            "divorce": {
                "enabled": cfg.get("divorce", {}).get("enabled", True),
                "block_groups": {str(g) for g in cfg.get("divorce", {}).get("block_groups", [])},
            },
            "affection": {
                "enabled": cfg.get("affection", {}).get("enabled", True),
                "block_groups": {str(g) for g in cfg.get("affection", {}).get("block_groups", [])},
            },
        }

    async def execute(self) -> Tuple[bool, Optional[str], bool]:
        self._load_settings()
        settings = self._settings
        chat_stream = getattr(self.message, "chat_stream", None)
        group_info = getattr(chat_stream, "group_info", None)
        user_info = getattr(chat_stream, "user_info", None)
        if not chat_stream or not group_info or not user_info:
            await self.send_text("请在群聊中使用“用户档案”。")
            return False, "not_group", True
        group_id = str(group_info.group_id)
        sender_id = str(user_info.user_id)
        if group_id in settings["plugin_block_groups"]:
            return False, "blocked_group", True

        target_id = self._extract_target(sender_id)
        conn = open_connection(settings["db_path"])
        try:
            allowed, limit_msg = self._enforce_command_limit(
                conn, sender_id, group_id, "用户档案"
            )
            if not allowed:
                await self.send_text(limit_msg)
                return False, "limit", True
            ensure_group_record(conn, group_id)
            ensure_user_record(conn, sender_id, group_id)
            if target_id != sender_id:
                ensure_user_record(conn, target_id, group_id)
            conn.commit()
            caller = fetch_user(conn, sender_id, group_id)
            if not caller:
                await self.send_text("未找到你的数据，请稍后再试。")
                return False, "missing_self", True
            now_ms = int(time.time() * 1000)
            cooldown = max(1, settings["archives_cooldown"])
            last_ts = self._normalize_ts(caller.get("lpdaDate"))
            if last_ts and (now_ms - last_ts) // 1000 < cooldown:
                remain = cooldown - (now_ms - last_ts) // 1000
                minutes, seconds = divmod(remain, 60)
                await self.send_text(f"档案查询冷却中，{minutes}分{seconds}秒后再试。")
                return False, "cooldown", True
            conn.execute(
                "UPDATE wifeUser SET lpdaDate=? WHERE userId=? AND groupId=?",
                (now_ms, sender_id, group_id),
            )
            conn.commit()

            ntr_enabled = self._feature_enabled(settings["ntr"], group_id)
            divorce_enabled = self._feature_enabled(settings["divorce"], group_id)
            affection_enabled = self._feature_enabled(settings["affection"], group_id)
            lines: List[str] = []

            if target_id != sender_id:
                target_user = fetch_user(conn, target_id, group_id)
                if not target_user:
                    await self.send_text("未找到目标用户数据。")
                    return False, "missing_target", True
                wife_total = self._count_wives(conn)
                lines.append("- 目标用户档案：")
                lines.extend(self._build_user_lines(target_user, wife_total, ntr_enabled, divorce_enabled, affection_enabled))
            else:
                group_row = fetch_group(conn, group_id)
                wife_total = self._count_wives(conn)
                if group_row:
                    lines.append("- 群档案：")
                    lines.extend(self._build_group_lines(group_row, ntr_enabled, divorce_enabled, affection_enabled))
                    lines.append("---------------")
                lines.append("- 个人档案：")
                lines.extend(self._build_user_lines(caller, wife_total, ntr_enabled, divorce_enabled, affection_enabled, include_interaction=True))

            await self.send_text("\n".join(lines))
            return True, "ok", True
        finally:
            conn.close()

    def _count_wives(self, conn) -> int:
        row = conn.execute("SELECT COUNT(1) AS cnt FROM wifeData").fetchone()
        return int(row["cnt"]) if row else 0

    def _build_group_lines(
        self,
        group_row: Dict[str, Any],
        ntr_enabled: bool,
        divorce_enabled: bool,
        affection_enabled: bool,
    ) -> List[str]:
        lines = []
        if group_row.get("drawCount"):
            lines.append(f"- 群总抽老婆次数：{group_row['drawCount']}")
        if ntr_enabled and group_row.get("ntrTotalCount"):
            lines.append(f"- 群总牛老婆次数：{group_row['ntrTotalCount']}")
        if ntr_enabled and group_row.get("ntrSuccessCount"):
            lines.append(f"- 群牛老婆成功次数：{group_row['ntrSuccessCount']}")
        if divorce_enabled and group_row.get("divorceTotalCount"):
            lines.append(f"- 群总离婚次数：{group_row['divorceTotalCount']}")
        if group_row.get("exchangeCount"):
            lines.append(f"- 群总交换次数：{group_row['exchangeCount']}")
        if affection_enabled and group_row.get("fuckTotalCount"):
            lines.append(f"- 群老婆总好感度：{group_row['fuckTotalCount']}")
        return lines

    def _build_user_lines(
        self,
        user_row: Dict[str, Any],
        wife_total: int,
        ntr_enabled: bool,
        divorce_enabled: bool,
        affection_enabled: bool,
        include_interaction: bool = False,
    ) -> List[str]:
        histories = self._load_list(user_row.get("wifeHistories"))
        interactions = self._load_list(user_row.get("interactionWithOtherUser"))
        lines = [
            f"- 老婆收集进度：{len(histories)}/{wife_total}",
        ]
        if user_row.get("drawCount"):
            lines.append(f"- 抽老婆次数：{user_row['drawCount']}")
        if ntr_enabled and user_row.get("ntrTotalCount"):
            lines.append(f"- 牛老婆总次数：{user_row['ntrTotalCount']}")
        if ntr_enabled and user_row.get("ntrSuccessCount"):
            lines.append(f"- 牛老婆成功次数：{user_row['ntrSuccessCount']}")
            total = user_row.get("ntrTotalCount") or 0
            if total:
                rate = int((user_row.get("ntrSuccessCount", 0) / total) * 100)
                lines.append(f"- 牛老婆成功率：{rate}%")
        if divorce_enabled and user_row.get("divorceCount"):
            lines.append(f"- 离婚次数：{user_row['divorceCount']}")
        if user_row.get("exchangeCount"):
            lines.append(f"- 交换次数：{user_row['exchangeCount']}")
        if affection_enabled and user_row.get("totalAffection"):
            lines.append(f"- 老婆总好感度：{user_row['totalAffection']}")
        if ntr_enabled and user_row.get("targetNtrCount"):
            lines.append(f"- 被牛次数：{user_row['targetNtrCount']}")
        if ntr_enabled and user_row.get("targetNtrSuccessCount"):
            lines.append(f"- 被牛成功次数：{user_row['targetNtrSuccessCount']}")
        if include_interaction and interactions:
            max_ntr = max(interactions, key=lambda item: item.get("ntrCount", 0))
            if max_ntr.get("ntrCount"):
                lines.append(f"- 最常牛你的人：{max_ntr['otherUserId']}（{max_ntr['ntrCount']}次）")
            max_success = max(interactions, key=lambda item: item.get("ntrSuccessCount", 0))
            if max_success.get("ntrSuccessCount"):
                lines.append(f"- 牛你最成功的人：{max_success['otherUserId']}（{max_success['ntrSuccessCount']}次）")
            max_exchange = max(interactions, key=lambda item: item.get("exchangeCount", 0))
            if max_exchange.get("exchangeCount"):
                lines.append(f"- 与其交换最多：{max_exchange['otherUserId']}（{max_exchange['exchangeCount']}次）")
        return lines

    @staticmethod
    def _load_list(raw: Any) -> List[Dict[str, Any]]:
        if not raw:
            return []
        if isinstance(raw, list):
            return raw
        try:
            data = json.loads(raw)
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def _extract_target(self, default_user_id: str) -> str:
        text = strip_command_prefix(extract_plain_text(self.message))
        at_match = re.search(r"\[CQ:at,qq=(\d+)\]", text)
        if at_match:
            return at_match.group(1)
        mirai_match = re.search(r"@<[^>]*?:(\d+)>", text)
        if mirai_match:
            return mirai_match.group(1)
        digits = re.findall(r"(\d{5,})", text)
        if digits:
            return digits[-1]
        return default_user_id

    @staticmethod
    def _feature_enabled(section_cfg: Dict[str, Any], group_id: str) -> bool:
        if not section_cfg.get("enabled", True):
            return False
        blocked = section_cfg.get("block_groups") or set()
        return str(group_id) not in blocked

    @staticmethod
    def _normalize_ts(value: Any) -> Optional[int]:
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return int(value)
        try:
            return int(float(value))
        except Exception:
            return None
