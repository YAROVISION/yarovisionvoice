# План реалізації: Пакети доставки (Delivery Packages)

**Статус:** план до реалізації  
**Сфера:** повністю локальна функція десктопного застосунку Electron + FastAPI/Python + MCP-інструмент для ШІ-агентів (без хмарних викликів)  
**Пов’язані документи:** [spec/project-change-plan.md](project-change-plan.md), [spec/project-preflight-plan.md](project-preflight-plan.md)

---

## Мета функції

Забезпечити формування **готового клієнтського ZIP-пакета доставки** для передачі результату замовнику, публікації або подальшої обробки ШІ-агентом / зовнішнім пайплайном:

- збір **лише фінальних артефактів** (фінальне аудіо, субтитри `.srt` / `.vtt`, нотатки проєкту) без проміжних чернеток, кешу та службових секретів;
- генерація машиночитаного **`manifest.json`** зі списком файлів, метаданими проєкту та контрольними сумами **SHA-256**;
- інтеграція з **Preflight-перевіркою** (`backend/services/project_preflight.py`), щоб пакет не збирався з критичними помилками (відсутні файли, незавершені задачі);
- надання одного детермінованого **API-ендпоінта** та **MCP-інструмента** (`backend/mcp_server.py`), щоб ШІ-агент міг зібрати й перевірити результат одним викликом.

---

## 1. Поточна технічна база в репозиторії

Реалізація перевикористовує наявні модулі без дублювання логіки архівування та безпеки:

| Шар | Наявний модуль | Що перевикористовуємо |
| --- | --- | --- |
| **Пакування ZIP і маніфест** | `backend/services/project_bundle.py` | `write_bundle`, `digest` (SHA-256), `archive_path`, `clean_document`, ліміти `MAX_TOTAL` / `MAX_MEMBER` / `MAX_FILES` |
| **Експорт/стрімінг і retention** | `backend/api/routers/project_bundles.py` | `_BundleResponse` (захист активних завантажень від видалення), політика очищення (`EXPORT_RETENTION_SECONDS`, `MAX_RETAINED_EXPORTS`) |
| **Preflight-валідація** | `backend/services/project_preflight.py` | Перевірка готовності проєкту (`PreflightReport`) перед пакуванням |
| **Безпека шляхів** | `backend/core/path_security.py` | `resolve_within`, `safe_filename`, `portable_filename`, `UnsafePath` |
| **Проєкти та задачі** | `backend/api/routers/projects.py`, `backend/api/routers/batch.py`, `backend/api/routers/longform_jobs.py` | Джерела фінальних аудіофайлів, субтитрів і метаданих для `dub`, `audiobook`, `stories`, `batch` |
| **ШІ-агент (MCP)** | `backend/mcp_server.py` | Реєстрація MCP-інструмента для формування та отримання delivery-пакета |
| **UI проєктів і локалі** | `electron/src/renderer/src/features/projects/`, `electron/src/renderer/src/i18n/locales/*.json` | Кнопка та діалог експорту у UI + переклади в усіх 21 локалі |

---

## 2. Структура клієнтського ZIP-пакета

На відміну від внутрішнього формату `voicestudio.project` (який призначений для перенесення редагованих чернеток між пристроями), клієнтський пакет має плоску, зрозумілу людині та агенту структуру:

```text
<project_slug>_delivery_<YYYYMMDD_HHMMSS>.zip
├── manifest.json          # Версія формату, назва проєкту, дата, preflight-статус, SHA-256 усіх файлів
├── NOTES.md               # Нотатки проєкту (опис, мова, голоси/диктор, коментар користувача/агента)
├── audio/
│   └── <safe_name>.wav    # Або .mp3/.flac (фінальні аудіофайли/доріжки)
└── subtitles/
    ├── <safe_name>.srt    # Субтитри SRT (якщо увімкнено і наявні)
    └── <safe_name>.vtt    # Субтитри VTT (якщо увімкнено і наявні)
```

### Гарантії безпеки вмісту

