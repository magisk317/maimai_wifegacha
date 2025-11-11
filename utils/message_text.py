"""Helpers for extracting text/mentions from MaiMBot messages."""

from __future__ import annotations

import re
from typing import Optional


COMMAND_PREFIX = "/"
COMMAND_PREFIX_PATTERN = r"/"


def extract_plain_text(message) -> str:
    """Best-effort plain text extraction covering多个属性."""
    for attr in (
        "processed_plain_text",
        "text",
        "plain_text",
        "raw_message",
        "content",
    ):
        value = getattr(message, attr, None)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def extract_first_id_from_mentions(message_text: str, fallback: Optional[str] = None) -> Optional[str]:
    """Parse CQ/Mirai/@12345 形式的用户id。"""
    if not message_text:
        return fallback
    patterns = [
        r"\[CQ:at,qq=(\d+)\]",
        r"@<[^>]*?:(\d+)>",
        r"@(\d{5,})",
    ]
    for pattern in patterns:
        match = re.search(pattern, message_text)
        if match:
            return match.group(1)
    digits = re.findall(r"(\d{5,})", message_text)
    if digits:
        return digits[0]
    return fallback


def strip_command_prefix(text: str, prefix: str = COMMAND_PREFIX) -> str:
    if not text:
        return text
    if text.startswith(prefix):
        return text[len(prefix):].lstrip()
    return text
