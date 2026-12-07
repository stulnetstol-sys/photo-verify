"""Шаг 2. Время съёмки.

Берём время из EXIF (DateTimeOriginal). EXIF можно подделать, поэтому дополнительно
принимаем время, которое записало само приложение в момент съёмки (device_time).
Время в EXIF «наивное» (без часового пояса), считаем, что оно в том же поясе, что и окно.
"""
from datetime import datetime, timedelta
from typing import Optional

from PIL import Image

EXIF_SUBIFD = 0x8769
TAG_DATETIME_ORIGINAL = 36867
TAG_DATETIME_DIGITIZED = 36868
TAG_DATETIME = 306
EXIF_FMT = "%Y:%m:%d %H:%M:%S"
CLOCK_SKEW = timedelta(minutes=5)       # допуск на неточные часы телефона


def to_naive(dt: Optional[datetime]) -> Optional[datetime]:
    """Приводит время с часовым поясом к локальному без пояса (чтобы можно было сравнивать)."""
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt.astimezone().replace(tzinfo=None)
    return dt


def read_exif_time(image_path: str) -> Optional[datetime]:
    try:
        with Image.open(image_path) as img:
            exif = img.getexif()
            sub_ifd = dict(exif.get_ifd(EXIF_SUBIFD))
            base = {TAG_DATETIME: exif.get(TAG_DATETIME)}
    except Exception:
        return None
    raw = (sub_ifd.get(TAG_DATETIME_ORIGINAL)
           or sub_ifd.get(TAG_DATETIME_DIGITIZED)
           or base[TAG_DATETIME])
    if not raw:
        return None
    try:
        return datetime.strptime(str(raw).strip(), EXIF_FMT)
    except ValueError:
        return None


def check_time(image_path: str, window_start: datetime, window_end: datetime,
               received_at: Optional[datetime] = None,
               device_time: Optional[datetime] = None,
               max_upload_delay: timedelta = timedelta(hours=24),
               now: Optional[datetime] = None) -> dict:
    """Возвращает {'ok', 'level', 'reason', 'shot_time', 'source'}.

    level: 'pass' | 'warn' | 'fail'
    """
    window_start, window_end = to_naive(window_start), to_naive(window_end)
    received_at, device_time = to_naive(received_at), to_naive(device_time)
    now = now or datetime.now()
    received_at = received_at or now

    exif_time = read_exif_time(image_path)
    shot, source = exif_time, "exif"
    if shot is None and device_time is not None:
        shot, source = device_time, "app"
    if shot is None:
        return {"ok": False, "level": "warn", "shot_time": None, "source": None,
                "reason": "у фото нет времени съёмки (EXIF удалён?) и нет времени от приложения"}

    res = {"shot_time": shot.isoformat(sep=" "), "source": source}

    if shot > received_at + CLOCK_SKEW:
        return {**res, "ok": False, "level": "fail", "reason": "время съёмки позже времени получения (из будущего)"}
    if not (window_start <= shot <= window_end):
        return {**res, "ok": False, "level": "fail", "reason": "съёмка вне окна инвентаризации"}
    if exif_time is not None and device_time is not None and abs(exif_time - device_time) > CLOCK_SKEW:
        return {**res, "ok": False, "level": "warn",
                "reason": "время в EXIF и время приложения расходятся (возможна подмена)"}
    if received_at - shot > max_upload_delay:
        return {**res, "ok": False, "level": "warn", "reason": "фото загружено слишком долго после съёмки"}
    return {**res, "ok": True, "level": "pass", "reason": "время в окне инвентаризации"}
