# Розгортання YAROVISION voice у Docker

**Мова:** [English](../install/docker.md) | Українська

Docker-версія призначена для headless-серверів, виділених GPU та інтеграції з агентними оркестраторами (`harness`). Вона об’єднує FastAPI-бекенд і зібраний Web UI на порту `3900` (режим `OMNIVOICE_SERVER_MODE=1`).

## Профілі запуску (`deploy/docker-compose.yml`)

- `--profile cpu` — CPU-режим (`omnivoice`).
- `--profile gpu` — NVIDIA CUDA GPU (`omnivoice-gpu`).
- `--profile rocm` — AMD ROCm GPU (`omnivoice-rocm`).

> **Важливо для Apple Silicon (macOS):** Linux-контейнери в Docker не мають доступу до Apple GPU (MPS / MLX). Для апаратного прискорення `MLX-Audio` та `MLX Whisper` на macOS запускайте бекенд нативно на хості (`127.0.0.1:3900`), а з Docker-контейнерів звертайтеся через `host.docker.internal:3900`.

## Локальна збірка та інтеграція з оркестратором (`harness`)

1. **Локальна збірка образу:**

```bash
docker build -f deploy/Dockerfile -t yarovision-voice:local .
```

2. **Обов’язкові змінні середовища:**
   - `OMNIVOICE_SERVER_MODE=1` та `OMNIVOICE_API_KEY=<довгий-випадковий-ключ>`
   - `OMNIVOICE_DATA_DIR=/app/omnivoice_data` і `HF_HOME=/app/omnivoice_data/huggingface`
   - `OMNIVOICE_MCP_OUTPUT_MODE=files`
   - `OMNIVOICE_MCP_BASE_PATH=/data/media`
   - `OMNIVOICE_MCP_ALLOWED_HOSTS=voicestudio,voicestudio:3900,yarovision-voice,yarovision-voice:3900,host.docker.internal,host.docker.internal:3900`
   - `DEEPSEEK_API_KEY`, `DEEPSEEK_MODEL` (`deepseek-flash` / `deepseek-v4-pro`), `DEEPSEEK_BASE_URL`
   - `OMNIVOICE_ANALYTICS_DISABLED=1`

3. **Томи та Scale-to-Zero:**
   - Монтуйте `/data/voicestudio:/app/omnivoice_data` (ваги моделей від ~4 ГБ, профілі голосів, SQLite) та спільний `/data/media:/data/media`.
   - Для Scale-to-Zero (`restart: "no"`): перевіряйте готовність через `GET /health` (`start_period: 120s–180s`), а зайнятість перед зупинкою — через `GET /api/jobs?status=running` (або MCP `list_jobs`).
