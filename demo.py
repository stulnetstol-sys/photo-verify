"""Демо: генерирует тестовые фото и прогоняет 10 сценариев (это же таблица тест-кейсов для отчёта).

Запуск:  python demo.py
Результат: таблица в консоли, файл samples/demo_results.md и картинки в папке samples/.
"""
import os
import sys
from datetime import datetime, timedelta

import cv2
import numpy as np
from PIL import Image

from verify.code_check import draw_qr, make_code
from verify.defects import draw_defects, find_defects_classic
from verify.integrity import phash_hex, sha256_file
from verify.verdict import protocol_text, verify_photo

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "samples")


def _exif(shot_time=None, software=None):
    ex = Image.Exif()
    if shot_time is not None:
        ex.get_ifd(0x8769)[36867] = shot_time.strftime("%Y:%m:%d %H:%M:%S")
    if software:
        ex[305] = software
    return ex


def synth_room(seed: int = 1, damaged: bool = False) -> Image.Image:
    """Синтетическая «аудитория»: стены, пол, стол, монитор, стулья, шум. seed меняет расположение."""
    rng = np.random.default_rng(seed)
    h, w = 960, 1280
    img = np.zeros((h, w, 3), np.uint8)
    img[:] = (190, 185, 175)
    img[int(h * 0.62):] = (120, 100, 85)                                  # пол
    for _ in range(6):                                                    # объекты со случайным положением
        x, y = int(rng.integers(300, w - 300)), int(rng.integers(300, h - 250))
        bw, bh = int(rng.integers(120, 280)), int(rng.integers(80, 200))
        col = tuple(int(c) for c in rng.integers(60, 230, 3))
        cv2.rectangle(img, (x, y), (x + bw, y + bh), col, -1)
    cv2.rectangle(img, (500, 520), (900, 620), (150, 110, 70), -1)        # столешница
    if damaged:                                                           # трещина на столешнице
        pts = np.array([[520, 540], [600, 560], [660, 548], [740, 585], [830, 575]], np.int32)
        cv2.polylines(img, [pts], False, (25, 25, 25), 3, cv2.LINE_AA)
    noise = rng.normal(0, 6, img.shape)
    img = np.clip(img.astype(np.float32) + noise, 0, 255).astype(np.uint8)
    img = cv2.GaussianBlur(img, (3, 3), 0)
    return Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))


def save_photo(path, seed=1, damaged=False, shot_time=None, software=None, quality=92):
    synth_room(seed, damaged).save(path, "JPEG", quality=quality, exif=_exif(shot_time, software))


