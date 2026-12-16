# План змін та розвитку проєкту VoiceStudio

**Версія бази:** `0.6.0` (ліцензія `AGPL-3.0-only`, стек: Electron + React/Vite + FastAPI/Python)  
**Мета документа:** зафіксувати план робіт із ребрендингу (назва та логотип), реалізації функціоналу рівня Pro у коді, повноцінного підключення DeepSeek та адаптації проєкту під власний деплой у Docker.

---

## 1. Функціонал Pro-версії: що входить і що можна реалізувати в цьому коді

### Поточний стан

У поточному open-source репозиторії вкладка Pro (`electron/src/renderer/src/features/pro/pro-page.tsx`) є лише вітриною з переходом на зовнішнє оформлення (`https://voicestudio.sh/pro` та `https://voicestudio.sh/commercial`), без клієнта активації ключів і без платних обмежень (`tests/test_oss_has_no_licence_client.py`).  
Заявлені тарифи (за `pro-page.tsx` та `docs/specs/desktop-pro-page.md`):

- **Pro** — $99 / користувач / рік (1–99 користувачів)
- **Lifetime** — $199 / користувач одноразово (оновлення без підписки)
- **Enterprise** — за запитом (кастомне розгортання, політики, SSO/SAML, виділена підтримка)

### Матриця Pro-можливостей та реальність їх реалізації

| Функція Pro | Чи можна дописати у цьому репозиторії | Наявна технічна база | Що потрібно дописати |
| --- | --- | --- | --- |
| **Preflight-перевірка проєкту** | ✅ **Виконано** (див. [project-preflight-plan.md](project-preflight-plan.md)) | Валідатори задач та проєктів у `backend/api/routers/projects.py`, `batch.py` | Реалізовано `backend/services/project_preflight.py`, `backend/api/routers/project_preflight.py`, UI-діалог у `Projects`, `Dub`, `Longform`, `Batch` |
| **Пакети доставки (Delivery packages)** | ✅ **Виконано** (див. [delivery-packages-plan.md](delivery-packages-plan.md)) | Експорт бандлів у `backend/services/project_bundle.py`, `backend/api/routers/project_bundles.py` | Реалізовано `backend/services/delivery_package.py`, `backend/api/routers/delivery_packages.py`, MCP `export_delivery_package` та UI-діалог у `Projects` |
| **Розширена автоматизація пакетних завдань** | ✅ **Виконано** (див. [batch-automation-plan.md](batch-automation-plan.md)) | Черга та обробка в `backend/api/routers/batch.py`, `electron/src/renderer/src/features/batch/` | Реалізовано `backend/services/batch_automation.py`, `backend/api/routers/batch_automation.py`, шаблони іменування, пресети, звіти JSON/CSV/HTML, MCP і UI |
| **Історія версій (Revision history)** | ✅ **Виконано** (див. [revision-history-plan.md](revision-history-plan.md)) | Alembic-міграції `backend/migrations/versions/`, `backend/api/routers/projects.py` | Реалізовано міграцію `0021_project_revisions`, `backend/services/project_revisions.py`, `backend/api/routers/project_revisions.py`, 4 MCP-інструменти та UI-діалог |
| **Віддалені обчислення (Remote workers / GPU sharing)** | ⏭️ **Відсутня потреба у виконанні** (достатньо локального рушія або 1 віддаленого бекенду) | Підключення Electron main до одного віддаленого бекенду (`docs/electron-connections.md`, `docs/remote-gpu.md`) | Повноцінний пул воркерів потребує окремої черги задач, реєстру вузлів, токенів авторизації та передачі/кешування аудіо-артефактів між нодами |
| **Комерційне ліцензування / Enterprise (SSO/SAML, політики, підтримка)** | ⏭️ **Не потрібно виконувати** (не потрібно для локального/ШІ-керованого застосунку) | Чернетка клієнтського протоколу у `docs/specs/commercial-license-client.md` | Для внутрішнього або SaaS-деплою SSO/SAML можна додати через reverse-proxy/OIDC-шлюз, але сама **ліцензія GNU AGPL-3.0** вимагає відкривати модифікований код при публічному/мережевому розповсюдженні (якщо немає окремої комерційної угоди з правовласником) |

### Рекомендована послідовність реалізації та оновлення UI

