# Penny Explains — агент для YouTube

Английский канал в нише «финансы и скандалы, Explained Like You're 5».
Рассказчик — монетка Пенни, видео нарисованы кодом в стиле «каракули». Озвучка — открытая модель Kokoro: звучит почти как живой диктор, бесплатно и без лимитов (работает прямо на GitHub).
Всё работает бесплатно на GitHub Actions.

**Что делает агент (сам, каждые 2 дня):**
1. Gemini выбирает тему по формуле, которая уже собирает 100–700× просмотров на подписчика
   (миллиардер потерял состояние, корпоративный скандал, как гигант зарабатывает, крах, денежная загадка, свежая новость).
2. Исследует тему через поиск Google и собирает факты с юридическим статусом (осуждён / урегулировано / обвинён).
3. Пишет сценарий на ~10 минут: крючок в первые 15 секунд, детская аналогия, поворот каждые 30–40 секунд,
   запрет на «нейро-шаблоны» (не X, а Y; рубленые фразы; delve и т.п.).
4. Второй проход Gemini проверяет каждую сцену по фактам и смягчает обвинения, если нужно.
5. Озвучивает, рисует, монтирует (1920×1080, маленькие субтитры внизу, звуки на появлении элементов).
6. Делает обложку (3 разные раскладки по очереди) и публикует видео.
7. Делает Short 40–55 секунд по той же истории со ссылкой на полное видео. Он выходит через 24 часа.

Итог: 1 публикация в день (длинное видео, на следующий день Short). Так советуют в гайде:
не конвейер по 5 роликов в день, а регулярно и разнообразно.

---

## Настройка (один раз, ~25 минут)

### 1. Новый канал на YouTube
1. Войдите в Google-аккаунт → youtube.com → аватар → **Настройки → Создать канал**
   (или «Добавить канал / управлять каналами» → **Создать канал**).
2. Название: **Penny Explains**. Аватар и шапку канала я прислал в чате (файлы `penny_avatar.png` и `penny_banner.png`).
3. Подтвердите канал по телефону: https://www.youtube.com/verify — без этого нельзя ставить свои обложки
   и видео длиннее 15 минут.
4. Описание канала (можно скопировать):
   > Money, business and scandals explained like you're 5. Penny the coin turns billion-dollar stories into simple doodles. New video every two days.

### 2. Ключ Gemini (бесплатно)
https://aistudio.google.com/apikey → **Create API key** → скопируйте.

### 3. Доступ к загрузке на YouTube
1. https://console.cloud.google.com → создайте проект `penny-explains`.
2. **APIs & Services → Library** → включите **YouTube Data API v3**.
3. **OAuth consent screen**: тип *External*, название и почта → **Publish app** (статус *In production*).
   Если оставить *Testing*, ключ будет умирать каждые 7 дней.
4. **Credentials → Create credentials → OAuth client ID → Desktop app** → скачайте JSON,
   переименуйте в `client_secret.json`, положите рядом с `get_token.py`.
5. На компьютере:
   ```
   pip install google-auth-oauthlib
   python get_token.py
   ```
   Войдите в аккаунт **нового** канала и выберите канал **Penny Explains**
   (на экране «Google hasn't verified this app» → *Advanced → Go to …*).
   Скрипт напечатает `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`.

### 4. Секреты в GitHub
В этом репозитории: **Settings → Secrets and variables → Actions → New repository secret**:
`GEMINI_API_KEY`, `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`.

### 5. Проверка
1. **Actions → Penny Explains video → Run workflow**, отметьте **dry_run** → Run.
   Через ~15 минут во вкладке запуска внизу будет архив **videos**: посмотрите длинное видео, Short и обложку.
2. Если всё нравится — ещё раз **Run workflow** с галочкой **force**: первое видео уйдёт на канал.
   Дальше агент работает сам по расписанию.

---

## Настройки (Settings → Secrets and variables → Actions → **Variables**)
| Переменная | По умолчанию | Что делает |
|---|---|---|
| `LONG_EVERY_DAYS` | 2 | раз во сколько дней длинное видео |
| `LONG_MINUTES` | 10 | длина длинного видео (8–12 лучше всего) |
| `YT_PRIVACY` | public | public / unlisted / private (для теста) |
| `KOKORO_VOICE` | am_michael | голос диктора: am_michael, am_puck, am_fenrir, am_adam, af_heart (женский) или смесь двух через запятую, например `am_michael,am_puck` — уникальный голос канала |
| `KOKORO_SPEED` | 1.05 | скорость речи (1.0 — обычная) |
| `TTS_ENGINE` | kokoro | kokoro или edge (запасной голос Microsoft; включается сам, если Kokoro сломается) |
| `GEMINI_MODEL` | gemini-flash-latest | модель Gemini |

## Музыка (по желанию)
Положите 2–5 треков `.mp3` без авторских прав (Фонотека YouTube) в `assets/music/` — агент подложит их тихо под голос.

## Что смотреть в аналитике (советы из гайда)
- Первые 5–7 видео могут набирать по 100–300 просмотров — это нормально, не бросайте.
- **CTR** (кликабельность обложки): если 2–3% — проблема в обложке/названии.
- Удержание в Shorts — цель 70%+.

## Локальная проверка
```
pip install -r requirements.txt
python agent/main.py --sample --dry-run --fake-voice   # без ключей, тихая озвучка
python agent/main.py --dry-run                         # настоящий сценарий из Gemini
```
Видео появится в папке `out/`.

## Файлы
- `agent/script.py` — тема, исследование, сценарий, проверка фактов (Gemini + Google Search)
- `agent/doodle.py` — Пенни, человечки и 50 иконок, нарисованные кодом
- `agent/render.py` — 9 типов сцен, анимация, субтитры, сборка видео
- `agent/audio.py` — озвучка (Kokoro, запасной edge-tts), звуки, музыка, выравнивание громкости
- `agent/thumb.py` — обложки
- `agent/upload.py` — загрузка на YouTube
- `state.json` — история тем и публикаций (создаётся сам)
