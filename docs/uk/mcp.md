# MCP-сервер — керування голосом та проєктами для AI-агентів

**Мова:** [English](../mcp.md) | Українська

**YAROVISION voice** має вбудований [MCP](https://modelcontextprotocol.io/)-сервер, змонтований безпосередньо на бекенді за адресою `/mcp` (Streamable HTTP, а також `stdio` через `python -m backend.mcp_server`). Це дозволяє AI-агентам (`DeepSeek Harness / dsh`, Claude Code, Cursor, Codex CLI, Hermes) синтезувати мовлення, клонувати голоси, транскрибувати аудіо, запускати відеодубляж і керувати проєктами локально.

## Інструменти (27 MCP tools)

### Синтез, клонування та дизайн голосу
| Інструмент | Призначення |
| :--- | :--- |
| `generate_speech` | Генерує мовлення (за замовчуванням WAV; у режимі `files`/`both` також `ogg` або `opus` за наявності `ffmpeg`). Підтримує `profile_id`, `language`, `paragraph_gap_ms` (0–5000), `trim_engine_silence` та теги `[pause 800ms]`, `[slow]`, `[fast]`, `[emphasis]`, `[spell]`. |
| `clone_voice` | Створює новий голосовий профіль (`profile_id`) із референсного аудіо (`ref_audio_base64` або `ref_audio_path` у межах `OMNIVOICE_MCP_BASE_PATH`). |
| `describe_voice` | Перетворює текстовий опис на атрибути дизайну голосу (стать, вік, тембр, стиль, акцент) без збереження профілю. |
| `design_voice` | Створює **design**-профіль із текстового опису та повертає `profile_id` для `generate_speech`. |
| `list_voices` / `get_voice` | Перелік збережених голосових профілів і деталі конкретного профілю. |
| `search_gallery_voices` | Пошук у локальній галереї голосів за `query` / `category` (`limit` 1–100). |
| `list_personalities` / `list_languages` / `list_engines` | Доступні стилі/персони, мови (646) та встановлені TTS/ASR/LLM-рушії. |

### Транскрибація, дубляж та історія
| Інструмент | Призначення |
| :--- | :--- |
| `transcribe` | Розпізнає аудіо (`audio_base64` або `audio_path` у межах `OMNIVOICE_MCP_BASE_PATH`) у текст (646 мов). |
| `start_dub_prep` | Неблокуючий старт підготовки відеодубляжу з `media_path` (витягування аудіо, опціональна сепарація Demucs); повертає `job_id` і `task_id`. |
| `list_dub_history` | 30 останніх завдань дубляжу без громіздких сегментів. |
| `list_history` / `get_recent_history` / `get_generation` | Останні генерації та деталі конкретного запису. |

### Проєкти, Pro-експорт, пакетні звіти та черга задач
| Інструмент | Призначення |
| :--- | :--- |
| `list_projects` / `get_project` | Збережені студійні проєкти (`limit` 1–200) та деталі проєкту (`state` > 20 КБ замінюється на `state_omitted`). |
| `export_delivery_package` | Експортує пакет доставки проєкту (майстер-аудіо, стеми, субтитри, маніфест). |
| `list_batch_presets` / `create_batch_report` | Перелік збережених пресетів пакетної автоматизації та генерація звітів (`json` / `csv` / `html`). |
| `list_project_revisions` / `create_project_revision` / `compare_project_revisions` / `restore_project_revision` | Повний цикл роботи з історією версій проєкту (`0021_project_revisions`): перегляд, створення знімка, порівняння та відкат. |
| `list_jobs` / `get_job_status` | Моніторинг фонових задач (`pending`, `running`, `done`, `failed`, `cancelled`) без блокування; використовується оркестратором для `busy_check`. |
| `check_health` | Стан бекенду та активний GPU/пристрій. |

## Режим виводу та змінні середовища

Для AI-агентів категорично небажано отримувати base64-аудіо в контекстне вікно LLM, тому для Docker та `harness` обов’язково налаштовуються такі змінні:

| Змінна | Значення | Призначення |
| :--- | :--- | :--- |
| `OMNIVOICE_MCP_OUTPUT_MODE` | `files` (рекомендовано для агентів) · `resources` · `both` | У режимі `files` повертає `audio_url` і `output_path` на диску замість `wav_base64` у контексті LLM. |
| `OMNIVOICE_MCP_BASE_PATH` | Напр. `/data/media` | Файлова пісочниця для `transcribe(audio_path=...)`, `clone_voice(ref_audio_path=...)`, `start_dub_prep(media_path=...)` та запису результатів у режимі `files`. |
| `OMNIVOICE_MCP_ALLOWED_HOSTS` | Напр. `voicestudio,voicestudio:3900,host.docker.internal,host.docker.internal:3900` | Розширює DNS-rebinding allowlist FastMCP поза `localhost`, щоб агенти з інших Docker-контейнерів (`control-net`) або через `host.docker.internal` могли звертатися до `/mcp`. |
| `OMNIVOICE_MCP_TIMEOUT_S` | Секунди | Фіксований таймаут очікування інструментів (інакше наслідується бюджет бекенду + 30 с, мінімум 120 с). |
| `OMNIVOICE_SERVER_MODE` | `1` | Обов’язково в Docker для роботи за NAT; потребує `OMNIVOICE_API_KEY` для адміністративних операцій. |

## Підключення (Streamable HTTP)

Базовий URL: `http://127.0.0.1:3900/mcp/` (або `http://voicestudio:3900/mcp/` усередині мережі Docker, `http://host.docker.internal:3900/mcp/` із контейнера на macOS).

- Для прив’язки клієнта до конкретного голосу передавайте заголовок `X-OmniVoice-Client-Id` (напр. `agent-voicestudio`).
- Для адміністративних і серверних викликів у Docker передавайте `Authorization: Bearer <OMNIVOICE_API_KEY>`.