1. ✅ **Preflight-перевірка проєкту** → виконано.
2. ✅ **Пакети доставки (Delivery packages)** → виконано.
3. ✅ **Розширена автоматизація пакетних завдань** → виконано.
4. ✅ **Історія версій (Revision history)** → виконано.
5. ⏭️ **Remote workers / GPU sharing** → відсутня потреба у виконанні (достатньо одного локального або віддаленого бекенду).
6. **Оновлення/прибирання вкладки `pro-page.tsx`**: прибрати зовнішню вітрину оплати або замінити її на огляд локально доступних виробничих інструментів.

---

## 2. Зміна назви та логотипу (Rebranding) — ✅ Виконано

### Зміна назви проєкту

Основні місця, де зафіксована назва та ідентифікатор застосунку:

- `config/app.json` — `productName` (зараз `"VoiceStudio"`) та `appId` (зараз `"com.voicestudio.desktop"`).
- `package.json` — `name` (зараз `"omnivoice-studio-monorepo"`).
- `electron/package.json` — `name`, `description`, `homepage`, `author`.
- `electron/electron-builder.config.mjs` — метадані інсталяторів та назви артефактів збірки.
- `electron/scripts/dev.mjs` — константа `APP_NAME` (зараз `'VoiceStudio'`) та `CFBundleIdentifier` для macOS dev-бандлу (`'com.voicestudio.desktop.dev'`).
- `pyproject.toml`, `README.md`, `docs/branding.md` — метадані Python-пакета й публічні заголовки.
- **Усі 21 файл локалізації** в `electron/src/renderer/src/i18n/locales/*.json` — обов’язково оновити згідно з контрактом паритету (`tests/test_locale_parity.py` та `bun run --cwd electron locale:check`).

> **Важливе застереження щодо сумісності (`docs/branding.md`):**
> Внутрішні технічні ідентифікатори (`omnivoice` Python-імпорти, змінні середовища `OMNIVOICE_*`, заголовки `X-OmniVoice-*`, існуючі шляхи даних/кешу) варто **залишити без змін** на етапі первинного ребрендингу, щоб не зламати існуючі скрипти запуску, Docker-конфіги та тести. Їх перейменування краще виносити в окрему міграцію, якщо це справді потрібно.

### Зміна логотипу та іконок

- **Канонічний векторний логотип:** `docs/logo.svg`
- **Іконка браузера та UI (Electron renderer):** `electron/public/favicon.svg` (реекспортується через `electron/src/renderer/src/lib/brand.ts`)
- **Іконки трею macOS:** `electron/build/icons/trayTemplate.svg` та `electron/build/icons/trayRecordingTemplate.svg`
- **Фон DMG-інсталятора macOS:** `electron/build/dmg/background.svg`
- **Додаткові іконки бренду:** `docs/assets/voicestudio-pro.svg`, `electron/src/renderer/src/components/brand-icons.tsx`, `electron/public/signal-field.webp`

### Автоматична генерація растрових та платформних ассетів

Після заміни `docs/logo.svg` (обов’язково зберігати `fill="none"` для незамкнених контурів, щоб не заливалися чорним):

1. `uv run scripts/render_brand_icons.py` — перегенерує `docs/logo.png`, `docs/logo-256.png` та всі PNG/ICO/ICNS у `electron/build/icons/` (на macOS також оновить `icon.icns` через `iconutil` під сітку Apple 824/1024 px).
2. `bun run --cwd electron dmg:background` — перегенерує PNG-фон DMG на macOS (потрібен `rsvg-convert`).
3. За потреби збірки мобільних клієнтів: `mobile/android/scripts/generate_brand_resources.py` та `mobile/ios/scripts/generate-brand-assets.swift`.

### Тести-контракти, які потрібно оновити під новий бренд

- `tests/test_voicestudio_branding.py` — перевіряє рядок `"VoiceStudio"`, конкретний SVG-шлях (`M6 34c4 0 5-7 9-7`), розмітку `<rect x="2" y="2" width="60" height="60">` та відсутність `<circle>`.
- `tests/test_macos_icon_grid.py` — перевіряє відповідність `icon-macos.png` сітці macOS.
- `electron/tests/dmg-window.test.mjs` та `electron/tests/packaging-contract.mjs`.

---

## 3. Підключення та розширення підтримки DeepSeek

