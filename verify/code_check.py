"""Шаг 1. Одноразовый код задания на фото (QR).

Схема:
1. Сервер выдаёт на задание случайный код (make_code).
2. Приложение рисует код на кадре в виде QR (здесь draw_qr имитирует это).
3. Сервер получает фото и сверяет QR с кодом задания (check_code).
Фото, сделанное раньше или в другом задании, будет содержать другой код (или не будет его содержать).
"""
import secrets

import cv2
import numpy as np
from PIL import Image

from .utils import load_bgr


def make_code(nbytes: int = 4) -> str:
    """Случайный одноразовый код. 4 байта = 8 символов вида 'A1B2C3D4'."""
    return secrets.token_hex(nbytes).upper()


def make_qr_image(text: str, target_px: int = 220, quiet_modules: int = 4) -> Image.Image:
    """Рисует QR как картинку Pillow (белый фон, тихая зона вокруг)."""
    qr = cv2.QRCodeEncoder.create().encode(text)
    if qr is None or qr.size == 0:
        raise ValueError("Не удалось сгенерировать QR")
    modules = qr.shape[0]
    module_px = max(1, target_px // modules)
    big = cv2.resize(qr, None, fx=module_px, fy=module_px, interpolation=cv2.INTER_NEAREST)
    pad = quiet_modules * module_px
    big = cv2.copyMakeBorder(big, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=255)
    return Image.fromarray(big).convert("RGB")


def draw_qr(image_path: str, code: str, out_path: str,
            size_frac: float = 0.18, margin: int = 20, quality: int = 92) -> None:
    """Накладывает QR с кодом в левый верхний угол. EXIF исходного фото сохраняется.

    В реальной системе это делает мобильное приложение при съёмке.
    Здесь функция нужна для демо и тестов.
    """
    with Image.open(image_path) as src:
        exif = src.getexif()
        img = src.convert("RGB")
    target = max(160, int(img.width * size_frac))
    qr = make_qr_image(code, target_px=target)
    img.paste(qr, (margin, margin))
    img.save(out_path, "JPEG", quality=quality, exif=exif)


def _variants(bgr: np.ndarray):
    """Варианты изображения, на которых пробуем найти QR (реальные фото капризнее синтетики)."""
    h, w = bgr.shape[:2]
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    yield bgr
    yield gray
    for target in (1600, 1000, 640):
        if w > target:
            s = target / w
            yield cv2.resize(gray, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    yield cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                cv2.THRESH_BINARY, 31, 10)


def read_qr(image_path: str):
    """Возвращает текст QR с фото или None."""
    bgr = load_bgr(image_path)
    detectors = [cv2.QRCodeDetector()]
    if hasattr(cv2, "QRCodeDetectorAruco"):          # более устойчивый детектор (OpenCV 4.8+)
        detectors.insert(0, cv2.QRCodeDetectorAruco())
    for variant in _variants(bgr):
        for det in detectors:
            try:
                text, _, _ = det.detectAndDecode(variant)
            except cv2.error:
                continue
            if text:
                return text
    return None


def check_code(image_path: str, expected_code: str) -> dict:
    found = read_qr(image_path)
    if found is None:
        return {"ok": False, "found": None, "reason": "QR-код на фото не найден"}
    if found != expected_code:
        return {"ok": False, "found": found, "reason": "код на фото не совпадает с кодом задания"}
    return {"ok": True, "found": found, "reason": "код совпал"}
