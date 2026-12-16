# Локальна платформа мовлення та API

**Мова:** [English](../speech-platform.md) | Українська

**YAROVISION voice** працює як десктопний застосунок (Electron) і як локальний headless-сервіс мовлення на порту `3900`.

## Основні точки входу

- **Відкриття можливостей:** `GET http://127.0.0.1:3900/.well-known/voicestudio-speech`
- **Healthcheck:** `GET http://127.0.0.1:3900/health`
- **OpenAI-сумісний API:**
  - `POST /v1/audio/speech` — синтез мовлення (drop-in заміна для `ArcReel` та зовнішніх клієнтів)
  - `POST /v1/audio/transcriptions` — розпізнавання аудіофайлів
  - `WS /v1/audio/transcriptions/stream` — потокове розпізнавання в реальному часі
- **ElevenLabs-сумісний API:** маршрути під `/elevenlabs`
- **MCP-сервер:** `POST /mcp/` (Streamable HTTP, 27 інструментів)
- **Черга задач і Pro-ендпоінти:**
  - `GET /api/jobs?status=running` — активні фонові задачі
  - `POST /api/projects/{project_id}/preflight` — передпроєктна перевірка (preflight)
  - `POST /api/projects/{project_id}/delivery-package` — експорт пакета доставки
  - `GET /api/projects/{project_id}/revisions` — історія версій проєкту

## Python-клієнт для скриптів

```bash
python -m backend.speech_client capabilities
python -m backend.speech_client transcribe recording.wav
```

Клієнт використовує `VOICESTUDIO_URL` або `OMNIVOICE_PORT` (за замовчуванням `3900`) і додає `Authorization: Bearer <OMNIVOICE_API_KEY>`, якщо ключ задано.