- Жодних API-ключів, токенів (`HF_TOKEN`), cookies, абсолютних локальних шляхів ОС (`C:\Users\...`, `/Users/...`), внутрішніх записів БД або файлів моделей.
- Усі імена всередині архіву нормалізуються через `safe_filename` / `archive_path` без `..` і з перевіркою унікальності (усунення колізій імен).
- Якщо клієнт передає шляхи активів у `POST`-запиті, бекенд перевіряє їх **виключно** в межах санкціонованих директорій (`OUTPUTS_DIR`, `VOICES_DIR`, `DUB_DIR`, `DATA_DIR`) через `resolve_within(...)`.

---

## 3. Архітектура та потік даних

```mermaid
flowchart LR
    UI["UI (Projects / Dub / Audiobook / Batch)"] -->|"POST /delivery-packages"| Router["backend/api/routers/delivery_packages.py"]
    Agent["ШІ-агент (MCP)"] -->|"tool: export_delivery_package"| MCP["backend/mcp_server.py"]
    MCP --> Service["backend/services/delivery_package.py"]
    Router --> Service
    Service --> Preflight["project_preflight.py\n(опційний preflight-gate)"]
    Service --> DB["SQLite (studio_projects, jobs)"]
    Service --> FS["Санкціоновані каталоги\n(OUTPUTS_DIR / DUB_DIR)"]
    Service --> Bundle["project_bundle.py\n(write_bundle + SHA-256)"]
    Bundle --> Zip["ZIP у OUTPUTS_DIR/delivery_packages/"]
    Router -->|"GET /delivery-packages/{id}/download"| Client["Завантаження ZIP (_BundleResponse)"]
```

### Ендпоінти HTTP API

1. **`POST /delivery-packages`**
   - Приймає `DeliveryPackageRequest`:
     - `kind`: `"dub" | "audiobook" | "stories" | "batch"`
     - `project_id`: `str | None` (для збережених проєктів із `studio_projects`)
     - `draft`: опційний стан чернетки (для `audiobook`/`stories`/`batch` або незбережених проєктів)
     - `include_audio`: `bool = True`
     - `subtitle_formats`: `list["srt" | "vtt"] = ["srt", "vtt"]`
     - `include_notes`: `bool = True`
     - `notes`: `str | None` (додаткові нотатки від користувача або ШІ-агента)
     - `run_preflight`: `bool = True`
     - `allow_warnings`: `bool = True` (якщо `preflight` повернув `error`, повертає `409 Conflict` зі звітом `PreflightReport`)
   - Повертає `DeliveryPackageResponse`: `package_id`, `filename`, `size_bytes`, `download_url`, `manifest`, `preflight`.
2. **`GET /delivery-packages`**
   - Список збережених пакетів доставки (метадані, час створення, розмір, статус) для повторного завантаження.
3. **`GET /delivery-packages/{package_id}/download`**
   - Віддає ZIP-архів через `_BundleResponse` з безпечним ім’ям файлу.

---

## 4. Контракт даних (`backend/schemas/delivery_package.py` + TypeScript)

Спільні Pydantic-схеми в `backend/schemas/delivery_package.py` та дзеркальні типи в `electron/src/shared/api/delivery-package.ts` (синхронізовані через `scripts/export_openapi.py` з `mobile/contract/openapi.json`):

- `DeliveryPackageFileEntry`: `archive_path`, `kind` (`"audio" | "subtitles" | "notes" | "manifest"`), `size_bytes`, `sha256`.
- `DeliveryManifest`: `format` (`"yarovision.delivery"`), `version` (`1`), `created_at`, `project_name`, `project_kind`, `preflight_status`, `files: DeliveryPackageFileEntry[]`.
- `DeliveryPackageRequest` / `DeliveryPackageResponse`.

---

## 5. Інтеграція для ШІ-агента (MCP + API)

У `backend/mcp_server.py` додається інструмент **`export_delivery_package`**:

- **Вхід:** `project_id` (або `kind` + ідентифікатори задач), `subtitle_formats`, `notes`, `run_preflight`.
- **Поведінка:**
  1. Запускає `project_preflight` (якщо `run_preflight=True`). Якщо є блокувальні `error` — повертає агенту структурований перелік проблем без створення битого ZIP.
  2. Формує клієнтський ZIP через `backend/services/delivery_package.py`.
  3. Повертає агенту компактний JSON: `package_id`, `local_archive_path` (тільки для локального MCP-клієнта за потреби), `download_url`, `size_bytes`, список файлів з `sha256` та короткий підсумок.
- **Чому це оптимально для агента:** агент отримує один атомарний інструмент замість 4–6 окремих викликів (пошук аудіо, витяг SRT/VTT, генерація нотаток, перевірка цілісності, архівування).

---

## 6. Інтеграція в UI (Electron)

1. **Кнопка «Пакет доставки (ZIP)»** у:
   - рядку проєкту / панелі деталей в `electron/src/renderer/src/features/projects/` (поруч із кнопкою preflight-перевірки);
   - панелі експорту дубляжу (`dub-export-panel.tsx`);
   - панелі завершеної книги/пакета (`longform-page.tsx`, `batch-page.tsx`).
2. **Модальне вікно / панель налаштування пакета:**
   - чекбокси: Аудіо, Субтитри (`SRT`, `VTT`), Нотатки проєкту (текстове поле `notes`);
   - вбудований індикатор Preflight (якщо є `error` — кнопка переходу до виправлення, якщо `warning` — попередження з можливістю підтвердити);
   - після збірки — миттєве збереження ZIP через стандартний діалог збереження файлу або завантаження.
3. **i18n:** усі нові ключі додаються в усі **21** файл `electron/src/renderer/src/i18n/locales/*.json` з перевіркою через `bun run --cwd electron locale:check` та `tests/test_locale_parity.py`.

---

## 7. Етапи впровадження та перевірка

### Етап 1. Бекенд-сервіс і схеми

1. Створити `backend/schemas/delivery_package.py`.
2. Створити `backend/services/delivery_package.py`:
   - збір фінальних аудіодоріжок для `dub`, `audiobook`, `stories`, `batch`;
   - генерація/копіювання `.srt` і `.vtt` (перевикористати наявні форматтери субтитрів із модуля дубляжу/транскрипції);
   - генерація `NOTES.md` та `manifest.json` (формат `yarovision.delivery`, `version: 1`, `sha256` через `project_bundle.digest`);
   - пакування через `project_bundle.write_bundle` у `OUTPUTS_DIR/delivery_packages/<uuid>/`.
3. Написати unit-тести в `tests/backend/services/test_delivery_package.py` (перевірка структури ZIP, SHA-256, фільтрації секретів, захисту шляхів `UnsafePath`, колізій імен).

### Етап 2. HTTP API та MCP-інструмент

1. Створити `backend/api/routers/delivery_packages.py` і підключити роутер у `backend/main.py`.
2. Додати політику очищення старих пакетів (`_prune_delivery_packages`) за аналогією з `project_bundles.py`.
3. Додати інструмент `export_delivery_package` у `backend/mcp_server.py`.
4. Оновити OpenAPI-контракт: `uv run python scripts/export_openapi.py`.
5. Написати API- і MCP-тести в `tests/backend/api/routers/test_delivery_packages.py` (включаючи `409` при проваленому preflight, `400` при unsafe path, `200` на завантаження ZIP).

### Етап 3. Фронтенд (Electron UI) та i18n

1. Додати клієнтський модуль `electron/src/shared/api/delivery-package.ts` і `electron/src/renderer/src/features/projects/delivery-package-dialog.tsx`.
2. Підключити кнопку експорту в `Projects`, `Dub`, `Longform`, `Batch`.
3. Додати переклади у всі 21 файл локалей.
4. Написати UI-тести (`delivery-package.test.tsx`).

### Етап 4. Верифікація

- `uv run pytest tests/backend/services/test_delivery_package.py tests/backend/api/routers/test_delivery_packages.py tests/test_mobile_contract.py tests/test_locale_parity.py`
- `bun run --cwd electron typecheck && bun run --cwd electron test`