### Поточний стан 1

Базова інтеграція DeepSeek як OpenAI-сумісного LLM-провайдера **вже є** в коді:

- У `backend/services/llm_providers.py` зареєстровано `Provider("deepseek", "DeepSeek", "https://api.deepseek.com/v1", "deepseek-chat", key_envs=("DEEPSEEK_API_KEY",), model_env="DEEPSEEK_MODEL")`.
- У UI в **Settings → Models → LLM** вже присутній логотип провайдера: `electron/src/renderer/src/features/settings/model-list/marks/deepseek.svg` та прив’язка в `model-brand-info.ts`.

### План доопрацювання DeepSeek

1. **Доповнити метадані провайдера (`backend/services/llm_providers.py`):**
   - Додати `base_url_env="DEEPSEEK_BASE_URL"`, `signup_url="https://platform.deepseek.com/api_keys"` та підказку (`notes`) щодо доступних моделей (`deepseek-chat`, `deepseek-reasoner`).
2. **Додати коректну підтримку `deepseek-reasoner` (DeepSeek-R1) у транспорті (`backend/services/llm_transport.py`, `backend/services/llm_backend.py`):**
   - Відокремлювати `reasoning_content` від фінального `content`, щоб міркування моделі не потрапляли в результат перекладу або очищення диктування.
   - Автоматично фільтрувати параметри, які `deepseek-reasoner` не приймає або ігнорує (наприклад, `temperature`, `top_p`), під час запитів перевірки та генерації.
3. **За потреби: робота DeepSeek у панелі вбудованого агента («Ask VoiceStudio Agent»):**
   - Зараз `electron/src/main/repair-agents.ts` запускає лише зовнішні CLI-інструменти (`claude`, `codex`, `opencode`, `pi`).
   - Варіант А (без нового ранера): налаштувати `OpenCode` або `Pi` CLI на роботу з DeepSeek API — підхопиться автоматично.
   - Варіант Б (прямий API-раннер): дописати в Electron main власний OpenAI-сумісний tool-calling агентський цикл напряму через `https://api.deepseek.com/v1` поверх існуючого loopback-мосту.
4. **Конфігурація та тести:**
   - Прокинути `DEEPSEEK_API_KEY`, `DEEPSEEK_MODEL`, `DEEPSEEK_BASE_URL` у `deploy/docker-compose.yml` та `.env.example`.
   - Покрити змінами тести в `tests/test_llm_providers.py` і `tests/test_llm_transports.py`.

---

## 4. Пристосування проєкту для завантаження та роботи в Docker

### Поточний стан 2

У проєкті **вже є робоча інфраструктура Docker**:

- `deploy/Dockerfile` — multi-stage збірка:
  1. `frontend-builder` (`oven/bun:1.4.2-alpine`) збирає браузерну версію Electron-рендерера через `bun run --cwd electron build:web`.
  2. `runtime` на базі PyTorch/ROCm/CUDA-arm64 ставить `uv`, залежності з `uv.lock`, монтує зібраний UI та запускає FastAPI (`backend.main:app`) з `OMNIVOICE_SERVER_MODE=1`.
- `deploy/docker-compose.yml` — готові профілі `--profile cpu`, `--profile gpu` (NVIDIA CUDA) і `--profile rocm` (AMD ROCm), а також описаний `cuda-arm64` (`docs/install/docker.md`).

### Як працює Docker-версія та ключові обмеження

- **Що працює:** веб-інтерфейс на `http://localhost:3900`, TTS, клонування/дизайн голосу, транскрипція, дубляж, batch-завдання, OpenAI/ElevenLabs API (`/v1/*`) та MCP-сервер (`/mcp`).
- **Обмеження:**
  - Немає функцій Electron-оболонки (глобальні гарячі клавіші диктування, трей, нативні діалоги файлів, вбудовані локальні CLI-агенти).
  - **Важливо для macOS (Apple Silicon M1–M4):** Linux-контейнер у Docker **не має доступу до Apple GPU (MPS / MLX)** — можлива лише повільна CPU-емуляція `linux/amd64`. Апаратне прискорення у Docker працює на Linux-хостах із NVIDIA GPU (CUDA) або AMD GPU (ROCm).
  - Обов’язкова змінна `OMNIVOICE_API_KEY` (адмін-доступ через Docker NAT) і постійний volume `/app/omnivoice_data` (ваги моделей займають від ~4 ГБ).

