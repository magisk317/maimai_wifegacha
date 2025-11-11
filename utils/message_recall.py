"""Async helper to mimic Koishi message recall behaviour."""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Awaitable, Callable, Iterable, List, Optional, Sequence, Union

logger = logging.getLogger(__name__)

MessageId = Union[str, int]
SendResult = Union[MessageId, Sequence[MessageId], None]
SendCallable = Callable[..., Awaitable[SendResult]]
DeleteCallable = Callable[[MessageId], Awaitable[None]]


def _normalize_ids(result: SendResult) -> List[MessageId]:
    if result is None:
        return []
    if isinstance(result, (str, int)):
        return [result]
    ids: List[MessageId] = []
    for item in result:
        if isinstance(item, (str, int)):
            ids.append(item)
    return ids


def should_recall(config: Optional[dict], action_key: str) -> bool:
    if not config or not config.get("enabled"):
        return False
    if config.get(action_key) is False:
        return False
    return True


async def _delayed_delete(delete_fn: DeleteCallable, message_id: MessageId, delay: int, action_key: str) -> None:
    try:
        await asyncio.sleep(max(0, delay))
        await delete_fn(message_id)
        logger.info("[wifegacha][recall] deleted message id=%s action=%s", message_id, action_key)
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning("[wifegacha][recall] delete failed id=%s action=%s err=%s", message_id, action_key, exc)


async def send_with_recall(
    send_fn: SendCallable,
    delete_fn: Optional[DeleteCallable],
    recall_config: Optional[dict],
    action_key: str,
    *args,
    **kwargs,
) -> SendResult:
    """Wrap a send coroutine and schedule deletion when启用撤回."""
    result = await send_fn(*args, **kwargs)
    if not should_recall(recall_config, action_key):
        return result
    ids = _normalize_ids(result)
    if not ids or not delete_fn:
        return result
    delay = int(recall_config.get("delay", 60))
    for mid in ids:
        asyncio.create_task(_delayed_delete(delete_fn, mid, delay, action_key))
    return result
