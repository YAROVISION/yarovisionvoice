# План реалізації: Розширена автоматизація пакетних завдань (Batch Automation)

**Статус:** план до реалізації  
**Сфера:** повністю локальна функція десктопного застосунку Electron + FastAPI/Python + MCP-інструменти для ШІ-агентів (без хмарних викликів)  
**Пов’язані документи:** [spec/project-change-plan.md](project-change-plan.md), [spec/project-preflight-plan.md](project-preflight-plan.md), [spec/delivery-packages-plan.md](delivery-packages-plan.md)

---

## Мета функції

Перетворити базову чергу пакетної обробки (`backend/api/routers/batch.py`) на керований конвеєр для масової озвучки та дубляжу (як для оператора в UI, так і для ШІ-агента):

- **Пресети правил (Batch presets):** збережені конфігурації параметрів (мови, голос, шаблон іменування, параметри фону/субтитрів) для швидкого повторного запуску та прив’язки до watch-folder у UI.
- **Шаблони іменування вихідних файлів:** детермінована генерація імен за шаблоном на кшталт `{project}_{speaker}_{index}` (підтримка `{project}`, `{speaker}`, `{lang}`, `{index}`, `{stem}`, `{date}`) з перевіркою на безпечність та уникненням колізій.
- **Звіти запусків (Run reports):** формування та збереження звітів по вибірці або групі пакетних завдань у форматах **JSON**, **CSV** та **HTML** (зведений підсумок, статуси, тривалості, помилки, вихідні імена).
- **Керування через ШІ-агента (MCP + API):** запуск пакету за `preset_id` + `naming_template` та читання компактного JSON-звіту замість опитування десятків окремих завдань.

---

## 1. Поточна технічна база в репозиторії

| Шар | Наявний модуль | Що перевикористовуємо |
| --- | --- | --- |
| **Пакетна черга API** | `backend/api/routers/batch.py` | `/batch/enqueue`, `/batch/jobs`, `/batch/jobs/{id}`, `/batch/download/{job_id}/{lang}`, `_batch_root()`, `.queued.json` |
| **Безпека імен та шляхів** | `backend/core/path_security.py` | `safe_filename`, `resolve_within`, `UnsafePath` |
| **Preflight і доставка** | `backend/services/project_preflight.py`, `backend/services/delivery_package.py` | `_load_server_batch_jobs`, перевірка імен (`_is_unsafe_output_name`), передача готових іменованих результатів у delivery ZIP |
| **ШІ-агент (MCP)** | `backend/mcp_server.py` | Реєстрація MCP-інструментів для пресетів, іменування та звітів |
| **UI пакетної обробки** | `electron/src/renderer/src/features/batch/batch-page.tsx`, `watch-folder.tsx`, `enqueue.ts` | Форма постановки в чергу, спостереження за папкою, список завдань |
| **UI-компоненти та локалі** | `electron/src/shared/components/SearchableSelect.jsx`, `electron/src/renderer/src/i18n/locales/*.json` | Єдиний компонент вибору пресетів (без нативного `<select>`), усі 22 файли локалізації |

---

## 2. Архітектура та основні підсистеми

```mermaid
flowchart LR
    UI["Electron Batch UI\n(batch-page / watch-folder)"] -->|"POST /batch/presets\nPOST /batch/enqueue\nPOST /batch/reports"| Router["backend/api/routers/batch.py\n+ batch_automation.py"]
    Agent["ШІ-агент (MCP)"] -->|"MCP tools:\nlist_batch_presets\ncreate_batch_report"| MCP["backend/mcp_server.py"]
    MCP --> Service["backend/services/batch_automation.py"]
    Router --> Service
    Service --> Naming["Шаблонізатор імен\n{project}_{speaker}_{index}"]
    Service --> Presets["Збережені пресети\n(DATA_DIR/batch_presets.json)"]
    Service --> Reports["Генератор звітів\n(JSON / CSV / HTML)"]
    Reports --> Disk["OUTPUTS_DIR/batch_reports/"]
```

### 2.1. Шаблонізатор іменування (`resolve_output_filename`)

- Підтримувані змінні:
  - `{project}` — назва проєкту або батчу;
  - `{speaker}` — ім’я або ID вибраного голосового профілю (`voice_id`);
  - `{lang}` — код цільової мови (`uk`, `en` тощо);
  - `{index}` — порядковий номер у запуску (з ведучими нулями, наприклад `001`, `002` — через `zfill(3)`);
  - `{stem}` — початкова назва вхідного файлу без розширення;
  - `{date}` — дата у форматі `YYYYMMDD`.
- Невідомі плейсхолдери не падають з `KeyError` і не виконують форматування об’єктів (безпечна заміна регулярним виразом по whitelist-ключах).
- Результат обов’язково проходить через `safe_filename(...)`; при дублюванні в межах одного запуску додається суфікс `_2`, `_3`.
- Поле `naming_template` (опційне) додається до `POST /batch/enqueue` та зберігається у записі завдання, щоб `/batch/download/{job_id}/{lang}` і `delivery_package.py` використовували сформоване ім’я файлу.

### 2.2. Пресети правил (`BatchPreset`)

- Зберігаються локально (у SQLite або атомарно у `DATA_DIR/batch_presets.json` з блокуванням `threading.RLock`).
- Поля пресета:
  - `id: str` (UUID або slug), `name: str`, `description: str | None`
  - `project_name: str | None`
  - `target_langs: list[str]`
  - `voice_id: str | None`
  - `naming_template: str = "{project}_{speaker}_{index}"`
  - `separate_background: bool = True`
  - `watch_rule: dict | None` (фільтр розширень, шаблон підпапки для `watch-folder.tsx`)
  - `created_at: float`, `updated_at: float`
