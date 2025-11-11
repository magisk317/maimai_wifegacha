"""Image helper utilities (thumbnail + collage generation)."""

from __future__ import annotations

import io
import logging
import math
import shutil
import time
from pathlib import Path
from typing import Iterable, List, Optional, Sequence

try:  # pragma: no cover - optional dependency
    from PIL import Image, ImageOps
except Exception:  # pragma: no cover - fallback
    Image = None
    ImageOps = None

logger = logging.getLogger(__name__)

DEFAULT_INPUT_DIR = Path("/home/user/docker/koishi/data/assets/wifegacha")
DEFAULT_RESIZED_DIR = Path("/home/user/docker/koishi/data/assets/resized")
DEFAULT_COLOR_DIR = DEFAULT_RESIZED_DIR / "color"
DEFAULT_GRAY_DIR = DEFAULT_RESIZED_DIR / "gray"
DEFAULT_RENDER_DIR = Path("/home/user/docker/koishi/data/assets/render_mix")
DEFAULT_BG = Path(__file__).with_name("bj.png")
SUPPORTED_EXT = {".png", ".jpg", ".jpeg"}


class SpritHelper:
    """Port of Koishi sprit helper (best-effort, Pillow optional)."""

    def __init__(self) -> None:
        self.logger = logger

    def _iter_assets(self, input_dir: Path) -> Iterable[Path]:
        for file_path in sorted(input_dir.iterdir()):
            if not file_path.is_file():
                continue
            if file_path.suffix.lower() not in SUPPORTED_EXT:
                continue
            yield file_path

    def generate_thumbnails(
        self,
        input_dir: str = str(DEFAULT_INPUT_DIR),
        color_dir: str = str(DEFAULT_COLOR_DIR),
        gray_dir: str = str(DEFAULT_GRAY_DIR),
        width: int = 80,
        height: int = 80,
    ) -> dict:
        """Generate colored + grayscale thumbnails similar to Koishi helper."""
        in_dir = Path(input_dir)
        color_out_dir = Path(color_dir) if color_dir else Path(DEFAULT_COLOR_DIR)
        gray_out_dir = Path(gray_dir) if gray_dir else Path(DEFAULT_GRAY_DIR)
        color_out_dir.mkdir(parents=True, exist_ok=True)
        gray_out_dir.mkdir(parents=True, exist_ok=True)

        for folder in (color_out_dir, gray_out_dir):
            for file in folder.glob("*.png"):
                try:
                    file.unlink()
                except FileNotFoundError:
                    pass

        if not in_dir.exists():
            raise FileNotFoundError(f"老婆资源目录不存在: {input_dir}")

        for asset_path in self._iter_assets(in_dir):
            target_name = asset_path.stem + ".png"
            color_target = color_out_dir / target_name
            gray_target = gray_out_dir / target_name
            if Image is None or ImageOps is None:
                shutil.copyfile(asset_path, color_target)
                shutil.copyfile(asset_path, gray_target)
                continue

            with Image.open(asset_path) as img:
                img = img.convert("RGBA")
                img.thumbnail((width, height), Image.LANCZOS)
                canvas = Image.new("RGBA", (width, height), (255, 255, 255, 0))
                offset = ((width - img.width) // 2, (height - img.height) // 2)
                canvas.alpha_composite(img, offset)

                color_img = ImageOps.expand(canvas, border=2, fill=(255, 255, 255, 255))
                color_img.save(color_target, format="PNG")

                gray_img = ImageOps.grayscale(canvas).convert("RGB")
                gray_img = ImageOps.expand(gray_img, border=2, fill="white")
                gray_img.save(gray_target, format="PNG")

        self.logger.info("缩略图生成完成 (color=%s gray=%s)", color_out_dir, gray_out_dir)
        return {
            "colorFiles": [p.name for p in color_out_dir.glob("*.png")],
            "colorDir": str(color_out_dir),
            "grayDir": str(gray_out_dir),
        }

    def generate_mixed_background_image(
        self,
        color_image_names: Sequence[str],
        *,
        color_dir: str = str(DEFAULT_COLOR_DIR),
        gray_dir: str = str(DEFAULT_GRAY_DIR),
        render_dir: str = str(DEFAULT_RENDER_DIR),
        background_path: Optional[str] = str(DEFAULT_BG),
        image_size: int = 80,
        padding: int = 3,
        grid_width: int = 567,
        name_separator: str = "+",
    ) -> bytes:
        """Compose a collage image similar to Koishi implementation."""
        if Image is None or ImageOps is None:
            raise RuntimeError("Pillow 未安装，无法生成混合背景图")

        color_dir_path = Path(color_dir)
        gray_dir_path = Path(gray_dir)
        if not gray_dir_path.exists():
            raise FileNotFoundError("灰度缩略图目录不存在，请先执行 generate_thumbnails")

        files = sorted(gray_dir_path.glob("*.png"))
        if not files:
            raise RuntimeError("没有可用的缩略图，请先生成")

        color_set = {str(name) for name in color_image_names}
        entries: List[tuple[Path, bool]] = []
        for file_path in files:
            base_name = file_path.stem.split(name_separator)[-1]
            use_color = base_name in color_set
            src = color_dir_path / file_path.name if use_color and (color_dir_path / file_path.name).exists() else file_path
            entries.append((src, use_color))

        cell_size = image_size + padding
        columns = max(1, grid_width // max(1, cell_size))
        rows = math.ceil(len(entries) / columns)
        width = columns * cell_size + padding
        height = rows * cell_size + padding
        collage = Image.new("RGBA", (width, height), (255, 255, 255, 0))

        for idx, (src_path, _) in enumerate(entries):
            col = idx % columns
            row = idx // columns
            x = padding + col * cell_size
            y = padding + row * cell_size
            with Image.open(src_path) as thumb:
                thumb = thumb.convert("RGBA").resize((image_size, image_size), Image.LANCZOS)
                collage.alpha_composite(thumb, (x, y))

        if background_path and Path(background_path).exists():
            with Image.open(background_path) as bg:
                bg = bg.convert("RGBA")
                canvas_w = max(bg.width, collage.width)
                canvas_h = max(bg.height, collage.height)
                canvas = Image.new("RGBA", (canvas_w, canvas_h), (255, 255, 255, 0))
                canvas.alpha_composite(bg, (0, 0))
                canvas.alpha_composite(collage, (0, 0))
        else:
            canvas = collage

        render_path = Path(render_dir)
        render_path.mkdir(parents=True, exist_ok=True)
        filename = render_path / f"render_{int(time.time())}.png"
        canvas.save(filename, format="PNG")
        buf = io.BytesIO()
        canvas.save(buf, format="PNG")
        self.logger.info("渲染混合背景完成: %s", filename)
        return buf.getvalue()


sprit = SpritHelper()
