"""Общие вспомогательные функции загрузки изображений.

Почему не cv2.imread: на Windows он не открывает файлы с кириллицей в пути.
Pillow открывает такие файлы без проблем, поэтому грузим через него.
"""
import cv2
import numpy as np
from PIL import Image, ImageOps


def load_pil(path: str) -> Image.Image:
    """Открывает фото и применяет поворот из EXIF (чтобы кадр был «как на экране»)."""
    with Image.open(path) as img:
        return ImageOps.exif_transpose(img).convert("RGB")


def load_bgr(path: str) -> np.ndarray:
    return cv2.cvtColor(np.array(load_pil(path)), cv2.COLOR_RGB2BGR)


def load_gray(path: str) -> np.ndarray:
    return np.array(load_pil(path).convert("L"))
