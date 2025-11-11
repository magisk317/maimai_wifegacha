"""Return a random wav filename from folder."""

from __future__ import annotations

import os
import random
from pathlib import Path
from typing import Optional


def get_wav_file(folder_path: str) -> Optional[str]:
    folder = Path(folder_path)
    if not folder.exists():
        return None
    wav_files = [p.name for p in folder.iterdir() if p.suffix.lower() == ".wav"]
    if not wav_files:
        return None
    return random.choice(wav_files)
