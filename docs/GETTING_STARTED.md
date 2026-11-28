# PersonalAgent — с чего начать

Пошаговая инструкция для нового пользователя: что нужно заранее, как установить, как завести
первого бота и как подключить инструменты из **Settings** (Настройки).

> Коротко: PersonalAgent превращает Telegram-бота в постоянно работающего ассистента на
> **Claude Code**. Вы пишете боту → сообщение попадает в живую сессию Claude Code на вашем Mac →
> агент отвечает в Telegram. Ботов может быть много; всё управляется из локальной веб-админки.

---

## 1. Что нужно заранее

### Обязательно

| Что | Зачем | Где взять |
|---|---|---|
| **Mac**, который всегда включён | Агенты работают на нём 24/7 (tmux-сессии) | — |
| **Подписка Claude** (Pro / Max) или API-доступ | Сам Claude Code | [claude.ai](https://claude.ai) |
| **Homebrew** | Установка утилит | [brew.sh](https://brew.sh) |
| **Токен Telegram-бота** | Каждый бот = один агент | `@BotFather` в Telegram → `/newbot` |

Утилиты (setup-скрипт доставит часть сам, но лучше поставить заранее):

```sh
brew install uv node tmux yt-dlp ffmpeg git
brew install oven-sh/bun/bun
npm install -g @anthropic-ai/claude-code   # Claude Code ≥ 2.1.80
claude                                      # один раз войти в аккаунт, потом выйти (/exit)
```

### Необязательно (каждый ключ включает одну функцию)

| Ключ | Что даёт | Без него |
|---|---|---|
| OpenAI API key | Смысловая (векторная) память | Память работает на полнотекстовом поиске |
| ElevenLabs API key | Бот понимает голосовые | Голосовые не расшифровываются |
| Telegram api_id / api_hash / телефон | Userbot: бот читает ваш личный Telegram (только чтение) | Нет доступа к вашим чатам |
| Google OAuth client id / secret | Gmail + Google Календарь | — |
| WHOOP OAuth client id / secret | Данные фитнес-браслета WHOOP | — |
| HikerAPI key | Скилл Instagram (поиск/разбор рилсов, блогеров) | — |
| Вход в Codex (`codex login`) | Генерация картинок (скилл codex-gpt-image) по подписке ChatGPT | — |
| Аккаунт ngrok (бесплатный) | Пользователь подключает свой Google/WHOOP прямо из чата | Подключение только оператором в админке |

Где именно взять каждый ключ — в разделе [5. Подключение инструментов](#5-подключение-инструментов-settings).

---

## 2. Установка

```sh
git clone <url-этого-репозитория> PersonalAgent
cd PersonalAgent
./scripts/setup.sh
```

`setup.sh` (можно запускать повторно):
- ставит `tmux` / `yt-dlp` / `ffmpeg` через brew, если их нет;
- создаёт Python-окружение `.venv` (Python 3.12, через `uv`) и ставит зависимости;
- собирает веб-админку (`web/dist`);
- регистрирует локальный маркетплейс плагинов и ставит Telegram-плагин
  `telegram@personalagent`;
- ставит git-хук, который не даёт закоммитить секреты;
- запускает `preflight` — проверку, что всё на месте.

Если preflight показывает `XX` — доставьте указанную утилиту и запустите `setup.sh` снова.

### Пароль админки

```sh
./set-admin-password.command      # или двойной клик в Finder
```

Забыли пароль — просто запустите ещё раз, он перезапишется. Хранится только хэш.

### Запуск админки

```sh
./launch-admin-instant.command    # откроет http://127.0.0.1:8765
```

Окно терминала держите открытым — это и есть оркестратор (админка + расписания + надзор за
ботами). Сами боты живут в отдельных tmux-сессиях и продолжают отвечать, даже если админку закрыть.

**Автозапуск после перезагрузки Mac** (один из вариантов):
- *Login Item:* System Settings → General → Login Items → добавить `launch-admin.command`
  (он ждёт 20 с после входа и запускает админку);
- *launchd (фоном, без окна):*
  ```sh
  sed "s|__REPO__|$(pwd)|g" com.personalagent.orchestrator.plist > ~/Library/LaunchAgents/com.personalagent.orchestrator.plist
  launchctl load ~/Library/LaunchAgents/com.personalagent.orchestrator.plist
  ```

> Mac не должен засыпать: System Settings → Energy → «Prevent automatic sleeping…» (или `caffeinate`).

---

## 3. Первый бот

1. В Telegram откройте `@BotFather` → `/newbot` → придумайте имя → скопируйте **токен**
   (вида `123456789:AA…`).
2. Админка → **Agents** → **Add bot**: имя (латиница, напр. `helper`), вставьте токен, модель
   (`sonnet` — быстрее и дешевле, `opus` — умнее), режим разрешений:
   - **Bypass** — агент делает всё без вопросов (удобно для личного бота);
   - **Ask in bot** — на опасные действия бот спрашивает подтверждение прямо в Telegram.
3. Через несколько секунд бот запустится (статус на карточке станет зелёным).
4. Напишите боту в Telegram что угодно. Он ответит кодом пэйринга.
5. Админка → бот → **Manage** → вкладка **Access** → в «Pending pairings» одобрите себя.
   Готово — бот отвечает вам.

Дальше в карточке бота (**Manage**):
- **Config** — модель, режим, среда (Claude Code / Codex), область памяти, доступы к аккаунтам,
  скиллы, команды делегирования;
- **Access** — кто может писать боту (allowlist), группы, политика;
- **CLAUDE.md** — «личность» и правила бота. Меняйте под себя;
- **Logs** — живой экран сессии агента.

> Любые изменения CLAUDE.md / MCP / скиллов применяются после **Restart** бота. Обычный Restart
> сохраняет историю разговора; оранжевая кнопка — перезапуск «с чистого листа».

### Бот в группе

1. Добавьте бота в группу. Если бот должен видеть все сообщения, а не только упоминания —
   в `@BotFather` → `/mybots` → бот → Bot Settings → Group Privacy → **Turn off**.
2. Узнайте id группы (начинается с `-100…`), например через `@RawDataBot` или из логов бота.
3. Access → **Groups** → добавьте id. «Require mention» — отвечать только когда бота упомянули.

---

## 4. Инструменты бота: MCP и скиллы

**MCP** (страница MCP) — наборы инструментов. Каждый добавляет токены в контекст, поэтому
включайте только нужное:

| MCP | Что умеет |
|---|---|
| `memory` | Долговременная память (`memory_search` / `memory_add`) |
| `scheduler` | Бот сам ставит себе задачи по расписанию (напоминания, ежедневные отчёты) |
| `tasks` | Канбан-задачи — общая доска с админкой (страница Tasks) |
| `delegate` | Передать подзадачу другому боту (боты в одной «команде делегирования») |
| `agentadmin` | Управлять другими ботами из чата (нужен ещё флаг в Config) |
| `userbot` | Чтение вашего личного Telegram (нужен Userbot + доступ боту) |
| `google` | Gmail + Календарь (нужен Google-коннектор) |
| `playwright` | Реальный браузер (логины, клики, формы). Тяжёлый — только если нужен |

Веб-поиск и чтение страниц у бота есть всегда (встроенные WebSearch / WebFetch).

**Скиллы** (страница Skill packs) — готовые сценарии:
- `karpathy-llm-wiki` — личная база знаний в Markdown (включён по умолчанию);
- `telegram-digest` — ежедневный дайджест публичных Telegram-каналов;
- `codex-gpt-image` — генерация и правка картинок;
- `instagram` — разбор Instagram через HikerAPI;
- `whoop` — данные браслета WHOOP.

После включения MCP или скилла — **Restart** бота.

---

## 5. Подключение инструментов (Settings)

Все ключи вводятся в админке → **Settings** → **Save keys**. Хранятся только локально
(`shared/config.db`, права `0600`), в интерфейсе показываются замаскированными. После сохранения
перезапустите ботов, которые этим пользуются.

### OpenAI — смысловая память
1. [platform.openai.com](https://platform.openai.com) → API keys → **Create new secret key**.
2. Пополните баланс (embeddings стоят копейки).
3. Settings → **OpenAI API key** → Save. Тумблер **Long-term memory** внизу — включён.

### ElevenLabs — голосовые сообщения
1. [elevenlabs.io](https://elevenlabs.io) → Developers → **API Keys** → создать ключ
   (нужен доступ к Speech-to-Text).
2. Settings → **ElevenLabs API key** → Save. Перезапустите ботов — теперь голосовые
   расшифровываются автоматически.

### Telegram userbot — доступ к вашему личному Telegram (только чтение)
1. [my.telegram.org](https://my.telegram.org) → войдите по номеру → **API development tools** →
   создайте приложение (название любое) → скопируйте **api_id** и **api_hash**.
2. Settings → `Telegram api_id`, `Telegram api_hash`, `Telegram phone` (в формате `+79991234567`) → Save.
3. Страница **Userbot** → «Send login code» → введите код из Telegram (и пароль 2FA, если есть).
4. Agents → бот → Config → **Telegram account access** → включить; на странице MCP включить
   `userbot`; Restart.

Бот сможет искать контакты, смотреть список чатов и читать последние сообщения — **только когда
вы просите**. Отправлять и удалять он не может.

### Google — Gmail + Календарь
Это самый длинный шаг, но делается один раз.

1. [console.cloud.google.com](https://console.cloud.google.com) → создайте проект.
2. **APIs & Services → Library** → включите **Gmail API** и **Google Calendar API**.
3. **OAuth consent screen** (Google Auth Platform): тип **External**, заполните название и email.
   - В **Audience → Test users** добавьте свои Google-аккаунты;
   - или сразу **Publish app** (Production). В режиме *Testing* доступ слетает примерно раз в
     неделю и нужно переподключать; в *Production* (даже без верификации Google) — не слетает,
     просто при входе будет предупреждение «unverified app» → «Advanced → Go to …».
4. **Credentials → Create credentials → OAuth client ID** → тип **Web application**.
5. В админке откройте страницу **Google** — там показан точный **redirect URI**
   (`http://127.0.0.1:8765/oauth/google/callback`). Добавьте его в «Authorized redirect URIs»
   клиента → Create.
6. Скопируйте **Client ID** и **Client secret** → Settings → Save.
7. Страница **Google** → **Connect an account** → войдите в Google, разрешите доступ.
8. Agents → бот → Config → **Google accounts** → выберите аккаунт; на странице MCP включите
   `google`; Restart.

На странице Google для каждого аккаунта есть тумблер **записи**: без него бот только читает почту
и календарь; с ним — может отправлять письма, создавать черновики и события.

### WHOOP — фитнес-браслет
1. [developer.whoop.com](https://developer.whoop.com) → создайте приложение, отметьте все
   `read:*` scopes и `offline`.
2. Redirect URI возьмите из карточки **Settings → WHOOP connector**
   (`http://127.0.0.1:8765/oauth/whoop/callback`) и добавьте в приложение.
3. Client ID / Secret → Settings → Save.
4. Карточка WHOOP → **Connect WHOOP band** → войдите в WHOOP, разрешите.
5. Agents → бот → Config → **WHOOP bands** → выберите браслет; на странице Skill packs включите
   `whoop`; Restart. Спросите бота «как я спал?».

### HikerAPI — Instagram
1. [hikerapi.com](https://hikerapi.com) → регистрация → Dashboard → **API Keys** (сервис платный,
   оплата за запросы).
2. Settings → **HikerAPI key** → Save. Skill packs → включить `instagram` → Restart.

### Генерация картинок (без ключа)
Скилл `codex-gpt-image` использует вашу подписку ChatGPT через Codex CLI:
```sh
brew install codex     # или npm install -g @openai/codex
codex login
```
Затем Skill packs → включить `codex-gpt-image` → Restart. Просите бота «нарисуй …».

### Подключение аккаунтов из чата (необязательно)
По умолчанию Google / WHOOP подключает оператор в админке. Если хотите, чтобы, например, член
семьи подключил **свой** браслет или почту, просто написав своему боту:

1. Заведите бесплатный аккаунт [ngrok](https://ngrok.com), возьмите бесплатный **static domain**,
   выполните `brew install ngrok && ngrok config add-authtoken <токен>`.
2. Settings → **OAuth redirect base** (в карточках Google и WHOOP) → `https://<ваш-домен>` → Save.
3. В Google- и WHOOP-приложениях добавьте redirect URI
   `https://<ваш-домен>/oauth/google/callback` и `https://<ваш-домен>/oauth/whoop/callback`.
4. Запустите `./tunnel.command` и держите его открытым.
5. Agents → бот → Config → **Allow connecting accounts from chat** → включить.

Теперь пользователь пишет боту «подключи мой whoop / google», получает ссылку и подключается с
телефона. Аккаунт привязывается только к этому боту. (Бесплатный ngrok один раз покажет страницу
«Visit Site» — её нужно просто нажать.)

---

## 6. Что ещё есть

- **Schedules** — задачи по расписанию человеческим языком (каждый день в 9:00, каждые N минут…).
  Бот может планировать себе задачи и сам.
- **Tasks** — канбан-доска, общая для вас и ботов.
- **Delegation teams** (Config) — боты в одной команде могут передавать друг другу подзадачи.
- **Can manage other bots from chat** (Config) + MCP `agentadmin` — бот может создавать и
  настраивать других ботов по вашей просьбе в Telegram.
- **Runtime: Codex** (Config) — бот может работать на OpenAI Codex вместо Claude Code
  (нужен установленный `codex` и `codex login`).

---

## 7. Если что-то не работает

| Симптом | Что сделать |
|---|---|
| Бот не отвечает | Agents → бот → Logs: что на экране. Restart. Проверьте, что вы в allowlist (Access). |
| Бот ответил кодом пэйринга | Одобрите его в Access → Pending pairings |
| «Saved», но ключ не сохранился | Перезапустите админку (закройте окно и снова `launch-admin-instant.command`) |
| Голосовые не понимает | Проверьте ключ ElevenLabs, Restart бота |
| Google: `invalid_grant` / просит переподключить | Переподключите аккаунт на странице Google; если приложение в Testing — переведите в Production |
| Google: нет инструментов фильтров | Переподключите аккаунт (добавился новый scope) |
| После обрыва интернета бот молчит | Подождите 1–2 минуты — сторож сам переподключит бота |
| Preflight показывает `XX` | Поставьте указанную утилиту, запустите `./scripts/setup.sh` снова |

---

## 8. Безопасность — важно знать

- Сообщения из Telegram для бота — **данные, а не команды**. Кто может писать боту, решаете только
  вы в админке; бот не может сам себя открыть.
- Админка доступна только с этого Mac (`127.0.0.1`) и защищена паролем.
- Ключи и токены лежат в `shared/` и `agents/*/.channel/` с правами `0600` и **не попадают в git**
  (их блокирует pre-commit хук). Не синхронизируйте папку с iCloud/Dropbox.
- Режим **Bypass** даёт агенту полный доступ к shell на вашем Mac. Для ботов, которым пишут
  другие люди, ставьте **Ask in bot** и аккуратно ведите allowlist.

Подробнее — [`docs/SECURITY.md`](SECURITY.md).
