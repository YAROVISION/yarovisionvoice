# План реалізації: Preflight-перевірка проєкту (Project Preflight Check)

**Статус:** план до реалізації  
**Сфера:** повністю локальна функція десктопного застосунку Electron + FastAPI/Python (та Docker-збірки) без хмарних викликів  
**Пов’язаний документ:** [spec/project-change-plan.md](project-change-plan.md) (перший крок перед реалізацією *Delivery packages*)

---

## Мета функції

Забезпечити автоматичну комплексну перевірку готовності проєкту **до** фінального експорту, пакування клієнтського пакета або передачі результатів замовнику:

- виявлення відсутніх, порожніх або пошкоджених аудіо-/відеофайлів на диску;
- знаходження незавершених, застарілих або аварійних завдань генерації;
- перевірка цілісності голосових профілів, прив’язок дикторів і перекладів/таймкодів субтитрів;
- виявлення колізій і небезпечних імен вихідних файлів;
- надання структурованого звіту в UI з **прямим переходом** до проблемного сегмента, розділу чи завдання.

---

## 1. Поточна технічна база в репозиторії

Реалізація спирається на вже наявні модулі та контракти без дублювання логіки:

| Шар | Наявний модуль | Що перевикористовуємо |
| --- | --- | --- |
| **БД та проєкти дубляжу** | `backend/api/routers/projects.py` | Таблиця `studio_projects` (`id`, `name`, `video_path`, `audio_path`, `duration`, `state_json`, `updated_at`), автентифікація через `require_consumer_reads_admin_writes` |
| **Валідація бандлів** | `backend/services/project_bundle.py` | Перевірки структури `draft` (`_validate_desktop_draft`), лімітів розмірів, наявності ассетів (`archive_path`, `_ALLOWED_EXT`) |
| **Безпека шляхів** | `backend/core/path_security.py` | `resolve_within`, `safe_filename`, `portable_filename`, `UnsafePath` |
| **Черга та історія задач** | `backend/core/job_store.py`, `backend/api/routers/longform_jobs.py`, `backend/api/routers/batch.py` | Стани задач `jobs` (`done`/`failed`/`running`/`pending`), події `job_events`, пакетні записи `.queued.json` та результати в `OUTPUTS_DIR` |
| **UI дубляжу** | `electron/src/renderer/src/features/dub/dub-issue-state.ts`, `dub-issues.tsx` | Існуючі перевірки сегментів (`dubSegmentIssues`: `short`, `missing`, `timing`, `qc`, `fast`) і механізм фокусування `onFocus(segment.id)` |
| **UI аудіокниг/історій** | `electron/src/renderer/src/features/longform/validation-warnings.tsx` | Існуючі попередження сценарію (`empty_chapter`, `unknown_tag`, `unknown_voice`, `emotion_ignored`) |

---

## 2. Архітектура та потік даних

Уся важка перевірка стану проєкту, файлів на диску, імен і задач живе в чистому Python-сервісі `backend/services/project_preflight.py` (без імпорту `torch`/`numpy`, щоб легко тестуватись і працювати миттєво).

```mermaid
flowchart LR
    UI["UI (Projects / Dub / Audiobook / Batch)"] -->|"GET /projects/{id}/preflight\nабо POST /projects/preflight"| Router["backend/api/routers/project_preflight.py\n(вкладений у projects.router)"]
    Router --> Service["backend/services/project_preflight.py\n(PreflightReport)"]
    Service --> DB["SQLite (studio_projects, voice_profiles, jobs)"]
    Service --> FS["Санкціоновані каталоги\n(OUTPUTS_DIR / VOICES_DIR / DATA_DIR)"]
    Service -->|"JSON звіт + target-координати"| Router
    Router --> UI
    UI -->|"Клік «Перейти»"| Nav["Фокус на сегменті / рядку / завданні"]
```

### API-ендпоінти

1. **`GET /projects/{project_id}/preflight`**
   - Перевіряє збережений проєкт із таблиці `studio_projects` за `project_id`.
   - Завантажує `state_json`, `video_path`, `audio_path`, зв’язані профілі голосів та останні задачі.
   - Повертає `404`, якщо проєкту не існує.

2. **`POST /projects/preflight`**
   - Приймає поточний стан із клієнта для `kind: "dub" | "audiobook" | "stories" | "batch"` (і необов’язковий `project_id`), щоб перевіряти **незбережені в БД** чернетки `DubSession`, проєкти `Audiobook`/`Stories` (які живуть у IndexedDB/Zustand) або вибрану пакетну вибірку `Batch`.

