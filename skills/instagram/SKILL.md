---
name: instagram
description: "Instagram через HikerAPI — поиск рилсов/каруселей/блогеров по теме, разбор поста/Reel/карусели (метрики, подпись, музыка, комментарии), анализ профиля блогера, похожие блогеры, посты пользователя, скачивание медиа. Используй ВСЕГДА когда в сообщении есть: 'Instagram', 'Инста', 'инст', 'Reel', 'рилс', 'карусель', 'блогер', 'залайкан', 'залётн', либо ссылка instagram.com/. WebSearch/WebFetch для Instagram бесполезны (Google не индексирует ленту) — данные только через HikerAPI."
---

# Instagram (через HikerAPI)

Разбор Instagram-контента. **Единственный источник данных — враппер `ig.py`** (он ходит в HikerAPI и
отдаёт компактный markdown, не сырой JSON). Запускай его так (из воркспейса бота):

```bash
../../.venv/bin/python .claude/skills/instagram/scripts/ig.py <подкоманда> [опции]
```

Ключ HikerAPI читается автоматически из админских настроек (Settings → HikerAPI key) — печатать его не нужно.

## Жёсткие правила

- **WebSearch / WebFetch для Instagram НЕ использовать** — Google не индексирует ленту Instagram, веб
  отдаст мусор. Только `ig.py`. Если враппер не вернул нужного — честно скажи «данных нет/недостаточно».
- **НИКОГДА не читай `data/instagram/cache/`** — там сырые JSON по 500-700 КБ, забьют контекст. Читай
  только stdout враппера. Нужно копнуть сырой ответ — `jq` или `python -c "import json;..."` по точному
  пути, не загружая файл целиком.

## Подкоманды

```bash
# Поиск
ig.py search-reels "тема"
ig.py search-bloggers "тема" --enrich        # --enrich обязателен для follower_count
ig.py search-top "тема" --pages 3
ig.py search-hashtag wildberries --clips-only

# Пост / Reel
ig.py post https://instagram.com/p/CODE/      # метрики, caption, video_url, music, ER
ig.py post-comments https://instagram.com/p/CODE/    # топ-комментарии
ig.py post-track https://instagram.com/p/CODE/       # инфа о музыке/звуке

# Профиль и посты
ig.py profile @username --with-clips
ig.py related-bloggers @username --enrich
ig.py user-posts @username --type carousels   # тип: all | carousels | photos | videos
ig.py user-posts @username --type all --limit 30 --pages 5

# Скачивание медиа (для разбора карусели/видео)
ig.py download <media_url> --out data/instagram/posts/<code>/media/slide_01.jpg
ig.py download <video_url> --out data/instagram/posts/<code>/media/video.mp4 --extract-audio
```

Общие опции: `--format md|json`, `--no-save` (не сохранять находку), `--no-cache`.
(Полный путь к скрипту опускаю выше для краткости — подставляй `../../.venv/bin/python .claude/skills/instagram/scripts/ig.py`.)

## Триггеры → подкоманда

| Что прислал/сказал пользователь | Подкоманда |
|---|---|
| Ссылка `instagram.com/p/<code>/` или `/reel/<code>/` | `post` |
| Ссылка `instagram.com/<username>/` или `@username` | `profile --with-clips` |
| «карусели у @user», «что постит @user», «посты пользователя» | `user-posts @user --type carousels` |
| «все посты @user» | `user-posts @user --type all` |
| «найди рилсы про X», «что в инсте про X» | `search-reels "X"` |
| «найди блогеров про X», «кто снимает про X» | `search-bloggers "X" --enrich` |
| «топ по теме X», «что популярного про X» | `search-top "X" --pages 3` |
| «самые залайканные карусели по X» | `search-top "X" --pages 5` → фильтр `media_type=8`, сорт `like_count` desc |
| «самые залайканные рилсы про X» | `search-reels "X" --pages 5` → сорт `like_count` desc |
| «по хэштегу #X» | `search-hashtag X` (`--clips-only` если «только рилсы») |
| «похожие на @user» | `related-bloggers @user --enrich` |
| «какие комменты», «что обсуждают» + ссылка | `post-comments` |
| «какая музыка», «трендовый ли звук» + ссылка | `post-track` |

