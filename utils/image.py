"""Image path helpers for wifegacha assets."""

from pathlib import Path
from typing import Optional

DEFAULT_ASSET_ROOT = Path("/home/user/docker/koishi/data/assets/wifegacha")


def resolve_wife_image(name: str, asset_root: Optional[str] = None) -> Optional[Path]:
    root = Path(asset_root) if asset_root else DEFAULT_ASSET_ROOT
    path = root / f"{name}.png"
    if path.exists():
        return path
    # fallback: look for jpeg/jpg
    for suffix in (".jpg", ".jpeg"):
        candidate = root / f"{name}{suffix}"
        if candidate.exists():
            return candidate
    return None