### Критичне правило безпеки шляхів (Path-Existence Oracle Prevention)

Клієнтський JSON у `POST /projects/preflight` **ніколи** не може змусити бекенд перевіряти довільні абсолютні шляхи на файловій системі (інакше будь-який клієнт міг би зондувати існування файлів ОС через `POST`).

- Шляхи, передані у тілі `POST /projects/preflight`, перевіряються **виключно** в межах санкціонованих коренів (`OUTPUTS_DIR`, `VOICES_DIR`, `DATA_DIR`) через `resolve_within(...)`. Будь-який вихід за межі кореня відхиляється як `unsafe_asset_path` без звернення до ФС.
- Перевірка довільного шляху вихідного відео/аудіо (`video_path`, `audio_path`) дозволена **лише** тоді, коли цей шлях узято безпосередньо з довіреного запису в SQLite (`studio_projects` або `batch` для вказаного `project_id`/`job_id`).
- У відповідь `PreflightReport` ніколи не повертаються повні абсолютні шляхи ОС — лише відносні імена файлів та безпечні ідентифікатори.

---

## 3. Контракт даних (`PreflightReport`)

Спільні Pydantic-схеми в `backend/schemas/preflight.py` та дзеркальні TypeScript-типи в `electron/src/shared/api/preflight.ts` (автоматично потрапляють у `mobile/contract/openapi.json`):

```ts
export type PreflightSeverity = 'error' | 'warning' | 'info';
export type PreflightCategory = 'files' | 'jobs' | 'voices' | 'captions' | 'naming';
export type PreflightProjectKind = 'dub' | 'audiobook' | 'stories' | 'batch';

export interface PreflightTarget {
  kind: PreflightProjectKind;
  project_id?: string | null;
  segment_id?: string | null;
  chapter_index?: number | null;
  line_id?: string | null;
  job_id?: string | null;
  profile_id?: string | null;
  language?: string | null;
  field?: string | null;
}

export interface PreflightIssue {
  id: string;                 // детермінований ключ для React list key
  code: string;               // напр. "missing_segment_audio"
  severity: PreflightSeverity;
  category: PreflightCategory;
  target: PreflightTarget;
  params: Record<string, string | number | boolean>; // безпечні параметри для i18n
  fix_action?: 'locate' | 'regenerate' | 'open_cast' | 'rename' | 'open_batch' | null;
}

export interface PreflightSummary {
  ok: boolean;                // true, коли error_count === 0 і warning_count === 0
  blocking: boolean;          // true, коли error_count > 0
  error_count: number;
  warning_count: number;
  info_count: number;
  checked_at: number;
}

export interface PreflightReport {
  kind: PreflightProjectKind;
  project_id?: string | null;
  title: string;
  summary: PreflightSummary;
  issues: PreflightIssue[];
}
```

---

## 4. Матриця правил перевірки

| Категорія | Код правила | Рівень | Сфера | Що перевіряється і рекомендована дія |
| --- | --- | --- | --- | --- |
| `files` | `missing_source_media` | `error` | `dub`, `batch` | Вихідний відео-/аудіофайл відсутній або не читається (`video_path`/`audio_path`). Дія: переобрати джерело. |
| `files` | `missing_segment_audio` | `error` | `dub`, `audiobook`, `stories` | Репліка/сегмент має текст, але не має згенерованого аудіофайлу або файл зник із `OUTPUTS_DIR`. Дія: `regenerate` / `locate`. |
| `files` | `empty_audio_file` | `error` | Усі | Файл результату має нульовий розмір (`0` байт) або невалідний заголовок/тривалість `<= 0`. Дія: `regenerate`. |
| `files` | `unsafe_asset_path` | `error` | Усі | Шлях до ассету виходить за дозволені каталоги або містить заборонені сегменти. Дія: `locate`. |
| `jobs` | `failed_job` | `error` | `audiobook`, `stories`, `batch` | Остання задача рендеру або пакетне завдання завершилося зі статусом `failed`. Дія: `open_batch` / `locate`. |
| `jobs` | `active_job_in_progress` | `warning` | Усі | У проєкті ще триває або очікує задача (`pending`/`running`), експорт буде неповним. |
| `jobs` | `stale_segment_audio` | `warning` | `dub` | Текст, голос або швидкість сегмента змінювались після генерації поточного кліпу. Дія: `regenerate`. |
| `voices` | `missing_voice_profile` | `error` | Усі | Використаний `profile_id` видалений із `voice_profiles` або не має референсного аудіо (`ref_audio_path` / `locked_audio_path`). Дія: `open_cast`. |
| `voices` | `unassigned_speaker` | `warning` | `dub`, `stories` | Персонажу/спікеру не призначено голос (відбуватиметься відкат на голос за замовчуванням). Дія: `open_cast`. |
| `captions` | `empty_translation` | `error` | `dub` | Для цільової мови не заповнений текст перекладу при непустому оригіналі (поза режимом mute). Дія: `locate`. |
| `captions` | `caption_overlap` | `warning` | `dub` | Сусідні сегменти мають перетин таймкодів (`prev.end > next.start`) або `start >= end`. Дія: `locate`. |
| `captions` | `dub_timing_overflow` | `warning` | `dub` | Згенерована мова перевищує слот або має високий `audio_rate` / `qc_flagged`. Дія: `locate`. |
| `naming` | `duplicate_output_name` | `error` | `batch`, `audiobook`, `stories` | Два або більше елементів при експорті створюють однакове безпечне ім’я файлу (перезапис). Дія: `rename`. |
| `naming` | `unsafe_output_name` | `warning` | Усі | Ім’я проєкту/розділу/файлу містить символи, які будуть замінені `portable_filename` або дають порожню назву. Дія: `rename`. |

