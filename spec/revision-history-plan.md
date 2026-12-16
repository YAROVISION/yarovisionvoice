# План реалізації: Історія версій проєкту (Revision History)

**Статус:** план до реалізації  
**Сфера:** повністю локальна функція десктопного застосунку Electron + FastAPI/SQLite + MCP-інструменти для ШІ-агентів (без хмарних викликів)  
**Пов’язані документи:** [spec/project-change-plan.md](project-change-plan.md), [spec/project-preflight-plan.md](project-preflight-plan.md), [spec/delivery-packages-plan.md](delivery-packages-plan.md)

---

## Мета функції

Забезпечити надійне збереження, порівняння та миттєвий відкат версій проєкту (дубляж, аудіокниги, історії) **без повторної генерації аудіо**:

- **Іменовані знімки (Revisions) у SQLite:** збереження стану проєкту (`state_json`, посилання на згенеровані аудіофайли/дублі, примітка користувача або ШІ-агента, автор/джерело зміни, час створення).
- **Порівняння (Diff) двох версій:** перегляд змін у тексті, перекладах, призначених голосах, таймінгах та наборі згенерованих дублів.
- **Безпечний відкат (Restore):** відновлення попередньої версії проєкту; перед самим відкатом автоматично створюється резервний знімок поточного стану, щоб сам відкат теж можна було скасувати.
- **Керування через ШІ-агента (MCP + API):** атомарні інструменти для створення чекпоінта перед ризикованими правками, перегляду історії та відкату.

---

## 1. Поточна технічна база в репозиторії

| Шар | Наявний модуль | Що перевикористовуємо |
| --- | --- | --- |
| **БД та міграції** | `backend/core/db.py`, `backend/migrations/versions/0020_pronunciation_context.py` | Ідемпотентні Alembic-міграції (`0021_project_revisions`) + синхронне оновлення `_BASE_SCHEMA` |
| **Проєкти** | `backend/api/routers/projects.py` | Таблиця `studio_projects` (`id`, `name`, `video_path`, `audio_path`, `duration`, `state_json`, `updated_at`), маршрути `/projects/*` |
| **Аудіо та безпека** | `backend/core/path_security.py`, `backend/services/project_bundle.py` | `resolve_within`, `digest` (SHA-256) для фіксації аудіо-артефактів без дублювання великих WAV-файлів |
| **ШІ-агент (MCP)** | `backend/mcp_server.py` | Реєстрація MCP-інструментів для чекпоінтів, порівняння та відновлення |
| **UI та локалі** | `electron/src/renderer/src/features/projects/`, `electron/src/renderer/src/i18n/locales/*.json` | Діалог/панель історії версій у `Projects`, переклади в усіх 22 локалях |

---

## 2. Схема БД (Alembic-міграція `0021_project_revisions`)

Створити нову таблицю `project_revisions` (ідемпотентно через `CREATE TABLE IF NOT EXISTS` в `0021_project_revisions.py` та у `_BASE_SCHEMA` в `backend/core/db.py`):

- `id TEXT PRIMARY KEY` (UUID)
- `project_id TEXT NOT NULL` (ID проєкту з `studio_projects` або клієнтського longform-проєкту)
- `project_kind TEXT NOT NULL DEFAULT 'dub'` (`'dub' | 'audiobook' | 'stories'`)
- `revision_number INTEGER NOT NULL` (автоінкремент у межах `project_id`: `1, 2, 3...`)
- `label TEXT` (коротка назва версії, напр. `"v1 — спокійний голос"`)
- `note TEXT` (детальна примітка користувача або агента)
- `source TEXT NOT NULL DEFAULT 'user'` (`'user' | 'agent' | 'auto_before_restore'`)
- `state_json TEXT NOT NULL` (повний JSON-знімок стану проєкту, очищений від секретів)
- `audio_refs_json TEXT NOT NULL DEFAULT '[]'` (список відносних шляхів до дублів у `OUTPUTS_DIR`/`DUB_DIR` + їхніх SHA-256 для перевірки наявності)
- `created_at REAL NOT NULL`
- Індекс: `CREATE INDEX IF NOT EXISTS idx_project_revisions_lookup ON project_revisions (project_id, revision_number DESC)`

### Чому без перегенерації аудіо

Знімок зберігає не лише текст/таймінги, а й посилання (`audio_refs_json`) на вже згенеровані аудіодоріжки/сегменти в `DUB_DIR`/`OUTPUTS_DIR`. Поки файли дублів не видалені, відкат миттєво повертає їх у робочий стан; якщо якийсь файл був видалений з диска, API та UI чесно повідомляють про це (через інтеграцію з `project_preflight.py`).

---

## 3. Архітектура, сервіс та HTTP API

```mermaid
flowchart LR
    UI["Electron Projects / Dub / Longform UI"] -->|"GET/POST /projects/{id}/revisions\nGET /projects/{id}/revisions/compare\nPOST /projects/{id}/revisions/{rev_id}/restore"| Router["backend/api/routers/project_revisions.py"]
    Agent["ШІ-агент (MCP)"] -->|"create_revision\nlist_revisions\nrestore_revision"| MCP["backend/mcp_server.py"]
    MCP --> Service["backend/services/project_revisions.py"]
    Router --> Service
    Service --> DB["SQLite (studio_projects, project_revisions)"]
    Service --> Diff["Структурний Diff\n(сегменти, переклади, голоси, таймінги)"]
```

