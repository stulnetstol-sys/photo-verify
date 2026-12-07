"""Шаг 4. Итоговый вердикт и протокол проверки.

Статусы:
  ok         — все проверки пройдены
  suspicious — есть подозрения, нужен человек (нет EXIF, дубль, следы редактора, долгая загрузка)
  rejected   — жёсткое нарушение (код не совпал, время вне окна, файл изменён)
"""
from datetime import datetime
from typing import Optional

from .code_check import check_code
from .defects import detect_defects
from .integrity import check_integrity
from .time_check import check_time, to_naive


def verify_photo(path: str, expected_code: str, window_start: datetime, window_end: datetime,
                 expected_sha256: Optional[str] = None, known_phashes=(), known_sha256=(),
                 received_at: Optional[datetime] = None, device_time: Optional[datetime] = None,
                 with_defects: bool = False) -> dict:
    code_r = check_code(path, expected_code)
    time_r = check_time(path, window_start, window_end, received_at=received_at, device_time=device_time)
    integ_r = check_integrity(path, expected_sha256, known_phashes, known_sha256)

    reasons = []   # (level, text)
    reasons.append(("pass" if code_r["ok"] else "fail", "Код: " + code_r["reason"]))
    reasons.append((time_r["level"], "Время: " + time_r["reason"]))
    if integ_r["sha_match"] is False:
        reasons.append(("fail", "Целостность: SHA-256 не совпал с хэшем, посчитанным на телефоне (файл изменён)"))
    elif integ_r["sha_match"] is True:
        reasons.append(("pass", "Целостность: SHA-256 совпал с хэшем с телефона"))
    else:
        reasons.append(("warn", "Целостность: хэш с телефона не передан, сверить нельзя"))
    if integ_r["duplicate"]:
        kind = "точная копия" if integ_r["exact_duplicate"] else \
            f"похожее фото (расстояние pHash {integ_r['nearest_phash_distance']})"
        reasons.append(("warn", f"Дубль: уже загружалась {kind}"))
    if integ_r["editor"]:
        reasons.append(("warn", f"Редактирование: в EXIF указана программа «{integ_r['editor']}»"))

    levels = {lvl for lvl, _ in reasons}
    status = "rejected" if "fail" in levels else ("suspicious" if "warn" in levels else "ok")

    result = {
        "status": status,
        "checked_at": datetime.now().isoformat(sep=" ", timespec="seconds"),
        "reasons": [{"level": l, "text": t} for l, t in reasons],
        "code": code_r, "time": time_r, "integrity": integ_r,
    }
    if with_defects:
        result["defects"] = detect_defects(path)
    return result


def protocol_text(result: dict) -> str:
    """Человекочитаемый протокол проверки."""
    mark = {"pass": "[ ОК ]", "warn": "[ ?? ]", "fail": "[FAIL]"}
    lines = [f"ПРОТОКОЛ ПРОВЕРКИ ФОТО ({result['checked_at']})",
             f"Итог: {result['status'].upper()}", ""]
    for r in result["reasons"]:
        lines.append(f"{mark[r['level']]} {r['text']}")
    if "defects" in result:
        d = result["defects"]
        lines.append("")
        lines.append(f"Дефекты (метод: {d['method']}): найдено {len(d['defects'])}")
        for x in d["defects"]:
            lines.append(f"   - {x['class']} уверенность {x['confidence']} рамка {x['bbox']}")
    return "\n".join(lines)
