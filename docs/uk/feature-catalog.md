# Каталог функцій та рушіїв YAROVISION voice

**Мова:** [English](../feature-catalog.md) | Українська

Доступність конкретних рушіїв залежить від встановлених моделей, ОС і апаратного прискорення (CUDA, ROCm, Apple Silicon MLX/MPS, Intel Arc XPU, CPU).

## Основні можливості

- **Клонування голосу (Voice Cloning):** zero-shot клонування з короткого аудіореференсу та збереження у переносні профілі (`.ovsvoice`).
- **Дизайн голосу (Voice Design):** створення голосових профілів із текстового опису (стать, вік, тембр, стиль, акцент).
- **Відеодубляж:** повний пайплайн із розділенням вокалу й фону (`Demucs`), вирівнюванням (`WhisperX`), діаризацією спікерів, перекладом (у т.ч. DeepSeek) та озвучкою.
- **Диктування та транскрибація:** живий віджет диктування та пакетне розпізнавання 646 мов.
- **Longform / Аудіокниги M4B:** створення довгих проєктів із розділами, паузами між абзацами та контент-адресним кешем сегментів.
- **Професійні інструменти проєктів (реалізовано локально):**
  - **Preflight-перевірка проєкту** (`backend/services/project_preflight.py`)
  - **Пакети доставки (Delivery Packages)** (`backend/services/delivery_package.py` + MCP `export_delivery_package`)
  - **Пакетна автоматизація та звіти JSON/CSV/HTML** (`backend/services/batch_automation.py` + MCP `list_batch_presets`, `create_batch_report`)
  - **Історія версій проєкту (Revision History)** (`backend/services/project_revisions.py` + 4 MCP-інструменти)
- **MCP-сервер і drop-in API:** керування всіма функціями через `/mcp/`, `/v1/audio/*` та `/elevenlabs`.

## Рушії синтезу мовлення (TTS)

- **OmniVoice** (за замовчуванням, `k2-fsa/OmniVoice`, 646 мов) та `omnivoice-subprocess` / `omnivoice-gguf`
- **CosyVoice 3** (включно з `CosyVoice 3 GGUF` для Vulkan)
- **IndexTTS 2.5**
- **MLX-Audio** (нативне прискорення на Apple Silicon macOS)
- **KittenTTS**, **sherpa-onnx**, **VoxCPM2**, **MOSS-TTS-Nano**, **MOSS-TTS-v1.5**, **gpt-sovits**, **dots.tts**, **Confucius4-TTS**, **ming-tts**, **pockettts**, **supertonic3**, **audiocpp**

## Рушії транскрибації (ASR)

- **WhisperX** (за замовчуванням для вирівнювання і дубляжу)
- **Faster-Whisper** (швидкий для Linux GPU/CPU)
- **MLX Whisper** та **Parakeet TDT v3 (MLX)** (нативне прискорення на Apple Silicon macOS)
- **PyTorch Whisper**, **Parakeet TDT**, **Moonshine**, **FunASR**, **sherpa-onnx** (живе диктування), **OpenAI-compatible** (зовнішній сервер)