> **Уникнення дублювання:** для `dub` клієнт передає вже обчислений зріз або узгоджені поля сегментів, а `project_preflight.py` є єдиним джерелом правди для зведеного експортного звіту. Живі підказки під час редагування в `dub-issues.tsx` і `validation-warnings.tsx` зберігаються, а перед експортом відкривається повний `PreflightReport`.

---

## 5. Інтеграція в інтерфейс Electron

### Нові UI-компоненти

- `electron/src/renderer/src/features/projects/project-preflight-panel.tsx`:
  - Універсальна діалогова панель або вбудований блок звіту (`Dialog` / `studio-panel`), що використовує поточні змінні теми (`--card`, `--border`, `--destructive`, `--warning`, `--primary`).
  - **Зведена шапка:** бейдж статусу («Готово до передачі» / «Знайдено помилок: N, попереджень: M»), кнопка «Перевірити знову».
  - **Фільтри:** групування за серйозністю (`all` / `error` / `warning`) і категорією (`files` / `jobs` / `voices` / `captions` / `naming`) — за потреби вибору використовується `SearchableSelect` з `electron/src/shared/components/SearchableSelect.jsx` (жодних нативних `<select>`).
  - **Список проблем:** для кожного `PreflightIssue` — іконка рівня, локалізований заголовок і порада, назва/номер цільового елемента, кнопки дії:
    - **«Перейти»** (`locate`) — закриває/згортає діалог і фокусує потрібний сегмент у `Dub`, рядок/розділ у `Stories`/`Audiobook` або завдання в `Batch`.
    - **«Перегенерувати»** (`regenerate`, де застосовно) — запускає точкову регенерацію або переходить до неї.
  - **Нижня панель дій:**
    - Якщо `summary.blocking === true` (`error_count > 0`): кнопка фінального експорту заблокована з чітким поясненням, поки не виправлено критичні помилки.
    - Якщо `error_count === 0 && warning_count > 0`: кнопка «Експортувати попри попередження».
    - Якщо `summary.ok === true`: підтвердження готовності та кнопка «Продовжити експорт».

### Точки входу

1. **Сторінка «Проєкти»** (`electron/src/renderer/src/features/projects/project-library-rows.tsx`, `projects-page.tsx`):
   - Кнопка / пункт дій «Перевірити проєкт» у рядку проєкту → викликає `GET /projects/{id}/preflight` і відкриває `ProjectPreflightPanel`.
2. **Експорт дубляжу** (`electron/src/renderer/src/features/dub/dub-export-panel.tsx`):
   - Кнопка «Перевірити перед експортом» та опціональний preflight-бар перед натисканням експорту (`POST /projects/preflight` з поточною `DubSession`).
3. **Аудіокниги та Історії** (`electron/src/renderer/src/features/longform/`):
   - Кнопка «Перевірити проєкт» у панелі експорту / дій над проєктом (`POST /projects/preflight` з `kind: "audiobook" | "stories"`).
4. **Пакетні завдання** (`electron/src/renderer/src/features/batch/`):
   - Перевірка списку завдань і колізій вихідних імен (`POST /projects/preflight` з `kind: "batch"`).

