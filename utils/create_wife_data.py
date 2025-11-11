"""Bootstrap wifeData table from asset directory."""

from __future__ import annotations

import json
import logging
import sqlite3
import time
from pathlib import Path
from typing import Iterable, Tuple, Optional

from .sprit import sprit

logger = logging.getLogger(__name__)
SUPPORTED_EXT = {".png", ".jpg", ".jpeg"}


def _iter_assets(asset_dir: Path, separator: str) -> Iterable[Tuple[str, str, Path]]:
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
        yield come_from, name, file_path


def create_wife_data(
    conn: sqlite3.Connection,
    asset_dir: str,
    name_separator: str = "+",
    resized_dir: Optional[str] = None,
    render_dir: Optional[str] = None,
) -> int:
    """Insert entries for every file inside wifegacha assets."""
    directory = Path(asset_dir)
    if not directory.exists():
        raise FileNotFoundError(f"资产目录不存在: {asset_dir}")

    created = 0
    for come_from, wife_name, file_path in _iter_assets(directory, name_separator):
        cur = conn.execute("SELECT id FROM wifeData WHERE name=?", (wife_name,))
        if cur.fetchone():
            continue
        conn.execute(
            """
            INSERT INTO wifeData (name, comeFrom, filepath, createdAt, groupData)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                wife_name,
                come_from,
                str(file_path),
                int(time.time() * 1000),
                json.dumps([], ensure_ascii=False),
            ),
        )
        created += 1
        logger.info("[wifegacha] created wifeData row %s (%s)", wife_name, come_from)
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
    except Exception as exc:  # pragma: no cover - best effort
        logger.warning("生成缩略图失败: %s", exc)
    return created
