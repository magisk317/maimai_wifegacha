"""老婆档案（koishi lpda 指令）。"""

from __future__ import annotations

import json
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

TRIGGER = "老婆档案"

from ..utils import (
    DEFAULT_DB_PATH,
    ensure_group_record,
    ensure_user_record,
    fetch_user,
    open_connection,
    extract_plain_text,
    strip_command_prefix,
    COMMAND_PREFIX_PATTERN,
)


class LpdaCommand(BaseCommand):
    """查询老婆档案或群内统计。"""

    command_name = "maimai_wifegacha_wife_archive"
    command_description = "老婆档案/群老婆统计"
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
            await self.send_text(f"请在群聊中使用“{TRIGGER}”。")
            return False, "not_group", True
        group_id = str(group_info.group_id)
        user_id = str(user_info.user_id)
        if group_id in settings["plugin_block_groups"]:
            return False, "blocked_group", True

        wife_name = self._extract_wife_name()

        conn = open_connection(settings["db_path"])
        try:
            allowed, limit_msg = self._enforce_command_limit(
                conn, user_id, group_id, "老婆档案"
            )
            if not allowed:
                await self.send_text(limit_msg)
                return False, "limit", True
            ensure_group_record(conn, group_id)
            ensure_user_record(conn, user_id, group_id)
            conn.commit()
            user_row = fetch_user(conn, user_id, group_id)
            if not user_row:
                await self.send_text("未找到你的数据，请稍候再试。")
                return False, "missing_user", True
            now_ms = int(time.time() * 1000)
            cooldown = max(1, settings["archives_cooldown"])
            last_ts = self._normalize_ts(user_row.get("lpdaDate"))
            if last_ts and (now_ms - last_ts) // 1000 < cooldown:
                remain = cooldown - (now_ms - last_ts) // 1000
                minutes, seconds = divmod(remain, 60)
                await self.send_text(f"档案查询冷却中，{minutes}分{seconds}秒后可再次查询。")
                return False, "cooldown", True
            conn.execute(
                "UPDATE wifeUser SET lpdaDate=? WHERE userId=? AND groupId=?",
                (now_ms, user_id, group_id),
            )
            conn.commit()

            ntr_enabled = self._feature_enabled(settings["ntr"], group_id)
            divorce_enabled = self._feature_enabled(settings["divorce"], group_id)
            affection_enabled = self._feature_enabled(settings["affection"], group_id)

            if wife_name:
                lines = self._handle_specific_wife(conn, wife_name, user_row, group_id, ntr_enabled, divorce_enabled, affection_enabled)
            else:
                lines = self._handle_group_summary(conn, group_id, ntr_enabled, divorce_enabled, affection_enabled)
            await self.send_text("\n".join(lines))
            return True, "ok", True
        finally:
            conn.close()

    def _handle_specific_wife(
        self,
        conn,
        wife_name: str,
        user_row: Dict[str, Any],
        group_id: str,
        ntr_enabled: bool,
        divorce_enabled: bool,
        affection_enabled: bool,
    ) -> List[str]:
        wife_row = conn.execute("SELECT * FROM wifeData WHERE name=?", (wife_name,)).fetchone()
        if not wife_row:
            suggestions = conn.execute(
                "SELECT name FROM wifeData WHERE name LIKE ? LIMIT 5",
                (f"%{wife_name}%",),
            ).fetchall()
            if suggestions:
                names = "、".join(row["name"] for row in suggestions)
                return [f"未找到该老婆，你可能想找：{names}"]
            return ["老婆不存在。"]

        group_entry = self._find_group_entry(wife_row.get("groupData"), group_id)
        histories = self._load_list(user_row.get("wifeHistories"))
        record = next((item for item in histories if item.get("wifeName") == wife_row["name"]), None)
        lines = [
            f"名字：{wife_row['name']}",
        ]
        if wife_row.get("comeFrom"):
            lines.append(f"来自：{wife_row['comeFrom']}")
        if record:
            if record.get("getWifeDate"):
                lines.append(f"- 你们相遇时间：{record['getWifeDate']}")
            lines.append(f"- 你抽到她 {record.get('getNum', 0)} 次")
            if ntr_enabled and record.get("ntrGetCount"):
                lines.append(f"- 牛到手 {record['ntrGetCount']} 次")
            if record.get("exchangeGetCount"):
                lines.append(f"- 交换到手 {record['exchangeGetCount']} 次")
            if divorce_enabled and record.get("divorceCount"):
                lines.append(f"- 你与她离婚 {record['divorceCount']} 次")
            if affection_enabled:
                lines.append(f"- 当前好感度：{record.get('affection', 0)}（等级 {record.get('affectionLevel', 0)}）")
        else:
            lines.append("你还没有抽到过她。")

        if group_entry:
            lines.append("-----------")
            if group_entry.get("drawCount"):
                lines.append(f"- 本群抽到她 {group_entry['drawCount']} 次")
            if ntr_enabled and group_entry.get("ntrCount"):
                lines.append(f"- 本群牛到她 {group_entry['ntrCount']} 次")
            if affection_enabled and group_entry.get("fuckCount"):
                lines.append(f"- 本群累计好感度 {group_entry['fuckCount']}")
            if divorce_enabled and group_entry.get("divorceCount"):
                lines.append(f"- 本群离婚 {group_entry['divorceCount']} 次")
            if ntr_enabled and group_entry.get("ntrFailCount"):
                lines.append(f"- 本群被牛走 {group_entry['ntrFailCount']} 次")
        else:
            lines.append("本群还没有关于她的统计。")
        return lines

    def _handle_group_summary(
        self,
        conn,
        group_id: str,
        ntr_enabled: bool,
        divorce_enabled: bool,
        affection_enabled: bool,
    ) -> List[str]:
        rows = conn.execute("SELECT name, groupData FROM wifeData").fetchall()
        stats = {
            "draw": (None, 0),
            "ntr": (None, 0),
            "affection": (None, 0),
            "divorce": (None, 0),
            "ntr_fail": (None, 0),
        }
        for row in rows:
            entry = self._find_group_entry(row["groupData"], group_id)
            if not entry:
                continue
            draw = entry.get("drawCount", 0)
            if draw > stats["draw"][1]:
                stats["draw"] = (row["name"], draw)
            if ntr_enabled:
                ntr = entry.get("ntrCount", 0)
                if ntr > stats["ntr"][1]:
                    stats["ntr"] = (row["name"], ntr)
                ntr_fail = entry.get("ntrFailCount", 0)
                if ntr_fail > stats["ntr_fail"][1]:
                    stats["ntr_fail"] = (row["name"], ntr_fail)
            if affection_enabled:
                affection = entry.get("fuckCount", 0)
                if affection > stats["affection"][1]:
                    stats["affection"] = (row["name"], affection)
            if divorce_enabled:
                div = entry.get("divorceCount", 0)
                if div > stats["divorce"][1]:
                    stats["divorce"] = (row["name"], div)
        lines = ["本群老婆统计："]
        if stats["draw"][0]:
            lines.append(f"- 被娶最多：{stats['draw'][0]}（{stats['draw'][1]} 次）")
        if ntr_enabled and stats["ntr"][0]:
            lines.append(f"- 被牛最多：{stats['ntr'][0]}（{stats['ntr'][1]} 次）")
        if affection_enabled and stats["affection"][0]:
            lines.append(f"- 好感度最高：{stats['affection'][0]}（{stats['affection'][1]}）")
        if divorce_enabled and stats["divorce"][0]:
            lines.append(f"- 离婚最多：{stats['divorce'][0]}（{stats['divorce'][1]} 次）")
        if ntr_enabled and stats["ntr_fail"][0]:
            lines.append(f"- 被牛走最多：{stats['ntr_fail'][0]}（{stats['ntr_fail'][1]} 次）")
        if len(lines) == 1:
            lines.append("本群还没有任何老婆统计。")
        return lines

    def _extract_wife_name(self) -> Optional[str]:
        text = strip_command_prefix(extract_plain_text(self.message))
        if not text:
            return None
        pure = text.replace(TRIGGER, "", 1).strip()
        return pure or None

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

    def _find_group_entry(self, raw: Any, group_id: str) -> Optional[Dict[str, Any]]:
        entries = self._load_list(raw)
        for entry in entries:
            if str(entry.get("groupId")) == str(group_id):
                return entry
        return None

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

    @staticmethod
    def _feature_enabled(section_cfg: Dict[str, Any], group_id: str) -> bool:
        if not section_cfg.get("enabled", True):
            return False
        blocked = section_cfg.get("block_groups") or set()
        return str(group_id) not in blocked