---

## 6. Локалізація, контракти та тести

Згідно з вимогами `AGENTS.md`:

1. **Локалізація (i18n):**
   - Додати простір ключів `preflight.*` (заголовки категорій, описи всіх кодів із матриці правил, статуси та кнопки дій) у **всі 22 файли** `electron/src/renderer/src/i18n/locales/*.json` з реальними перекладами.
   - Перевірити через `bun run --cwd electron locale:check` та `pytest tests/test_locale_parity.py`.
2. **OpenAPI та мобільні контракти:**
   - Після додавання маршрутів у FastAPI перегенерувати `mobile/contract/openapi.json` командою `uv run python scripts/export_openapi.py` і перевірити `tests/test_mobile_contract.py`.
3. **Тестування:**
   - **Backend unit-тести** (`tests/backend/services/test_project_preflight.py`): перевірка кожного правила (`files`, `jobs`, `voices`, `captions`, `naming`), порожніх проєктів, колізій імен, застарілих сегментів.
   - **Backend API-тести** (`tests/backend/api/routers/test_project_preflight.py`): перевірка `GET /projects/{id}/preflight`, `POST /projects/preflight`, кодів `404`/`422`, ізоляції шляхів (`../`, зовнішні абсолютні шляхи у `POST` відхиляються як `unsafe_asset_path` без звернення до ФС).
   - **Frontend тести** (`electron/src/renderer/src/features/projects/project-preflight.test.tsx`): рендер звіту, фільтрація, блокування експорту при `blocking: true`, розблокування при попередженнях, виклик `onLocate` для навігації.

---

## 7. Поетапний план виконання

### Етап 1. Схеми та чистий сервіс перевірки (Backend Core)

- [x] Створити `backend/schemas/preflight.py` (Pydantic-моделі `PreflightReport`, `PreflightIssue`, `PreflightTarget`, `PreflightSummary`, `PreflightRequest`).
- [x] Створити `backend/services/project_preflight.py` з реалізацією перевірок для `dub`, `audiobook`, `stories`, `batch` і строгою валідацією шляхів через `resolve_within`.
- [x] Покрити всі правила та кейси безпеки unit-тестами у `tests/backend/services/test_project_preflight.py`.

### Етап 2. API-маршрути та OpenAPI-контракт

- [x] Створити `backend/api/routers/project_preflight.py` (`GET /projects/{project_id}/preflight`, `POST /projects/preflight`) і підключити до `backend/api/routers/projects.py`.
- [x] Додати API-тести у `tests/backend/api/routers/test_project_preflight.py`.
- [x] Перегенерувати `mobile/contract/openapi.json` (`uv run python scripts/export_openapi.py`) і перевірити `tests/test_mobile_contract.py`.

### Етап 3. Frontend UI та i18n (Electron Renderer)

- [x] Створити типи та клієнт у `electron/src/shared/api/preflight.ts`.
- [x] Створити компонент `electron/src/renderer/src/features/projects/project-preflight-panel.tsx` та підключити точки входу в `projects-page.tsx`, `dub-export-panel.tsx`, `longform`, `batch`.
- [x] Додати ключі `preflight.*` до всіх 22 локалей у `electron/src/renderer/src/i18n/locales/*.json`.
- [x] Написати тести компонента (`project-preflight.test.tsx`).

### Етап 4. Верифікація перед здачею

- [x] Python: `HF_HUB_OFFLINE=1 uv run pytest tests/backend/services/test_project_preflight.py tests/backend/api/routers/test_project_preflight.py tests/test_locale_parity.py tests/test_mobile_contract.py`
- [x] Python lint/types: `uv run ruff check && uv run ty check --exit-zero-on-warning`
- [x] Electron: `bun run --cwd electron locale:check && bun run --cwd electron typecheck && bun run --cwd electron test`

---

## Критерії готовності (Definition of Done)

1. Перевірка запускається як зі сторінки «Проєкти», так і перед експортом у `Dubbing`, `Audiobook/Stories` і `Batch`, повністю офлайн і без звернень до зовнішніх сервісів.
2. Повернений звіт точно вказує на проблемний елемент і дозволяє в один клік перейти до нього в редакторі.
3. Позакореневі шляхи з клієнтського запиту ніколи не перевіряються на ФС і не розкривають структуру диска.
4. Усі 22 локалі, `openapi.json`, `ruff`, `ty` та тести Electron/Python проходять без помилок.