### План адаптації Docker під власний форк/реліз

1. **Локальна збірка та власний реєстр (`deploy/docker-compose.yml`):**
   - Розкоментувати/активувати секцію `build: { context: .., dockerfile: deploy/Dockerfile }` для локальної збірки з вихідного коду замість завантаження `ghcr.io/debpalash/voicestudio:stable`.
   - Після ребрендингу змінити назву контейнера, сервісу та цільового образу на власний Docker Hub / GHCR шлях.
2. **Шаблон змінних середовища (`.env.example`):**
   - Додати `OMNIVOICE_API_KEY`, `HF_TOKEN`, `DEEPSEEK_API_KEY`, `DEEPSEEK_MODEL`, `OMNIVOICE_ANALYTICS_DISABLED=1`.
3. **Окремий легкий CPU-образ (за потреби):**
   - Базовий `ARG BASE_IMAGE=pytorch/pytorch:2.10.0-cuda12.8-cudnn9-runtime` у `deploy/Dockerfile` дуже важкий для систем без NVIDIA GPU; за потреби додати CPU-only таргет на `python:3.12-slim` + CPU-колеса PyTorch.
4. **CI та Docker-тести:**
   - Оновити `.github/workflows/docker.yml` і перевірити тести `tests/test_docker_entrypoint.py`, `tests/test_docker_electron_webui.py`, `tests/test_docker_workflow.py`, `tests/test_docker_registry_owner.py`.
5. **Перевірка збірки та запуску:**
   - Збірка: `docker build -f deploy/Dockerfile -t <brand>/studio:dev .`
   - Запуск: `docker compose -f deploy/docker-compose.yml --profile cpu up` (або `gpu` / `rocm` на Linux).
   - Верифікація: `GET http://127.0.0.1:3900/health`, відкриття веб-UI у браузері, перевірка `/mcp` та тестової генерації/перекладу.

---

## 5. Рекомендований порядок робіт (Roadmap) та перевірка

### Послідовність фаз

1. ✅ **Фаза 1 — Ребрендинг:** виконано.
2. **Фаза 2 — DeepSeek:** доопрацювання `llm_providers.py` / `llm_transport.py` для `deepseek-chat` та `deepseek-reasoner` (+ опційно прямий агентський ранер), тести.
3. **Фаза 3 — Docker:** налаштування локального `build` у `deploy/docker-compose.yml`, `.env.example`, прокидання ключів, тестова збірка і smoke-перевірка контейнера.
4. **Фаза 4 — Власна реалізація Pro-функцій:** ✅ `Preflight` → ✅ `Delivery packages` → ✅ `Batch rules & reports` → ✅ `Revision history` → ⏭️ `Remote workers` (відсутня потреба) + оновлення `pro-page.tsx`.

### Команди перевірки після змін

- Локалізація та фронтенд:
  - `bun run --cwd electron locale:check`
  - `bun run --cwd electron typecheck`
  - `bun run --cwd electron test`
  - `bun run --cwd electron build:web`
- Бекенд та контракти:
  - `uv run pytest tests/test_voicestudio_branding.py tests/test_locale_parity.py tests/test_llm_providers.py tests/test_llm_transports.py tests/test_docker_entrypoint.py tests/test_docker_electron_webui.py`
  - Перед фіналізацією — повний набір тестів Electron та Python.

### Відкриті питання перед початком реалізації

1. **Назва та `appId`:** яка точна нова назва продукту, зворотний домен `appId` (напр. `com.company.appname`) і чи залишати `omnivoice` у внутрішніх змінних?
2. **Логотип:** чи є готовий SVG-файл логотипу, або його потрібно розробити з нуля?
3. **DeepSeek:** достатньо покращеної підтримки в **Settings → Models → LLM** (переклад, диктування, `deepseek-reasoner`), чи потрібен ще й прямий чат-агент DeepSeek у панелі **Ask Agent**?
4. **Цільовий Docker-хост:** планується запуск на Linux з NVIDIA GPU, AMD ROCm чи на CPU-сервері?
5. **Пріоритет Pro-фіч:** які саме функції (Preflight, Delivery packages, Batch rules, Revision history, Remote workers) потрібно реалізувати в першу чергу?
