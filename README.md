<div align="center">
  <h1><sub><img src="docs/logo.png" alt="YAROVISION voice" width="36" height="36" /></sub> YAROVISION voice</h1>
  <p><strong>Локальна AI-студія озвучення, дубляжу та роботи з голосом на вашому пристрої.</strong></p>
  <p><sub>Local-first offline AI voice studio built with Electron and FastAPI/Python.</sub></p>
</div>

**YAROVISION voice** — це повністю локальний десктопний застосунок без обов’язкових хмарних сервісів, який об’єднує синтез і клонування голосу, дубляж відео, створення аудіокниг, транскрибацію та офлайн-перевірку готовності проєктів перед експортом.

## Основні можливості

- **Клонування та дизайн голосу** — синтез мовлення за референсним аудіо або текстовим описом (**YAROVISION voice** (default, powered by k2-fsa/OmniVoice) та інші локальні рушії).
- **Відеодубляж і пакетна черга** — розпізнавання реплік, переклад, підгонка таймінгу та масова обробка відео.
- **Аудіокниги та історії** — багаторольове озвучення сценаріїв, керування дикторами й експорт із главами.
- **Диктування та транскрибація** — локальне перетворення мовлення на текст.
- **Preflight-перевірка проєкту** — автоматичний аудит файлів, черги задач, голосових профілів, субтитрів та імен перед експортом.
- **Локальний API та автоматизація** — REST API, MCP-інтеграція та watch-папки.

Повний каталог функцій і рушіїв: [docs/feature-catalog.md](docs/feature-catalog.md).

## Швидкий старт

<a id="platforms"></a>
<a id="get-started"></a>

```bash
git clone https://github.com/YAROVISION/yarovisionvoice.git
cd yarovisionvoice
bun run dev
```

Команда `bun run dev` встановлює JS/Python-залежності (через `uv`/`bun`) та запускає бекенд FastAPI і десктопний інтерфейс Electron.

## Документація та ліцензія

<a id="license--responsible-use"></a>

- **Загальна документація:** [docs/README.md](docs/README.md) · [Налаштування Electron](electron/README.md) · [Docker](docs/install/docker.md)
- **Ліцензія:** [LICENSE](LICENSE) · [Ліцензії моделей](docs/licensing/model-inventory.md)