Триггер неоднозначный → задай пользователю короткий уточняющий вопрос.

## Углублённый разбор

Включается на «разберись детально / проанализируй внимательно / копни глубже» + ссылка.

**Reel / видео:**
1. `ig.py post <url>` → метрики, caption, `video_url`, `video_duration`, music.
2. `ig.py post-comments <url>` → топ-комментарии.
3. Видео для речи: `ig.py download <video_url> --out data/instagram/posts/<code>/media/video.mp4 --extract-audio`
   (нужен `ffmpeg`; если его нет — скажи, что для транскрипции нужно установить ffmpeg, остальное разбери без речи).
4. Собери разбор: **Хук** (первые 3 сек) · **Скрипт** (структура подачи) · **CTA** · **Звук** (оригинал/тренд)
   · **Что обсуждают в комментариях** · **Что можно перенять**. Сохрани в `data/instagram/posts/<code>/analysis.md`.

**Карусель:**
1. `ig.py post <url>` → `carousel_items[]` со ссылками слайдов.
2. Скачай каждый слайд: `ig.py download <image_url> --out data/instagram/posts/<code>/media/slide_NN.jpg`.
3. Прочитай слайды через **Read** (ты видишь изображения нативно).
4. `ig.py post-comments <url>` → топ. Разбор: Слайд-1 (хук) · нарратив по слайдам · CTA-слайд · подпись · реакция.

**Профиль (что заходит):**
1. `ig.py profile @user --with-clips --limit-clips 24`.
2. Раздели рилсы на «залётные» (ER/просмотры выше медианы) и «не зашедшие», сравни темы/хуки/звуки.
3. Досье → `data/instagram/bloggers/<username>.md` (ниша, топ-темы, паттерны залётных, гипотезы, 3 лучших рилса).

**«Найди залётных блогеров»:** `search-bloggers --enrich` сортирует по `follower_count`. Для «залётных» возьми
список, по каждому `profile --with-clips`, посчитай отношение `play_count / follower_count` за ~12 рилсов —
топ по этому показателю и есть «зашедшие в нише». (ER в выводе `post` считается как `(likes+comments+reshares)/plays`.)

## Хранение

```
data/instagram/
  bloggers/<username>.md                 досье на блогера
  posts/<code>/post.md, comments.md, track.md, analysis.md, media/
  searches/YYYY-MM-DD__<cmd>__<topic>.md результаты поисков
  cache/                                 сырые JSON — НЕ читать
  usage.log                              лог вызовов API
```
По умолчанию всё сохраняется; `--no-save` если не нужно.

## Ответ пользователю (Telegram MarkdownV2)

Отвечаешь в Telegram сам. Коротко (5-15 строк): топ-3 рилса / сводка профиля / тезисы. Подробный разбор —
в файле, дай относительную ссылку `` `data/instagram/posts/<code>/analysis.md` ``.

- `*жирный*` — метрики, имена блогеров, ключевые инсайты; `_курсив_` — пометки/гипотезы;
  `` `код` `` — `@username`, shortcode, значения метрик, хэштеги; `>цитата` — главный вывод;
  `**>текст||` — раскрывающийся детальный разбор; `[текст](url)` — ссылка на пост/профиль.
- Экранируй спецсимволы `\`: `_ * [ ] ( ) ~ \` # + - = | { } . !`. Метрики `1.2M` → `1\.2M`, `ER 3.5%` → `ER 3\.5%`.

## Ошибки

- **404** — пост/профиль удалён или приватный → скажи об этом.
- **401/403** — ключ невалиден / кончились кредиты → попроси оператора проверить HikerAPI в Settings.
- **429** — rate limit, подожди и повтори.
- **`ffmpeg not found`** — извлечение аудио недоступно; разбирай видео без транскрипции, скажи про ffmpeg.
