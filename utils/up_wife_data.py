"""Synchronise wifeData table with asset directory."""

from __future__ import annotations

import json
import logging
import sqlite3
import time
from pathlib import Path
from typing import Dict, Tuple, Optional

from .sprit import sprit

logger = logging.getLogger(__name__)
SUPPORTED_EXT = {".png", ".jpg", ".jpeg"}


def _scan_assets(asset_dir: Path, separator: str) -> Dict[str, Tuple[str, Path]]:
    mapping: Dict[str, Tuple[str, Path]] = {}
    for file_path in asset_dir.iterdir():
        if not file_path.is_file():
            continue
        if file_path.suffix.lower() not in SUPPORTED_EXT:
            continue
        parts = file_path.stem.split(separator, 1)
        if len(parts) != 2:
            continue
        come_from, name = parts
        if not name:
            continue
        mapping[name] = (come_from, file_path)
    return mapping


def up_wife_data(
    conn: sqlite3.Connection,
    asset_dir: str,
    name_separator: str = "+",
    resized_dir: Optional[str] = None,
) -> None:
    directory = Path(asset_dir)
    if not directory.exists():
        raise FileNotFoundError(f"资产目录不存在: {asset_dir}")

    asset_map = _scan_assets(directory, name_separator)
    existing_rows = {
        row["name"]: row
        for row in conn.execute("SELECT id, name FROM wifeData")
        if row["name"]
    }

    now_ms = int(time.time() * 1000)
    for name, (come_from, file_path) in asset_map.items():
        if name in existing_rows:
            conn.execute(
                "UPDATE wifeData SET comeFrom=?, filepath=?, updatedAt=? WHERE name=?",
                (come_from, str(file_path), now_ms, name),
            )
        else:
            conn.execute(
                """
                INSERT INTO wifeData (name, comeFrom, filepath, createdAt, groupData)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    name,
                    come_from,
                    str(file_path),
                    now_ms,
                    json.dumps([], ensure_ascii=False),
                ),
            )
            logger.info("[wifegacha] 新增老婆数据 %s (%s)", name, come_from)

    # 删除文件已不存在的老婆
    for name in set(existing_rows) - set(asset_map):
        conn.execute("DELETE FROM wifeData WHERE name=?", (name,))
        logger.info("[wifegacha] 删除缺失资源的老婆数据 %s", name)

    conn.commit()
    try:
        color_dir = None
        gray_dir = None
        if resized_dir:
            resized_root = Path(resized_dir)
            color_dir = str(resized_root / "color")
            gray_dir = str(resized_root / "gray")
        sprit.generate_thumbnails(
            input_dir=asset_dir,
            color_dir=color_dir,
            gray_dir=gray_dir,
        )
    except Exception as exc:  # pragma: no cover
        logger.warning("生成缩略图失败: %s", exc)