def run_scenarios(verbose=True):
    os.makedirs(OUT, exist_ok=True)
    now = datetime.now().replace(microsecond=0)
    shot = now - timedelta(hours=1)
    w_start, w_end = now - timedelta(hours=3), now + timedelta(hours=3)
    code, old_code = make_code(), make_code()
    p = lambda name: os.path.join(OUT, name)

    # 1. нормальное фото
    save_photo(p("base.jpg"), seed=1, shot_time=shot, software="Camera")
    draw_qr(p("base.jpg"), code, p("s1_ok.jpg"))
    sha_ok = sha256_file(p("s1_ok.jpg"))
    # 2. старый код
    draw_qr(p("base.jpg"), old_code, p("s2_old_code.jpg"))
    # 3. нет QR
    save_photo(p("s3_no_qr.jpg"), seed=1, shot_time=shot)
    # 4. время вчера
    save_photo(p("s4_old_time.jpg"), seed=1, shot_time=shot - timedelta(days=1))
    draw_qr(p("s4_old_time.jpg"), code, p("s4_old_time.jpg"))
    # 5. нет EXIF
    save_photo(p("s5_no_exif.jpg"), seed=1, shot_time=None)
    draw_qr(p("s5_no_exif.jpg"), code, p("s5_no_exif.jpg"))
    # 7. файл изменили после съёмки: хэш с телефона относится к оригиналу
    with Image.open(p("s1_ok.jpg")) as im:
        im.convert("RGB").save(p("s7_edited.jpg"), "JPEG", quality=85, exif=im.getexif())
    # 8. пережатая копия уже загруженного фото
    with Image.open(p("s1_ok.jpg")) as im:
        im.resize((int(im.width * 0.8), int(im.height * 0.8))).save(
            p("s8_recompressed.jpg"), "JPEG", quality=60, exif=im.getexif())
    # 9. Фото с редактором в EXIF
    save_photo(p("s9_photoshop.jpg"), seed=1, shot_time=shot, software="Adobe Photoshop 25.0")
    draw_qr(p("s9_photoshop.jpg"), code, p("s9_photoshop.jpg"))
    sha_ps = sha256_file(p("s9_photoshop.jpg"))
    # 10. стол с трещиной
    save_photo(p("s10_damaged.jpg"), seed=2, damaged=True, shot_time=shot)
    draw_qr(p("s10_damaged.jpg"), code, p("s10_damaged.jpg"))
    # 11. стол без дефекта (проверка ложных срабатываний)
    save_photo(p("s11_clean.jpg"), seed=2, damaged=False, shot_time=shot)
    draw_qr(p("s11_clean.jpg"), code, p("s11_clean.jpg"))

    known_ph = [phash_hex(p("s1_ok.jpg"))]
    known_sha = [sha_ok]

    cases = [  # (название, файл, ожидаемый статус, kwargs)
        ("1. Нормальное фото, верный код, время в окне", "s1_ok.jpg", "ok", dict(expected_sha256=sha_ok)),
        ("2. Фото со старым кодом (чужое задание)", "s2_old_code.jpg", "rejected", {}),
        ("3. Фото без QR вообще", "s3_no_qr.jpg", "rejected", {}),
        ("4. Снято вчера, код дорисован позже", "s4_old_time.jpg", "rejected", {}),
        ("5. Нет EXIF (прислано через мессенджер)", "s5_no_exif.jpg", "suspicious", {}),
        ("6. Тот же файл загружен второй раз", "s1_ok.jpg", "suspicious", dict(expected_sha256=sha_ok, known_sha256=known_sha, known_phashes=known_ph)),
        ("7. Файл изменён после съёмки (хэш не совпал)", "s7_edited.jpg", "rejected", dict(expected_sha256=sha_ok)),
        ("8. Пережатая копия уже загруженного фото", "s8_recompressed.jpg", "suspicious", dict(known_phashes=known_ph)),
        ("9. В EXIF указан Photoshop", "s9_photoshop.jpg", "suspicious", dict(expected_sha256=sha_ps)),
    ]
    rows = []
    for name, f, expected, kw in cases:
        r = verify_photo(p(f), code, w_start, w_end, **kw)
        rows.append((name, expected, r["status"], r))
        if verbose and r["status"] != expected:
            print(protocol_text(r))

    # дефекты
    r10 = verify_photo(p("s10_damaged.jpg"), code, w_start, w_end, expected_sha256=sha256_file(p("s10_damaged.jpg")), with_defects=True)
    n10 = len(r10["defects"]["defects"])
    draw_defects(p("s10_damaged.jpg"), r10["defects"]["defects"], p("s10_damaged_boxes.jpg"))
    r11 = verify_photo(p("s11_clean.jpg"), code, w_start, w_end, expected_sha256=sha256_file(p("s11_clean.jpg")), with_defects=True)
    n11 = len(r11["defects"]["defects"])
    rows.append(("10. Стол с трещиной: дефект найден", "defects>0", f"defects={n10}", {"ok": n10 > 0}))
    rows.append(("11. Целый стол: дефектов нет", "defects=0", f"defects={n11}", {"ok": n11 == 0}))

    results = []
    for name, exp, got, r in rows:
        passed = (got == exp) if "status" in r else r["ok"]
        results.append((name, exp, got, passed))

    if verbose:
        print(f"\n{'Сценарий':<52} {'Ожидали':<12} {'Получили':<12} Итог")
        print("-" * 90)
        for name, exp, got, ok in results:
            print(f"{name:<52} {exp:<12} {got:<12} {'PASS' if ok else 'FAIL'}")
        print(f"\nПример протокола (сценарий 4):\n")
        print(protocol_text(verify_photo(p("s4_old_time.jpg"), code, w_start, w_end)))
    with open(p("demo_results.md"), "w", encoding="utf-8") as f:
        f.write("| Сценарий | Ожидали | Получили | Итог |\n|---|---|---|---|\n")
        for name, exp, got, ok in results:
            f.write(f"| {name} | {exp} | {got} | {'PASS' if ok else 'FAIL'} |\n")
    return results


if __name__ == "__main__":
    res = run_scenarios()
    sys.exit(0 if all(r[3] for r in res) else 1)
