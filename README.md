# Фотоверификация объектов при инвентаризации (роль 6)

Модуль проверяет, что фото можно доверять, и ищет видимые повреждения.

| Что проверяем | Файл | Как |
|---|---|---|
| Код задания на фото | `verify/code_check.py` | одноразовый код рисуется как QR, сервер считывает и сверяет |
| Время съёмки | `verify/time_check.py` | EXIF DateTimeOriginal + время от приложения, окно инвентаризации |
| Целостность и дубли | `verify/integrity.py` | SHA-256, perceptual hash (pHash), следы редактора в EXIF |
| Повреждения | `verify/defects.py` | YOLO (после обучения) или запасной метод на OpenCV |
| Итог и протокол | `verify/verdict.py` | статус ok / suspicious / rejected + список причин |
| API | `api.py` | FastAPI: `/verify`, `/defects`, `/code/new`, `/health` |
| Командная строка | `cli.py` | то же без сервера |
| Демо и тест-кейсы | `demo.py` | 11 сценариев, таблица результатов |
| Тесты | `tests/test_verify.py` | 30 тестов |

## Установка (один раз)

```bash
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # Mac / Linux
pip install -r requirements.txt
```

## Запуск

```bash
python demo.py                 # прогон 11 сценариев, результаты в samples/demo_results.md
python -m unittest -v          # тесты
python cli.py make-code        # выдать код
uvicorn api:app --reload       # API, затем открыть http://127.0.0.1:8000/docs
```

Через CLI на своём фото:

```bash
python cli.py stamp my_photo.jpg A1B2C3D4 my_photo_qr.jpg
python cli.py verify my_photo_qr.jpg A1B2C3D4 "2026-12-07 10:00" "2026-12-07 18:00"
```

## Обучение модели дефектов (YOLO)

1. Roboflow -> найти или разметить датасет дефектов -> Export -> формат **YOLOv8**.
2. `pip install ultralytics` (лучше в Google Colab с GPU).
3. `python train_defects.py --data defects_dataset/data.yaml --epochs 50`
4. Веса сохранятся в `models/defects_best.pt`, после этого `detect_defects()` начнёт использовать YOLO сама.
   Печатаются mAP50, precision, recall: их вставляй в отчёт.

Пока весов нет, работает запасной метод на OpenCV (`find_defects_classic`): он ищет тонкие тёмные линии.
На реальных фото он даёт много ложных срабатываний, используй его как baseline для сравнения с YOLO.

## Контракт API для backend

`POST /verify` (multipart/form-data):

| Поле | Обязательно | Описание |
|---|---|---|
| photo | да | файл фото |
| expected_code | да | код задания |
| window_start, window_end | да | окно инвентаризации, ISO: `2026-12-07T10:00:00` |
| expected_sha256 | нет | SHA-256, посчитанный на телефоне |
| known_phashes, known_sha256 | нет | хэши уже загруженных фото через запятую (для поиска дублей) |
| device_time | нет | время съёмки по данным приложения (подписанное) |
| received_at | нет | когда сервер получил фото |
| with_defects | нет | `true` — добавить поиск дефектов |

Ответ: `status`, `reasons[]`, `code`, `time`, `integrity`, `defects` (если просили), `protocol` (текст).

Что нужно от остальных участников: **backend** хранит `sha256` и `phash` каждой фото и передаёт их в `known_*`;
**mobile** рисует QR с кодом задания на кадре и считает SHA-256 на телефоне; **офлайн** записывает `device_time` в момент съёмки.

## Ограничения (пишите в отчёт)

- EXIF и время телефона можно подделать. Надёжно только если приложение само фиксирует и подписывает время.
- pHash находит пережатые и уменьшенные копии, но не находит сильно обрезанные (обрезка 10% даёт расстояние около 16 при пороге 6).
- QR не читается на сильно размытом кадре или если слишком мелкий (на тестах не читался при размытии GaussianBlur 4 px).
- «Дефектов не найдено» не означает «дефектов нет». Решает человек.
- Метрики и пороги подобраны на синтетических картинках. На реальных фото их нужно перепроверить и подобрать порог pHash заново.