- Ендпоінти:
  - `GET /batch/presets`
  - `POST /batch/presets`
  - `DELETE /batch/presets/{preset_id}`

### 2.3. Звіти запусків (JSON / CSV / HTML)

- Сервіс збирає дані про передані `job_ids` (або всі останні завдання, якщо `job_ids` не задано) через `_load_server_batch_jobs`.
- Структура звіту (`BatchRunReport`):
  - `report_id`, `created_at`, `project_name`, `preset_name`, `naming_template`
  - `summary`: `total`, `done`, `failed`, `cancelled`, `running`, `pending`, `total_duration_s`
  - `items`: список завдань (`job_id`, `input_name`, `output_name`, `status`, `target_langs`, `voice_id`, `duration_s`, `error_summary`) — **без абсолютних шляхів ОС і секретів**.
- Формати експорту:
  - **JSON** (`application/json`) — структурований звіт для ШІ-агента й автоматизації;
  - **CSV** (`text/csv; charset=utf-8`) — табличний звіт для Excel/Sheets (з екрануванням формул CSV-injection, тобто префікси `=`, `+`, `-`, `@`);
  - **HTML** (`text/html; charset=utf-8`) — автономна читабельна сторінка для клієнта або менеджера (усі текстові поля екрановані через `html.escape`).
- Ендпоінти:
  - `POST /batch/reports` — згенерувати та зберегти звіт (повертає `BatchRunReport` + URL-и для завантаження);
  - `GET /batch/reports` — список збережених звітів;
  - `GET /batch/reports/{report_id}/download?format=json|csv|html` — завантаження файлу звіту.

---

## 3. Контракт даних (`backend/schemas/batch_automation.py` + TypeScript)

Спільні Pydantic-схеми в `backend/schemas/batch_automation.py` та дзеркальні TypeScript-типи в `electron/src/shared/api/batch-automation.ts` (синхронізовані через `scripts/export_openapi.py` з `mobile/contract/openapi.json`).

---

## 4. Інтеграція для ШІ-агента (MCP)

У `backend/mcp_server.py` додаються інструменти:

1. **`list_batch_presets`** (`read_only`) — список доступних пресетів з їхніми `id`, мовами та шаблонами іменування.
2. **`create_batch_report`** (`creates`) — сформувати й повернути структурований JSON-звіт по заданих `job_ids` (або останньому запуску), щоб агент одним викликом бачив статус, помилки та імена вихідних файлів.

---

## 5. Інтеграція в UI (Electron)

1. **`batch-page.tsx`:**
   - вибір збереженого пресета через `SearchableSelect` (із локалізованим `ariaLabel` та `menuPortal`);
   - кнопка збереження поточних налаштувань як нового пресета;
   - поле **«Шаблон іменування»** (`{project}_{speaker}_{index}`) з живим прев’ю результату (`demo_narrator_001.wav`);
   - панель/кнопка **«Звіт запуску»** з вибором формату (**JSON**, **CSV**, **HTML**) і кнопкою завантаження.
2. **`watch-folder.tsx`:**
   - можливість обрати пресет для автоматично знайдених файлів у вибраній папці.
3. **i18n:** додавання всіх нових ключів в усі **22** файли `electron/src/renderer/src/i18n/locales/*.json` з перевіркою `bun run --cwd electron locale:check` та `tests/test_locale_parity.py`.

---

## 6. Етапи впровадження та перевірка

### Етап 1. Бекенд-сервіси та схеми

1. Створити `backend/schemas/batch_automation.py`.
2. Створити `backend/services/batch_automation.py`:
   - шаблонізатор імен `resolve_output_filename` + дедуплікація;
   - CRUD пресетів `list_presets`, `save_preset`, `delete_preset`;
   - генератор звітів `build_batch_report`, `render_report_csv`, `render_report_html`, `resolve_report_file`.
3. Інтегрувати `naming_template` та `preset_id` у `backend/api/routers/batch.py`.
4. Написати unit-тести `tests/backend/services/test_batch_automation.py` (шаблони, невідомі ключі, колізії імен, CSV-injection захист, HTML-екранування, пресети).

### Етап 2. HTTP API та MCP

1. Створити `backend/api/routers/batch_automation.py` і підключити в `backend/main.py` (або `batch.py`).
2. Додати MCP-інструменти `list_batch_presets` та `create_batch_report` у `backend/mcp_server.py`.
3. Оновити `mobile/contract/openapi.json` через `uv run python scripts/export_openapi.py`.
4. Написати API-тести `tests/backend/api/routers/test_batch_automation.py`.

### Етап 3. Фронтенд (Electron UI) та i18n

1. Створити `electron/src/shared/api/batch-automation.ts` і клієнт у `electron/src/renderer/src/features/batch/`.
2. Оновити `batch-page.tsx` та `watch-folder.tsx` (пресети, live-прев’ю шаблону, експорт звітів JSON/CSV/HTML).
3. Оновити всі 22 файли локалей і додати UI-тести.

### Етап 4. Верифікація

- `uv run pytest tests/backend/services/test_batch_automation.py tests/backend/api/routers/test_batch_automation.py tests/test_locale_parity.py tests/test_mobile_contract.py`
- `bun run --cwd electron typecheck && bun run --cwd electron test`
