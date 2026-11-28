import { createContext, useCallback, useContext, useState, type ReactNode } from 'react'

export type Lang = 'en' | 'ru'

// English strings are the source/keys. RU provides overrides; anything missing
// falls back to the English literal, so the UI never breaks on a missing key.
const RU: Record<string, string> = {
  // header / nav
  admin: 'админка',
  Agents: 'Агенты',
  Schedules: 'Расписания',
  Userbot: 'Telegram-аккаунт',
  Settings: 'Настройки',
  Help: 'Инструкции',
  Language: 'Язык',
  // auth
  'Enter the admin password to continue.': 'Введите пароль администратора, чтобы продолжить.',
  Password: 'Пароль', 'Remember me for 30 days': 'Запомнить на 30 дней', 'Log in': 'Войти',
  'No admin password is set yet. Set one in the terminal, then reload:':
    'Пароль администратора ещё не задан. Задай его в терминале и обнови страницу:',
  Reload: 'Обновить',
  'Skill packs': 'Скилл-паки',
  'Reusable skills under skills/. Add the bots that should have each skill (applies after the bot restarts).':
    'Переиспользуемые навыки из skills/. Добавь ботов, которым нужен навык (применится после перезапуска бота).',
  'Enabled for bots': 'Включён у ботов', 'click to pick a bot…': 'нажми, чтобы выбрать бота…',
  'No skills found in skills/.': 'В skills/ навыков не найдено.',
  'MCP servers': 'MCP-серверы',
  'Toggle which MCP servers each bot loads. Weight ≈ tokens its tool definitions add to context. Applies after the bot restarts.':
    'Включай/выключай MCP-серверы для каждого бота. Вес ≈ токены определений инструментов в контексте. Применяется после перезапуска бота.',
  'What each MCP does': 'Что делает каждый MCP',
  'Restart to apply': 'Перезапустить',
  Default: 'По умолчанию', '{n} bots': 'ботов: {n}', 'No bots yet.': 'Ботов пока нет.',
  // tasks / kanban
  Tasks: 'Задачи',
  'Shared task board — bots and you edit the same tasks. Drag a card to change status.':
    'Общая доска задач — боты и ты правите одни и те же задачи. Перетащи карточку, чтобы сменить статус.',
  'Add task': 'Добавить задачу', 'All bots': 'Все боты',
  Open: 'Открыто', 'In progress': 'В работе', Blocked: 'Заблокировано', 'In review': 'На проверке', Done: 'Готово',
  Title: 'Заголовок', 'Due (optional)': 'Срок (необязательно)', Detail: 'Описание',
  'Add note': 'Добавить заметку', 'a note…': 'заметка…', 'No notes yet.': 'Заметок пока нет.',

  // common
  Start: 'Запустить', Stop: 'Остановить', Restart: 'Перезапустить', Delete: 'Удалить',
  Fresh: 'Чистый', 'Restart (keeps conversation)': 'Перезапуск (диалог продолжится)',
  'Restart fresh (clean context)': 'Перезапуск с чистым контекстом',
  'Restart {name} with a CLEAN context? The current conversation is discarded.':
    'Перезапустить {name} с ЧИСТЫМ контекстом? Текущий диалог будет сброшен.',
  Manage: 'Управление', Save: 'Сохранить', Add: 'Добавить', Cancel: 'Отмена',
  Remove: 'Убрать', Refresh: 'Обновить', Send: 'Отправить', Edit: 'Изменить',
  Pause: 'Пауза', Resume: 'Возобновить', Approve: 'Одобрить', 'Loading…': 'Загрузка…',
  none: 'нет', Create: 'Создать',
  Config: 'Конфиг', Access: 'Доступ', Logs: 'Логи',

  // agents
  'Each bot is its own always-on Claude Code workspace.':
    'Каждый бот — это свой постоянно работающий воркспейс Claude Code.',
  'Add bot': 'Добавить бота',
  'No bots yet — click Add bot to connect one.':
    'Ботов пока нет — нажмите «Добавить бота», чтобы подключить.',
  ready: 'готов', starting: 'запускается', confirming: 'подтверждение',
  exited: 'остановлен', stopped: 'остановлен',
  bypass: 'без подтв.', 'ask in bot': 'спрашивать',
  'no token': 'нет токена',
  'Add a Telegram bot': 'Добавить Telegram-бота',
  'Create a bot in @BotFather and paste its token. A new agent workspace is scaffolded automatically.':
    'Создайте бота в @BotFather и вставьте токен. Воркспейс агента создастся автоматически.',
  Name: 'Имя', 'Bot token': 'Токен бота', Model: 'Модель', Permissions: 'Разрешения',
  'Latin letters, digits, - and _ (auto-formatted) — used as the workspace id.':
    'Латинские буквы, цифры, - и _ (форматируется автоматически) — используется как id воркспейса.',
  'Bypass (no prompts)': 'Без подтверждений', 'Ask in bot': 'Спрашивать в боте',
  'Changes apply on next Restart.': 'Изменения применятся после перезапуска.',
  'default model': 'модель по умолчанию',
  'Codex model': 'Модель Codex', 'Codex default': 'По умолчанию Codex',
  'Leave empty for the default from ~/.codex/config.toml': 'Пусто — модель по умолчанию из ~/.codex/config.toml',
  'Switching the runtime starts a new conversation on the next Restart (memory, tasks, skills and MCP carry over).': 'Смена движка начнёт новый диалог после перезапуска (память, задачи, скиллы и MCP сохранятся).',
  "Codex can't ask in Telegram: “ask” = workspace sandbox, no prompts": 'Codex не умеет спрашивать в Telegram: «спрашивать» = песочница папки агента без подтверждений',
  'Sandboxed': 'Песочница',
  'Permission mode': 'Режим разрешений', 'Memory scope': 'Память (доступ)',
  Skills: 'Навыки', 'Adds/removes the skill files; applies on next Restart.': 'Добавляет/убирает файлы навыка; применится после перезапуска.',
  'Own messages only': 'Только свои сообщения', 'Team agents': 'Агенты моей команды', 'All agents': 'Все агенты',
  'Scope of the memory_search tool. Not a hard isolation boundary — a bypassPermissions bot has shell access.':
    'Область инструмента memory_search. Не жёсткая граница изоляции — bypassPermissions-бот имеет доступ к shell.',
  'Telegram account access': 'Доступ к Telegram-аккаунту',
  'Agent-to-agent delegation': 'Делегирование между ботами',
  'Delegation teams': 'Команды делегирования',
  'Bots in the same team can delegate to each other. Empty = out of delegation.':
    'Боты в одной команде могут делегировать друг другу. Пусто = бот вне делегирования.',
  'team name, Enter': 'название команды, Enter',
  "Lets this bot read {acct}'s Telegram account (read-only). Off = no access — recommended for shared / group bots.":
    'Даёт этому боту читать Telegram-аккаунт {acct} (только чтение). Выкл = нет доступа — рекомендуется для общих/групповых ботов.',
  'No Telegram account connected — connect one in the Userbot tab.':
    'Аккаунт Telegram не подключён — подключите на вкладке «Telegram-аккаунт».',
  'set: {hint}': 'задано: {hint}', 'not set': 'не задано',
  'replace token…': 'заменить токен…', Notes: 'Заметки', 'Save config': 'Сохранить настройки',
  'Delete agent {name}? (workspace files kept)':
    'Удалить агента {name}? (файлы воркспейса останутся)',

  // access
  'DM policy': 'Политика личных сообщений',
  'Allowed user IDs': 'Разрешённые user ID', 'Add user ID': 'Добавить user ID',
  'numeric id': 'числовой id', Groups: 'Группы',
  "Add the bot to a Telegram group, then add the group's id (negative, starts with -100). “Require mention” = the bot only responds when @mentioned or replied to.":
    'Добавьте бота в группу, затем впишите её id (отрицательный, начинается с -100). «Только по упоминанию» = бот отвечает только когда его @упомянули или ответили на его сообщение.',
  'Require mention': 'Только по упоминанию', 'Group id': 'ID группы',
  'mention only': 'по упоминанию', 'all messages': 'все сообщения', 'no groups': 'групп нет',
  'Pending pairings': 'Ожидают подтверждения', 'sender {id}': 'отправитель {id}',

  // persona / logs
  'Save CLAUDE.md': 'Сохранить CLAUDE.md',
  'Auto-refresh': 'Авто-обновление', 'Inject a prompt': 'Отправить промпт в сессию',
  'Keys': 'Клавиши', 'Up': 'Вверх', 'Down': 'Вниз', 'Left': 'Влево', 'Right': 'Вправо',
  'Enter': 'Enter', 'Space': 'Пробел', 'Backspace': 'Backspace',
  'type a message to the session…': 'введите сообщение для сессии…', '(no output)': '(нет вывода)',

  // schedules
  'Recurring prompts delivered to an agent. Agents can schedule themselves too.':
    'Повторяющиеся промпты для агента. Агент может ставить задачи и сам.',
  'Add schedule': 'Добавить расписание', 'No schedules yet.': 'Расписаний пока нет.',
  Agent: 'Агент', When: 'Когда', 'Next run': 'След. запуск', Prompt: 'Промпт',
  Status: 'Статус', Actions: 'Действия', paused: 'на паузе', active: 'активно',
  'Edit schedule': 'Изменить расписание', 'Save changes': 'Сохранить изменения',
  Repeat: 'Повтор',
  'Every day': 'Каждый день', 'Every week': 'Каждую неделю', 'Every month': 'Каждый месяц',
  'Every N minutes': 'Каждые N минут', 'Every N hours': 'Каждые N часов',
  'Once (a specific time)': 'Один раз (в заданное время)', 'Advanced (cron)': 'Продвинуто (cron)',
  Monday: 'Понедельник', Tuesday: 'Вторник', Wednesday: 'Среда', Thursday: 'Четверг',
  Friday: 'Пятница', Saturday: 'Суббота', Sunday: 'Воскресенье',
  'Day of week': 'День недели', 'Day of month': 'День месяца', Time: 'Время',
  'Date & time': 'Дата и время', 'Cron expression': 'Cron-выражение',
  'min hour day month weekday': 'мин час день месяц день_недели',
  'Prompt (sent to the agent when it fires)': 'Промпт (отправляется агенту при срабатывании)',
  'Description (optional)': 'Описание (необязательно)',
  'Every day at {t}': 'Каждый день в {t}', 'Every week on {d} at {t}': 'Каждую неделю в {d} в {t}',
  'Every month on day {n} at {t}': 'Каждый месяц {n}-го в {t}',
  'Every {n} minutes': 'Каждые {n} минут', 'Every {n} hours': 'Каждые {n} часов',
  'Once at {t}': 'Один раз в {t}', 'Pick a date & time': 'Выберите дату и время',
  'Cron: {c}': 'Cron: {c}',
  'Daily at {t}': 'Ежедневно в {t}', 'Weekly · {d} at {t}': 'Еженедельно · {d} в {t}',
  'Monthly · day {n} at {t}': 'Ежемесячно · {n}-го в {t}',
  'Every {n} min': 'Каждые {n} мин', 'Every {n} hour': 'Каждый {n} ч', 'Every {n} hours_short': 'Каждые {n} ч',
  'Once · {t}': 'Один раз · {t}',

  // userbot
  'Your personal Telegram account — read-only access for agents you authorize.':
    'Ваш личный Telegram-аккаунт — доступ только на чтение для агентов, которым вы разрешите.',
  'Not configured': 'Не настроено',
  'Set telegram_api_id, telegram_api_hash and telegram_phone in Settings first.':
    'Сначала задайте telegram_api_id, telegram_api_hash и telegram_phone в «Настройках».',
  Connected: 'Подключено', 'Log out': 'Выйти',
  'Request code': 'Запросить код', 'Telegram sends a code': 'Telegram пришлёт код',
  'Telegram will send a login code to your app.': 'Telegram пришлёт код входа в ваше приложение.',
  'Send login code': 'Отправить код', 'Enter code': 'Ввести код',
  'From your Telegram app': 'Из приложения Telegram', 'Login code': 'Код входа',
  'Submit code': 'Отправить код', '2FA password': 'Пароль 2FA',
  'If your account has one': 'Если он у вас есть', '2FA cloud password': 'Облачный пароль 2FA',
  'Submit password': 'Отправить пароль', 'Logged in.': 'Вход выполнен.',
  "Read-only — agents can search contacts and read chats, never send or delete. Grant access per-agent under each agent's Config → Userbot access.":
    'Только чтение — агенты могут искать контакты и читать чаты, но не отправлять и не удалять. Доступ выдаётся каждому боту отдельно: Config → Доступ к Telegram-аккаунту.',

  // settings
  'API keys': 'API-ключи',
  'API keys and feature flags. Keys are stored locally (0600) and never shown in full.':
    'API-ключи и опции. Ключи хранятся локально (0600) и никогда не показываются целиком.',
  'OpenAI API key': 'Ключ OpenAI', 'Embeddings for semantic memory': 'Эмбеддинги для семантической памяти',
  'ElevenLabs API key': 'Ключ ElevenLabs', 'Voice-message transcription': 'Расшифровка голосовых',
  'Telegram api_id': 'Telegram api_id', 'Telegram api_hash': 'Telegram api_hash',
  'Telegram phone': 'Телефон Telegram',
  'Userbot (from my.telegram.org)': 'Для userbot (с my.telegram.org)',
  'Userbot account phone (+countrycode)': 'Телефон аккаунта (+код страны)',
  Configured: 'Задано', 'Not set': 'Не задано', 'Save keys': 'Сохранить ключи',
  'enter to set / replace': 'введите, чтобы задать/заменить',
  Features: 'Функции', 'Long-term memory': 'Долговременная память',
  'Agents store and recall conversations': 'Агенты сохраняют и вспоминают переписку',
  Updated: 'Обновлено', Saved: 'Сохранено',

  // help
  'What this is': 'Что это',
  'PersonalAgent connects Telegram bots to Claude Code. Each bot is an always-on agent with memory, tools, scheduling and (optionally) read access to your Telegram account. Configure everything here.':
    'PersonalAgent связывает Telegram-ботов с Claude Code. Каждый бот — постоянно работающий агент с памятью, инструментами, расписаниями и (по желанию) доступом к вашему Telegram-аккаунту. Всё настраивается здесь.',
  'Go to': 'Перейти',
  'First steps': 'Первые шаги',
  '0. Before this page: run ./scripts/setup.sh, log in to Claude Code once (run claude in a terminal), and set the admin password with ./set-admin-password.command.':
    '0. До этой страницы: запустите ./scripts/setup.sh, один раз войдите в Claude Code (команда claude в терминале) и задайте пароль админки через ./set-admin-password.command.',
  '1. In Settings, add your OpenAI key (semantic memory) and ElevenLabs key (voice messages). Both are optional — see “Where to get the keys” below.':
    '1. В «Настройках» добавьте ключ OpenAI (смысловая память) и ElevenLabs (голосовые). Оба необязательны — см. «Где взять ключи» ниже.',
  '2. In Telegram, create a bot with @BotFather (/newbot) and copy its token.':
    '2. В Telegram создайте бота через @BotFather (/newbot) и скопируйте токен.',
  '3. In Agents → Add bot, give the bot a name and paste the token — it starts itself within a few seconds.':
    '3. В «Агентах» → «Добавить бота» задайте имя и вставьте токен — бот запустится сам через несколько секунд.',
  '4. Message the bot in Telegram, then approve the pairing in that bot’s Access tab. From now on it answers you.':
    '4. Напишите боту в Telegram и одобрите пэйринг во вкладке «Доступ» этого бота. Дальше он отвечает вам.',
  '5. In MCP, enable the tool sets the bot needs; in Skill packs, the skills. Restart the bot to apply.':
    '5. В «MCP» включите нужные боту наборы инструментов, в «Скилл-паках» — скиллы. Перезапустите бота, чтобы применить.',
  '6. (Optional) Connect your Telegram account in the Userbot tab and enable access per bot.':
    '6. (Опц.) Подключите свой Telegram-аккаунт во вкладке «Telegram-аккаунт» и включите доступ нужным ботам.',
  '7. (Optional) Connect Google / WHOOP and assign accounts per bot — see Connectors below.':
    '7. (Опц.) Подключите Google / WHOOP и назначьте аккаунты ботам — см. «Коннекторы» ниже.',
  'Where to get the keys (Settings)': 'Где взять ключи (Настройки)',
  'Everything is optional: a bot works without any key. Each key unlocks one feature. Keys are stored only on this Mac.':
    'Всё необязательно: бот работает и без ключей. Каждый ключ включает одну функцию. Ключи хранятся только на этом Mac.',
  ' — platform.openai.com → API keys. Semantic (vector) memory. Without it memory still works with plain full-text search.':
    ' — platform.openai.com → API keys. Смысловая (векторная) память. Без него память работает на обычном полнотекстовом поиске.',
  ' — elevenlabs.io → Developers → API keys. Transcribes voice messages so the bot understands them.':
    ' — elevenlabs.io → Developers → API keys. Расшифровка голосовых, чтобы бот их понимал.',
  ' — my.telegram.org → API development tools (create an app). Needed only for the Userbot: then log in on the Userbot page with the code Telegram sends you.':
    ' — my.telegram.org → API development tools (создайте приложение). Нужно только для userbot: затем войдите на странице «Telegram-аккаунт» по коду из Telegram.',
  ' — console.cloud.google.com: create a project, enable Gmail API + Google Calendar API, set up the OAuth consent screen (add yourself as a test user), then Credentials → OAuth client ID → type “Web application”. Register the redirect URI shown on the Google page.':
    ' — console.cloud.google.com: создайте проект, включите Gmail API + Google Calendar API, настройте OAuth consent screen (добавьте себя в test users), затем Credentials → OAuth client ID → тип «Web application». Зарегистрируйте redirect URI со страницы Google.',
  ' — developer.whoop.com → create an app with the read scopes; register the redirect URI shown on the Settings → WHOOP card.':
    ' — developer.whoop.com → создайте приложение с read-скоупами; зарегистрируйте redirect URI из карточки «Настройки → WHOOP».',
  ' — hikerapi.com → Dashboard → API Keys (paid). Used by the Instagram skill.':
    ' — hikerapi.com → Dashboard → API Keys (платно). Нужен скиллу Instagram.',
  'Image generation': 'Генерация картинок',
  ' — no key: the codex-gpt-image skill uses your ChatGPT login via the Codex CLI (run codex login once on this Mac).':
    ' — без ключа: скилл codex-gpt-image использует ваш вход ChatGPT через Codex CLI (один раз выполните codex login на этом Mac).',
  'After saving a key, restart the bots that use it. The bot token itself is set per bot in Agents, not here.':
    'После сохранения ключа перезапустите ботов, которые им пользуются. Токен самого бота задаётся в «Агентах», не здесь.',
  'Add Telegram bots, choose runtime (Claude Code or Codex), model and permission mode, control who can message them (allowlist + groups), assign Google/WHOOP accounts, set delegation teams, edit each bot’s CLAUDE.md persona, and watch live logs.':
    'Добавляйте Telegram-ботов, выбирайте среду (Claude Code или Codex), модель и режим разрешений, управляйте тем, кто может им писать (allowlist + группы), назначайте аккаунты Google/WHOOP, задавайте команды делегирования, редактируйте CLAUDE.md каждого бота и смотрите живые логи.',
  'Toggle reusable skills per bot: knowledge wiki, Telegram digest, image generation, Instagram (HikerAPI) and the WHOOP fitness skill. Enable a skill, then restart the bot to load it.':
    'Включайте переиспользуемые скиллы для каждого бота: вики-знаний, Telegram-дайджест, генерация картинок, Instagram (HikerAPI) и скилл WHOOP. Включил скилл → перезапусти бота, чтобы он загрузился.',
  'Choose which MCP servers (tool sets) each bot loads: memory, scheduler, tasks, delegate, agentadmin, userbot, google, playwright. Each adds tokens to the context — enable only what the bot needs, then restart it.':
    'Выбирайте, какие MCP-серверы (наборы инструментов) загружает каждый бот: memory, scheduler, tasks, delegate, agentadmin, userbot, google, playwright. Каждый добавляет токены в контекст — включайте только нужное и перезапускайте бота.',
  'A shared Kanban board (open / in progress / blocked / review / done) that bots and you both edit. A bot sets “review” when it finishes; you drag it to “done”.':
    'Общая канбан-доска (открыто / в работе / заблокировано / на проверке / готово), которую правите и вы, и боты. Бот ставит «на проверке», когда закончил; вы перетаскиваете в «готово».',
  'Connect Gmail + Calendar accounts and assign each to specific bots. Bots read/triage mail and manage calendar events (write toggled per account).':
    'Подключайте аккаунты Gmail + Календарь и назначайте каждый конкретным ботам. Боты читают/сортируют почту и ведут события календаря (запись — тумблером на аккаунт).',
  'API keys — OpenAI (memory), ElevenLabs (voice), Telegram (userbot), Google + WHOOP OAuth, HikerAPI (Instagram) — plus the WHOOP connector card and the long-term-memory toggle.':
    'API-ключи — OpenAI (память), ElevenLabs (голос), Telegram (userbot), OAuth Google + WHOOP, HikerAPI (Instagram) — плюс карточка коннектора WHOOP и тумблер долговременной памяти.',
  'Connectors: Google & WHOOP': 'Коннекторы: Google и WHOOP',
  'Two ways to connect a service account, both read-gated per bot:':
    'Два способа подключить аккаунт сервиса, оба с per-bot гейтом на чтение:',
  'Operator connect': 'Подключение оператором',
  ' — you connect on this Mac: Google on the Google page, WHOOP on the Settings → WHOOP card. Then assign the account to bots in Agents → Config.':
    ' — ты подключаешь на этом Mac: Google на странице Google, WHOOP в Settings → карточка WHOOP. Затем назначаешь аккаунт ботам в Agents → Config.',
  'Self-connect from chat': 'Self-connect из чата',
  'Can manage other bots from chat': 'Может управлять другими ботами из чата',
  'Gives this bot the agentadmin MCP rights: create new bots (token from @BotFather), start/stop/restart, edit their CLAUDE.md / MCP / skills, delete — on request in Telegram. New bots can only be allowlisted for users already allowed on this bot. Also enable the agentadmin MCP for this bot. Off = admin-only.':
    'Даёт боту права MCP agentadmin: создавать новых ботов (токен от @BotFather), старт/стоп/рестарт, правка их CLAUDE.md / MCP / скиллов, удаление — по запросу в Telegram. В allowlist нового бота можно добавить только тех, кто уже разрешён у этого бота. Также включи этому боту MCP agentadmin. Выкл = только через админку.',
  ' — a user connects their OWN account by talking to their bot ("connect my whoop / google"); the account binds to that bot only. Good for a second person (e.g. a partner) with their own band/inbox.':
    ' — пользователь подключает СВОЙ аккаунт, общаясь с ботом («подключи мой whoop / google»); аккаунт привяжется только к этому боту. Удобно для второго человека (например, партнёра) со своим браслетом/почтой.',
  'To enable self-connect:': 'Чтобы включить self-connect:',
  'Register an OAuth app (developer.whoop.com for WHOOP, Google Cloud for Google), paste the client id/secret in Settings.':
    'Заведи OAuth-приложение (developer.whoop.com для WHOOP, Google Cloud для Google), впиши client id/secret в Settings.',
  'Run a public tunnel so the OAuth callback is reachable from a phone:':
    'Подними публичный туннель, чтобы OAuth-callback был доступен с телефона:',
  '(ngrok static domain).': '(статичный домен ngrok).',
  'Set the OAuth redirect base (Settings) to your tunnel URL and register .../oauth/{whoop,google}/callback in the OAuth app.':
    'Укажи OAuth redirect base (Settings) = URL туннеля и зарегистрируй .../oauth/{whoop,google}/callback в OAuth-приложении.',
  'Turn on “Allow connecting accounts from chat” for the bot (Agents → Config).':
    'Включи «Allow connecting accounts from chat» у бота (Agents → Config).',
  'Access changes are operator-only — a bot can never add itself to an allowlist or grant itself an account from chat.':
    'Изменения доступа — только оператором: бот не может ни добавить себя в allowlist, ни выдать себе аккаунт из чата.',
  'Reliability': 'Надёжность',
  'Bots run always-on under supervision. They auto-recover from brief internet drops (a connectivity watchdog reconnects within ~30–45s) and are auto-restarted if a bot crashes or goes silent. Closing this dashboard does not stop the bots.':
    'Боты работают постоянно под наблюдением. Они сами восстанавливаются после коротких обрывов интернета (сторож связи переподключается за ~30–45с) и автоматически перезапускаются, если бот упал или замолчал. Закрытие этого дашборда ботов не останавливает.',
  'Create recurring tasks in plain language (every day / week / month, every N minutes…). The prompt is delivered to the agent when it fires; agents can schedule themselves too.':
    'Создавайте повторяющиеся задачи простым языком (каждый день/неделю/месяц, каждые N минут…). Промпт отправляется агенту при срабатывании; агенты могут планировать и сами.',
  'Connect your personal Telegram account (read-only) so authorized bots can search your contacts and read your chats when you ask. Access is granted per-bot.':
    'Подключите свой личный Telegram-аккаунт (только чтение), чтобы разрешённые боты могли искать ваши контакты и читать чаты по запросу. Доступ выдаётся каждому боту отдельно.',
  'Set API keys — OpenAI (memory), ElevenLabs (voice), Telegram api_id/api_hash/phone (userbot) — and toggle long-term memory.':
    'Задайте API-ключи — OpenAI (память), ElevenLabs (голос), Telegram api_id/api_hash/телефон (userbot) — и включите/выключите долговременную память.',

  // google connector
  Google: 'Google',
  'Connect Gmail + Calendar accounts and assign each to specific bots. Read-first; per-account write toggle.':
    'Подключайте аккаунты Gmail + Календарь и назначайте каждый конкретным ботам. Сначала чтение; запись — тумблером на аккаунт.',
  'Google libraries not installed': 'Библиотеки Google не установлены',
  'Run the dependency install (google-api-python-client etc.) and restart the orchestrator.':
    'Установи зависимости (google-api-python-client и т.д.) и перезапусти оркестратор.',
  'Set google_oauth_client_id + client_secret (and optionally a redirect base) in Settings first.':
    'Сначала задай google_oauth_client_id + client_secret (и при желании redirect base) в «Настройках».',
  'Setup (one-time, in Google Cloud)': 'Настройка (разово, в Google Cloud)',
  'Create an OAuth client of type "Web application", enable the Gmail + Calendar APIs, add yourself (and any user) under Test users, then register this exact redirect URI:':
    'Создай OAuth-клиент типа «Web application», включи Gmail + Calendar API, добавь себя (и нужных пользователей) в Test users, затем зарегистрируй этот точный redirect URI:',
  Copy: 'Копировать', Copied: 'Скопировано',
  'Connect an account': 'Подключить аккаунт',
  Scopes: 'Доступы',
  'Gmail (read+send) + Calendar': 'Gmail (чтение+отправка) + Календарь',
  'Read-only (Gmail + Calendar)': 'Только чтение (Gmail + Календарь)',
  'Calendar only': 'Только календарь',
  'Connect a Google account': 'Подключить Google-аккаунт',
  'Opening Google…': 'Открываю Google…',
  'Opens Google in a new tab. Sign in to the account to connect and approve — it appears below when done.':
    'Откроется Google в новой вкладке. Войди в нужный аккаунт и подтверди — после этого он появится ниже.',
  'Connected accounts': 'Подключённые аккаунты',
  'via bot': 'через бота', 'via admin': 'через админку',
  'needs reconnect': 'нужно переподключить',
  'Assigned to': 'Назначен ботам',
  "no bots yet — assign under each bot's Config": 'пока нет ботов — назначь в Config каждого бота',
  Write: 'Запись',
  'Disconnect {email}? This revokes the token at Google and removes it from all bots.':
    'Отключить {email}? Токен будет отозван в Google и аккаунт убран у всех ботов.',
  Disconnect: 'Отключить', Disconnected: 'Отключено',
  'Per-account access is a soft gate: a bypassPermissions bot has shell access and could read token files directly. Real isolation needs an OS-level boundary. Tokens are stored 0600 and git-ignored. Apps in Google "Testing" status expire refresh tokens ~weekly — reconnect when prompted.':
    'Доступ на аккаунт — мягкий гейт: бот в режиме bypassPermissions имеет shell и может прочитать файлы токенов напрямую. Настоящая изоляция — на уровне ОС. Токены хранятся 0600 и вне git. У приложений в статусе «Testing» refresh-токены живут ~неделю — переподключай по запросу.',
  // settings: google
  'Google OAuth client id': 'Google OAuth client id',
  'Google OAuth client secret': 'Google OAuth client secret',
  'Gmail/Calendar connector (Google Cloud → Web app client)':
    'Коннектор Gmail/Календаря (Google Cloud → Web app client)',
  'Google connector': 'Коннектор Google',
  'WHOOP connector': 'Коннектор WHOOP',
  'WHOOP OAuth client id': 'WHOOP OAuth client id',
  'WHOOP OAuth client secret': 'WHOOP OAuth client secret',
  'WHOOP fitness connector (developer.whoop.com app)': 'Коннектор WHOOP (приложение на developer.whoop.com)',
  'HikerAPI key': 'Ключ HikerAPI',
  'Instagram skill (hikerapi.com → Dashboard → API Keys)': 'Скилл Instagram (hikerapi.com → Dashboard → API Keys)',
  'Set the WHOOP OAuth client id + secret above and Save first.':
    'Сначала впишите выше WHOOP OAuth client id + secret и нажмите Сохранить.',
  'Register this exact redirect URI in your WHOOP app:':
    'Зарегистрируйте этот точный redirect URI в вашем WHOOP-приложении:',
  'Connect WHOOP band': 'Подключить браслет WHOOP',
  'Opening WHOOP…': 'Открываю WHOOP…',
  connected: 'подключён',
  Reconnect: 'Переподключить',
  'Enabled for bots:': 'Включён у ботов:',
  'No bot has WHOOP access yet — enable it per bot in Agents → Config.':
    'Пока ни у одного бота нет доступа к WHOOP — включите его у бота в Агенты → Config.',
  'WHOOP fitness access': 'Доступ к WHOOP (фитнес)',
  'Lets this bot read your WHOOP data (recovery / sleep / strain, read-only) via the whoop skill. Connect a band in Settings → WHOOP connector.':
    'Позволяет боту читать ваши данные WHOOP (восстановление / сон / нагрузка, только чтение) через скилл whoop. Браслет подключается в Настройки → Коннектор WHOOP.',
  'WHOOP bands': 'Браслеты WHOOP',
  'WHOOP bands this bot may read (recovery / sleep / strain) via the whoop skill. Connect a band in Settings → WHOOP, or let the user self-connect from chat (below).':
    'Браслеты WHOOP, которые этот бот может читать (восстановление / сон / нагрузка) через скилл whoop. Подключи браслет в Настройки → WHOOP, либо разреши пользователю подключить самому из чата (ниже).',
  'No WHOOP band connected yet — connect one in Settings → WHOOP, or enable self-connect below.':
    'Пока ни один браслет WHOOP не подключён — подключи в Настройки → WHOOP или включи self-connect ниже.',
  'click to assign bands': 'кликни, чтобы привязать браслеты',
  'Allow connecting accounts from chat': 'Разрешить подключать аккаунты из чата',
  'Lets the user connect their OWN Google / WHOOP account by talking to this bot (the account binds to this bot). Needs the public OAuth callback (tunnel) configured. Off = operator-only connect.':
    'Позволяет пользователю подключить СВОЙ Google / WHOOP, общаясь с этим ботом (аккаунт привяжется к этому боту). Нужен публичный OAuth-callback (туннель). Выкл = подключает только оператор.',
  'http://127.0.0.1:8765 works for connecting on this Mac. For self-connect from chat, set your public tunnel URL (e.g. ngrok static domain) here AND register the redirect URI below in the WHOOP app.':
    'http://127.0.0.1:8765 годится для подключения на этом Mac. Для self-connect из чата укажи здесь публичный URL туннеля (например статичный домен ngrok) И зарегистрируй redirect URI ниже в WHOOP-приложении.',
  'Save redirect base': 'Сохранить redirect base',
  'Add band': 'Добавить браслет',
  'Connect another band': 'Подключить ещё браслет',
  'OAuth redirect base': 'OAuth redirect base',
  'Where Google redirects after consent. Default http://127.0.0.1:8765 works for admin connect on this Mac. Set a public https base only when enabling agent-driven connect from Telegram (tunnel).':
    'Куда Google возвращает после согласия. По умолчанию http://127.0.0.1:8765 — годится для подключения из админки на этом Mac. Публичный https-адрес нужен только для подключения из Telegram самим ботом (туннель).',
  'The exact redirect URI to register in your Google Cloud OAuth client is shown on the Google page.':
    'Точный redirect URI для регистрации в OAuth-клиенте Google Cloud показан на странице Google.',
  // agents: google accounts
  'Google accounts': 'Google-аккаунты',
  'Gmail/Calendar accounts this bot may use. Soft gate (a bypass bot has shell access) — connect accounts on the Google page. Enable the "google" MCP + Restart to load the tools.':
    'Аккаунты Gmail/Календаря, доступные боту. Мягкий гейт (bypass-бот имеет shell) — подключай аккаунты на странице Google. Включи MCP «google» + перезапуск, чтобы появились инструменты.',
  'No Google accounts connected yet — connect one on the Google page.':
    'Пока нет подключённых Google-аккаунтов — подключи на странице Google.',
  'click to assign accounts': 'нажми, чтобы назначить аккаунты',
}

interface I18nValue {
  lang: Lang
  setLang: (l: Lang) => void
  t: (s: string, vars?: Record<string, string | number>) => string
}

const Ctx = createContext<I18nValue>({ lang: 'en', setLang: () => {}, t: (s) => s })

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(() => (localStorage.getItem('pa.lang') as Lang) || 'ru')
  const setLang = useCallback((l: Lang) => {
    localStorage.setItem('pa.lang', l)
    setLangState(l)
  }, [])
  const t = useCallback((s: string, vars?: Record<string, string | number>) => {
    let out = lang === 'ru' ? RU[s] ?? s : s
    if (vars) for (const [k, v] of Object.entries(vars)) out = out.replaceAll(`{${k}}`, String(v))
    return out
  }, [lang])
  return <Ctx.Provider value={{ lang, setLang, t }}>{children}</Ctx.Provider>
}

export const useI18n = () => useContext(Ctx)
