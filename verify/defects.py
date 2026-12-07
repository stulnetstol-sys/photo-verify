"""Шаг 5. Видимые повреждения.

Два способа:
1) YOLO (основной): нужен файл весов models/defects_best.pt, который получается после обучения
   (train_defects.py). Без него этот способ недоступен.
2) Классический OpenCV (запасной, «baseline»): ищет тонкие тёмные линии (трещины/царапины).
   Работает без обучения, но даёт много ложных срабатываний на реальных фото.
   Нужен, чтобы модуль работал сразу и чтобы было с чем сравнить YOLO в отчёте.

ВАЖНО: «не нашли дефект» не значит «дефекта нет». Итоговое решение принимает человек.
"""
import os

import cv2

from .utils import load_gray

DEFAULT_WEIGHTS = os.path.join(os.path.dirname(os.path.dirname(__file__)), "models", "defects_best.pt")
_model_cache = {}


def find_defects_yolo(image_path: str, weights: str = DEFAULT_WEIGHTS, conf: float = 0.4) -> list:
    try:
        from ultralytics import YOLO
    except ImportError as e:
        raise RuntimeError("Не установлен ultralytics: pip install ultralytics") from e
    if not os.path.exists(weights):
        raise FileNotFoundError(f"Нет файла весов {weights}. Сначала обучи модель: python train_defects.py")
    if weights not in _model_cache:
        _model_cache[weights] = YOLO(weights)
    model = _model_cache[weights]
    result = model(image_path, conf=conf, verbose=False)[0]
    found = []
    for box in result.boxes:
        found.append({
            "class": model.names[int(box.cls)],
            "confidence": round(float(box.conf), 2),
            "bbox": [round(v) for v in box.xyxy[0].tolist()],   # x1, y1, x2, y2
        })
    return found


def find_defects_classic(image_path: str, contrast: int = 30, min_len_frac: float = 0.04,
                         min_aspect: float = 4.0) -> list:
    """Ищет вытянутые тёмные тонкие структуры (трещины, царапины).

    contrast  — минимальный перепад яркости, чтобы считать линию заметной (меньше = чувствительнее)
    min_len_frac — минимальная длина линии как доля большей стороны кадра
    min_aspect — минимальное отношение длина/толщина
    """
    gray = load_gray(image_path)
    h, w = gray.shape
    scale = 1000.0 / max(h, w) if max(h, w) > 1000 else 1.0
    if scale != 1.0:
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    g = cv2.GaussianBlur(gray, (3, 3), 0)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13))
    blackhat = cv2.morphologyEx(g, cv2.MORPH_BLACKHAT, kernel)          # выделяет тонкие тёмные детали
    _, th = cv2.threshold(blackhat, contrast, 255, cv2.THRESH_BINARY)
    th = cv2.morphologyEx(th, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3)))
    contours, _ = cv2.findContours(th, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    min_len = min_len_frac * max(g.shape)
    found = []
    for c in contours:
        if len(c) < 5:
            continue
        (_, _), (rw, rh), _ = cv2.minAreaRect(c)
        long_side, short_side = max(rw, rh), max(min(rw, rh), 1.0)
        if long_side < min_len or long_side / short_side < min_aspect:
            continue
        x, y, bw, bh = cv2.boundingRect(c)
        found.append({
            "class": "crack_candidate",
            "confidence": 0.3,                       # фиксированная «низкая» уверенность: это эвристика
            "bbox": [round(v / scale) for v in (x, y, x + bw, y + bh)],
        })
    return found


def detect_defects(image_path: str, prefer_yolo: bool = True) -> dict:
    """Единая точка входа: YOLO, если есть веса, иначе классический метод."""
    if prefer_yolo and os.path.exists(DEFAULT_WEIGHTS):
        try:
            return {"method": "yolo", "defects": find_defects_yolo(image_path)}
        except Exception as e:                       # например, не установлен ultralytics
            note = f"YOLO недоступна ({e}), использован классический метод"
            return {"method": "classic", "note": note, "defects": find_defects_classic(image_path)}
    return {"method": "classic", "note": "веса YOLO не найдены, использован классический метод",
            "defects": find_defects_classic(image_path)}


def draw_defects(image_path: str, defects: list, out_path: str) -> None:
    """Рисует рамки найденных дефектов (для отчёта и демо)."""
    from .utils import load_bgr
    img = load_bgr(image_path)
    for d in defects:
        x1, y1, x2, y2 = d["bbox"]
        cv2.rectangle(img, (x1, y1), (x2, y2), (0, 0, 255), 2)
        cv2.putText(img, f'{d["class"]} {d["confidence"]}', (x1, max(15, y1 - 6)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 1, cv2.LINE_AA)
    cv2.imwrite(out_path, img)
