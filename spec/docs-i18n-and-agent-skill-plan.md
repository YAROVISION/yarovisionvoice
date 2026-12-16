# План адаптації `docs/`, українського перекладу та створення скілу для ШІ-субагента

**Мета документа:** зафіксувати поетапний план:

1. Адаптації всієї документації в [`docs/`](file:///Users/kostantinkrivula/Desktop/voicestudio/docs) під фактичні зміни проєкту **YAROVISION voice** (ребрендинг, Pro-функціонал, DeepSeek, MCP/Docker, інтеграція з `harness`).
2. Перекладу документації українською мовою в окрему дзеркальну папку [`docs/uk/`](file:///Users/kostantinkrivula/Desktop/voicestudio/docs/uk).
3. Створення структурованого скілу для ШІ-субагента (`agent-voicestudio` у `harness` / `yarovision-voice` у `voicestudio`), який охоплює **всі** можливості застосунку.

---

## Поточний стан і обсяг робіт

- У папці `docs/` зараз налічується **204 Markdown-файли** (`*.md`), а також ассети та скріншоти.
- Попереднім аудитом зафіксовано **1220 згадок** старого бренду/репозиторію (`VoiceStudio`, `debpalash`) у `docs/**/*.md`.
- У репозиторії діє автоматичний контракт [`tests/test_docs_links.py`](file:///Users/kostantinkrivula/Desktop/voicestudio/tests/test_docs_links.py), який сканує **всі** `docs/**/*.md` і перевіряє кожне відносне посилання та заголовок-якір (`#heading`). Будь-які перейменування файлів, переклади заголовків чи нові папки мусять залишати всі посилання валідними.

---

## Фаза 1. Аудит і адаптація `docs/` під зміни проєкту

### 1.1 Розділення на активні гайди та історичні документи

Згідно з політикою підтримки в [`docs/README.md`](file:///Users/kostantinkrivula/Desktop/voicestudio/docs/README.md), документи поділяються на дві групи:

1. **Актуальні гайди, довідники й інструкції (оновлюються повністю):**
   - Кореневі `docs/*.md` (`README.md`, `mcp.md`, `speech-platform.md`, `api-auth.md`, `api-activity.md`, `calls.md`, `voice-design.md`, `expressive-speech.md`, `audio-quality.md`, `downloading-models.md`, `sharing.md`, `feature-catalog.md`, `electron-*.md`, `STRUCTURE.md`, `ROADMAP.md`, `RELEASING.md`).
   - Тематичні підпапки: `engines/`, `dubbing/`, `features/`, `install/`, `setup/`, `integrations/`, `licensing/`, `agents/`, `playbooks/`, `migration/`.
2. **Історичні знімки та датовані плани (`docs/releases/`, `docs/superpowers/plans/`, `docs/superpowers/specs/`, `docs/adr/`):**
   - Не переписувати історію заднім числом (щоб не спотворювати контекст минулих релізів і ADR).
   - Лише за потреби додати короткий дисклеймер у шапці застарілих планів із посиланням на актуальний гайд.

### 1.2 Конкретні зміни коду, під які адаптуються `docs/`

1. **Ребрендинг (`VoiceStudio` → `YAROVISION voice`):**
   - Замінити публічні згадки продукту, назв інсталяторів і посилань `github.com/debpalash/voicestudio` → `github.com/YAROVISION/yarovisionvoice` (де йдеться про поточний проєкт).
   - **Зберегти без змін** технічні ідентифікатори, які реально використовуються в коді: `OMNIVOICE_*` змінні середовища, `/app/omnivoice_data`, `X-OmniVoice-*`, Python-модулі.
   - Оновити застарілі скріншоти в `docs/media/` та `docs/screenshot-*.png` (окремим кроком після фіналізації UI).
2. **Реалізовані Pro-функції (з [project-change-plan.md](file:///Users/kostantinkrivula/Desktop/voicestudio/spec/project-change-plan.md)):**
   - Документувати **Project Preflight** (`backend/api/routers/project_preflight.py`), **Delivery Packages** (`backend/api/routers/delivery_packages.py`, MCP `export_delivery_package`), **Batch Automation & Reports** (`backend/api/routers/batch_automation.py`, MCP `list_batch_presets`, `create_batch_report`) і **Revision History** (`backend/api/routers/project_revisions.py`, 4 MCP-інструменти).
   - Оновити [`docs/feature-catalog.md`](file:///Users/kostantinkrivula/Desktop/voicestudio/docs/feature-catalog.md), [`docs/electron-projects.md`](file:///Users/kostantinkrivula/Desktop/voicestudio/docs/electron-projects.md), [`docs/electron-batch.md`](file:///Users/kostantinkrivula/Desktop/voicestudio/docs/electron-batch.md) та [`docs/specs/desktop-pro-page.md`](file:///Users/kostantinkrivula/Desktop/voicestudio/docs/specs/desktop-pro-page.md) (у т.ч. рішення щодо локальних Pro-інструментів).
3. **DeepSeek-інтеграція:**
   - Оновити [`docs/electron-llm-providers.md`](file:///Users/kostantinkrivula/Desktop/voicestudio/docs/electron-llm-providers.md) і [`docs/dubbing/translation-engines.md`](file:///Users/kostantinkrivula/Desktop/voicestudio/docs/dubbing/translation-engines.md): зафіксувати `deepseek-flash`, `deepseek-v4-pro`, `DEEPSEEK_BASE_URL`, `DEEPSEEK_MODEL`, `DEEPSEEK_API_KEY`.
4. **MCP, Docker та інтеграція з `harness`:**
   - Оновити [`docs/mcp.md`](file:///Users/kostantinkrivula/Desktop/voicestudio/docs/mcp.md): повний перелік **27 MCP-інструментів**, `OMNIVOICE_MCP_ALLOWED_HOSTS` (для Docker-мереж і `host.docker.internal`), `OMNIVOICE_MCP_OUTPUT_MODE=files`, `OMNIVOICE_MCP_BASE_PATH`.
   - Оновити [`docs/install/docker.md`](file:///Users/kostantinkrivula/Desktop/voicestudio/docs/install/docker.md): локальна збірка з `deploy/Dockerfile`, `.env.example`, підключення до зовнішнього оркестратора (`harness`), перевірка зайнятості через `GET /api/jobs?status=running`.

---

## Фаза 2. Переклад документації українською мовою (`docs/uk/`)

### 2.1 Структура та принципи

- **Розташування:** окрема папка [`docs/uk/`](file:///Users/kostantinkrivula/Desktop/voicestudio/docs/uk), що дзеркалить структуру `docs/` (наприклад, `docs/uk/README.md`, `docs/uk/mcp.md`, `docs/uk/engines/...`, `docs/uk/dubbing/...`, `docs/uk/install/...`).
- **Навігація між мовами:** у верхній частині `docs/README.md` та `docs/uk/README.md` додати перемикач `English | Українська`.
- **Термінологічний глосарій (єдиний стиль перекладу):**
  - *Voice cloning* → клонування голосу; *Voice design* → дизайн голосу; *Dubbing* → відеодубляж; *Dictation* → диктування; *Longform / Stories* → довгі тексти та аудіокниги; *Delivery package* → пакет доставки; *Preflight* → передпроєктна перевірка (preflight); *Revision history* → історія версій.
  - **Не перекладати:** назви змінних середовища (`OMNIVOICE_*`, `DEEPSEEK_*`), шляхи файлів, CLI-команди, HTTP-ендпоінти, назви моделей/рушіїв (`OmniVoice`, `CosyVoice 3`, `WhisperX`, `Demucs`, `MLX-Audio`) та назви MCP-інструментів.
- **Посилання в `docs/uk/`:** усі відносні посилання всередині `docs/uk/` мають вести на відповідні файли в `docs/uk/` та українські `#якорі` (або на спільні ассети `../assets/...`, `../media/...` через коректний відносний шлях `../../assets/...`), щоб `tests/test_docs_links.py` не падав.

### 2.2 Хвилі перекладу

1. **Хвиля 1 (ядро користувача й автоматизації):** `README.md`, `mcp.md`, `speech-platform.md`, `api-auth.md`, `api-activity.md`, `feature-catalog.md`, `install/docker.md`, `install/troubleshooting.md`, `downloading-models.md`, `voice-design.md`, `expressive-speech.md`, `audio-quality.md`.
2. **Хвиля 2 (фічі та рушії):** `engines/*`, `dubbing/*`, `features/*`, `integrations/*`, `electron-*.md`, `sharing.md`, `mobile.md`, `setup/*`.
3. **Хвиля 3 (розробка, релізи та політики):** `STRUCTURE.md`, `RELEASING.md`, `branding.md`, `licensing/*`, `agents/*`, `playbooks/*`, `migration/*`. *(Історичні `superpowers/*` і `releases/*` не перекладаються повністю — за потреби додається коротке резюме в `docs/uk/README.md`.)*

---

## Фаза 3. Створення скілу для ШІ-субагента (`agent-voicestudio`)

### 3.1 Де живе скіл і як синхронізується

Щоб скіл був доступний і в оркестраторі `harness`, і в самому репозиторії `voicestudio`:

- **Джерело правди в `voicestudio`:** `.agents/skills/yarovision-voice/` (`SKILL.md` + `references/*.md`).
- **Профіль субагента в `harness`:** `/Users/kostantinkrivula/Desktop/harness/.dsh/agents/voicestudio/` (`AGENT.md`, `SKILL.md`, `profile.cordis.yml`, `references/`), синхронізований із `.agents/skills/yarovision-voice/`.

### 3.2 Архітектура скілу (принцип Progressive Disclosure)

Замість одного гігантського файлу на тисячі рядків, який перевантажує контекст агента, скіл будується з компактного `SKILL.md` (~250–350 рядків) і 4 тематичних файлів у `references/`, скомпільованих із `docs/` + `backend/mcp_server.py`:

1. **`SKILL.md` (головний файл навички субагента):**
   - **Роль і контракт:** вхід `TaskBrief` → вихід `SubagentResult` (правило `needs_user_input` при колізії ліцензій чи відсутності референс-аудіо).
   - **Обов’язковий протокол середовища:** `OMNIVOICE_MCP_OUTPUT_MODE=files`, робота лише всередині `OMNIVOICE_MCP_BASE_PATH` (`/data/media`), перевірка `check_health` перед стартом, моніторинг довгих задач через `list_jobs` / `get_job_status`.
   - **Дерево рішень (Routing Table):** яка задача → який MCP-інструмент або REST-ендпоінт → який рушій/модель.
   - **Повний каталог 27 MCP-інструментів** (згрупований: TTS/клонування, ASR/транскрибація, дубляж, проєкти та Pro-операції, моніторинг черги).
2. **`references/engines-and-models.md`** *(з `docs/engines/*`, `docs/licensing/*`, `docs/benchmarks.md`):*
   - Матриця вибору TTS-рушія (`OmniVoice` для 646 мов і zero-shot клонування, `CosyVoice 3`, `IndexTTS 2.5`, `KittenTTS` для легкого CPU, `MLX-Audio` для Apple Silicon macOS).
   - Матриця вибору ASR-рушія (`WhisperX` для таймкодів/дубляжу, `Faster-Whisper` для Linux GPU, `MLX Whisper` для macOS, `Parakeet TDT`, `sherpa-onnx`).
   - Ліцензійні обмеження моделей (`CC-BY-NC` vs комерційні — коли зупинятися й повертати `needs_user_input`).
3. **`references/dubbing-and-longform.md`** *(з `docs/dubbing/*`, `docs/electron-longform.md`, `docs/specs/longform/*`):*
   - Покроковий пайплайн відеодубляжу (`start_dub_prep`, Demucs-сепарація, WhisperX-вирівнювання, діаризація, переклад через LLM, синтез, зведення).
   - Створення довгих проєктів і аудіокниг M4B із розділами та стандартом гучності ACX.
4. **`references/projects-pro-workflows.md`** *(з `docs/electron-projects.md`, `docs/electron-batch.md`, `spec/*-plan.md`):*
   - Робота з проєктами (`list_projects`, `get_project`), передпроєктна перевірка (`POST /api/projects/{id}/preflight`), експорт пакетів доставки (`export_delivery_package`), пакетні пресети й звіти (`list_batch_presets`, `create_batch_report`), керування ревізіями (`list_project_revisions`, `create_project_revision`, `compare_project_revisions`, `restore_project_revision`).
5. **`references/api-mcp-and-ops.md`** *(з `docs/mcp.md`, `docs/speech-platform.md`, `docs/api-auth.md`, `docs/integrations/calls.md`):*
   - Drop-in OpenAI (`/v1/audio/*`) та ElevenLabs (`/elevenlabs`) маршрути, авторизація `OMNIVOICE_API_KEY`, таймаути cold start і діагностика помилок (`OMNIVOICE_MCP_ALLOWED_HOSTS`, OOM, відсутні ваги моделей).

---

## Фаза 4. Порядок виконання та перевірка

### Послідовність робіт

1. **Крок 1:** Адаптувати активні файли `docs/` (Wave 1 → Wave 2 → Wave 3) під `YAROVISION voice`, Pro-фічі, DeepSeek та MCP/Docker.
2. **Крок 2:** Прогнати `uv run pytest -q tests/test_docs_links.py` і виправити всі биті посилання.
3. **Крок 3:** Створити `docs/uk/` (Wave 1 → Wave 2 → Wave 3) із перемикачем мови та валідними внутрішніми посиланнями.
4. **Крок 4:** Повторно прогнати `uv run pytest -q tests/test_docs_links.py` (перевіряє також `docs/uk/**/*.md`).
5. **Крок 5:** Зібрати скіл `.agents/skills/yarovision-voice/` і перенести/синхронізувати його в `/Users/kostantinkrivula/Desktop/harness/.dsh/agents/voicestudio/`.
6. **Крок 6:** Провести dry-run перевірку субагента `agent-voicestudio` на 4 сценаріях:
   - озвучка + клонування голосу у `/data/media/outbox/`;
   - відеодубляж (`start_dub_prep` + контроль через `list_jobs`);
   - транскрибація аудіо/голосового повідомлення;
   - префлайт-перевірка проєкту + `export_delivery_package` + `create_project_revision`.
