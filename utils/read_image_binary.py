"""Binary image reader (sync)."""

from __future__ import annotations

from pathlib import Path


def read_image_binary(image_path: str) -> bytes:
    path = Path(image_path)
    data = path.read_bytes()
    return data
