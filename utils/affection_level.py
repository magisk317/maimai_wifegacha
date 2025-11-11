"""Affection level helper ported from koishi implementation."""

LEVEL_STEPS = [10, 20, 30, 40, 50, 60, 70, 80, 90]


def affection_level(affection: int) -> int:
    """Return level (0-9) based on affection value."""
    for idx, step in enumerate(LEVEL_STEPS):
        if affection < step:
            return idx
    return len(LEVEL_STEPS)
