"""HTTP API для backend и мобильного приложения.

Запуск:  uvicorn api:app --reload
Документация и тестовая форма:  http://127.0.0.1:8000/docs
"""
import os
import shutil
import tempfile
from datetime import datetime
from typing import Optional

from fastapi import FastAPI, File, Form, UploadFile

from verify.code_check import make_code
from verify.defects import detect_defects
from verify.verdict import protocol_text, verify_photo

app = FastAPI(title="Photo verification", version="1.0")


def _save_upload(photo: UploadFile) -> str:
    suffix = os.path.splitext(photo.filename or "")[1] or ".jpg"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        shutil.copyfileobj(photo.file, tmp)
        return tmp.name


def _split(value: Optional[str]) -> list:
    return [v.strip() for v in (value or "").split(",") if v.strip()]


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/code/new")
def new_code():
    """Выдать одноразовый код для задания (на реальном сервере это делает backend)."""
    return {"code": make_code()}


@app.post("/verify")
def verify(
    photo: UploadFile = File(...),
    expected_code: str = Form(..., description="Код задания, который должен быть на фото"),
    window_start: datetime = Form(..., description="Начало окна инвентаризации, ISO 2026-12-07T10:00:00"),
    window_end: datetime = Form(..., description="Конец окна инвентаризации"),
    expected_sha256: Optional[str] = Form(None, description="SHA-256, посчитанный на телефоне"),
    known_phashes: Optional[str] = Form(None, description="pHash уже загруженных фото, через запятую"),
    known_sha256: Optional[str] = Form(None, description="SHA-256 уже загруженных фото, через запятую"),
    device_time: Optional[datetime] = Form(None, description="Время съёмки по данным приложения"),
    received_at: Optional[datetime] = Form(None, description="Когда сервер получил фото (по умолчанию сейчас)"),
    with_defects: bool = Form(False),
):
    path = _save_upload(photo)
    try:
        result = verify_photo(path, expected_code, window_start, window_end,
                              expected_sha256=expected_sha256,
                              known_phashes=_split(known_phashes), known_sha256=_split(known_sha256),
                              received_at=received_at, device_time=device_time,
                              with_defects=with_defects)
        result["protocol"] = protocol_text(result)
        return result
    finally:
        os.remove(path)


@app.post("/defects")
def defects(photo: UploadFile = File(...)):
    path = _save_upload(photo)
    try:
        return detect_defects(path)
    finally:
        os.remove(path)