### Ендпоінти HTTP API (`backend/api/routers/project_revisions.py`, вкладений у `projects.router`)

1. **`GET /projects/{project_id}/revisions`** — список усіх ревізій проєкту (найновіші зверху, без важкого `state_json` у списку).
2. **`POST /projects/{project_id}/revisions`** — створити нову ревізію (для `dub` бере стан із `studio_projects` або переданий `snapshot`; для `audiobook`/`stories` приймає `snapshot`).
3. **`GET /projects/{project_id}/revisions/compare?from_id=...&to_id=...`** — порівняння двох ревізій:
   - кількість змінених, доданих і видалених сегментів / розділів;
   - зміни голосу, цільової мови, тексту та таймінгів;
   - зміни у списку аудіо-артефактів (і чи доступні відповідні файли на диску).
4. **`POST /projects/{project_id}/revisions/{revision_id}/restore`** — відкат до вибраної ревізії:
   - для збереженого `dub`-проєкту автоматично створює резервну ревізію (`source='auto_before_restore'`) поточного стану, оновлює `studio_projects.state_json` та `updated_at`, і повертає відновлений стан;
   - для `audiobook`/`stories` повертає відновлений `snapshot`, який UI (або агент) застосовує в сесію.
5. **`DELETE /projects/{project_id}/revisions/{revision_id}`** — видалення окремої ревізії.

---

## 4. Інтеграція для ШІ-агента (MCP)

У `backend/mcp_server.py` додаються інструменти:

1. **`list_project_revisions(project_id)`** (`read_only`) — повертає список версій з номером, назвою, приміткою, джерелом (`user`/`agent`) та часом створення.
2. **`create_project_revision(project_id, label, note)`** (`creates`) — створює чекпоінт перед серією змін агента.
3. **`compare_project_revisions(project_id, from_id, to_id)`** (`read_only`) — компактний структурований diff двох версій.
4. **`restore_project_revision(project_id, revision_id)`** (`creates`) — безпечний відкат до збереженої версії (із попереднім авто-чекпоінтом).

---

## 5. Інтеграція в UI (Electron) та i18n

1. **Кнопка «Історія версій»** у рядку проєкту в `electron/src/renderer/src/features/projects/project-library-rows.tsx` (поруч із `Preflight` і `Delivery package`).
2. **Діалог `ProjectRevisionsDialog`:**
   - форма швидкого збереження нової версії (назва + примітка);
   - список збережених ревізій із бейджем джерела (`Користувач` / `Агент` / `Авто-бекап`), датою та приміткою;
   - вибір двох ревізій для **порівняння (Diff)** — показ змінених сегментів/параметрів;
   - кнопка **«Відновити версію»** (з підтвердженням і сповіщенням про авто-бекап).
3. **i18n:** додавання всіх нових ключів в усі **22** файли `electron/src/renderer/src/i18n/locales/*.json` із перевіркою `bun run --cwd electron locale:check` та `tests/test_locale_parity.py`.

---

## 6. Етапи впровадження та перевірка

### Етап 1. Міграція БД, схеми та сервіс

1. Додати Alembic-міграцію `backend/migrations/versions/0021_project_revisions.py` (від `0020_pronunciation_context`) і таблицю в `_BASE_SCHEMA` (`backend/core/db.py`).
2. Створити `backend/schemas/revisions.py` (`ProjectRevisionCreate`, `ProjectRevisionSummary`, `ProjectRevisionDetail`, `RevisionCompareResult`, `RevisionRestoreResult`).
3. Створити `backend/services/project_revisions.py`: збереження знімків (із очищенням секретів через `project_bundle.clean_document`), обчислення diff, безпечний відкат із `auto_before_restore`.
4. Написати unit-тести `tests/backend/services/test_project_revisions.py` та тест міграції.

### Етап 2. HTTP API та MCP

1. Створити `backend/api/routers/project_revisions.py` і підключити в `backend/api/routers/projects.py`.
2. Додати 4 MCP-інструменти в `backend/mcp_server.py`.
3. Оновити `mobile/contract/openapi.json` через `uv run python scripts/export_openapi.py`.
4. Написати API-тести `tests/backend/api/routers/test_project_revisions.py`.

### Етап 3. Фронтенд (Electron UI) та i18n

1. Створити `electron/src/shared/api/revisions.ts` і клієнт/діалог у `electron/src/renderer/src/features/projects/`.
2. Підключити кнопку в `project-library-rows.tsx` та діалог у `projects-page.tsx`.
3. Оновити всі 22 файли локалей і додати UI-тести.

### Етап 4. Верифікація

- `uv run pytest tests/backend/services/test_project_revisions.py tests/backend/api/routers/test_project_revisions.py tests/test_locale_parity.py tests/test_mobile_contract.py`
- `bun run --cwd electron typecheck && bun run --cwd electron test`
