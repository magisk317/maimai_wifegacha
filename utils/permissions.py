"""Management permission helpers."""

from __future__ import annotations

from typing import Iterable, Set


def _to_id_set(values: Iterable) -> Set[str]:
    result: Set[str] = set()
    for value in values or []:  # type: ignore[arg-type]
        if value is None:
            continue
        result.add(str(value))
    return result


def has_permission(
    user_id: str,
    permissions_cfg: dict,
    scope: str,
) -> bool:
    """Return True if user is allowed to run a management command."""
    normalized_scope = {
        "upload": "upload_ids",
        "add": "upload_ids",
        "update": "update_ids",
        "rename": "update_ids",
        "delete": "delete_ids",
    }.get(scope, scope)

    uid = str(user_id)
    admin_ids = _to_id_set(permissions_cfg.get("admin_ids", []))
    if uid in admin_ids:
        return True
    allow_all = _to_id_set(permissions_cfg.get("all_operation_ids", []))
    if uid in allow_all:
        return True
    allowed = _to_id_set(permissions_cfg.get(normalized_scope, []))
    return uid in allowed
