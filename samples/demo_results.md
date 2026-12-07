| Сценарий | Ожидали | Получили | Итог |
|---|---|---|---|
| 1. Нормальное фото, верный код, время в окне | ok | ok | PASS |
| 2. Фото со старым кодом (чужое задание) | rejected | rejected | PASS |
| 3. Фото без QR вообще | rejected | rejected | PASS |
| 4. Снято вчера, код дорисован позже | rejected | rejected | PASS |
| 5. Нет EXIF (прислано через мессенджер) | suspicious | suspicious | PASS |
| 6. Тот же файл загружен второй раз | suspicious | suspicious | PASS |
| 7. Файл изменён после съёмки (хэш не совпал) | rejected | rejected | PASS |
| 8. Пережатая копия уже загруженного фото | suspicious | suspicious | PASS |
| 9. В EXIF указан Photoshop | suspicious | suspicious | PASS |
| 10. Стол с трещиной: дефект найден | defects>0 | defects=1 | PASS |
| 11. Целый стол: дефектов нет | defects=0 | defects=0 | PASS |
