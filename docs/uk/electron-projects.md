# Проєкти, Preflight, пакети доставки, автоматизація та ревізії

**Мова:** [English](../electron-projects.md) | Українська

Усі виробничі інструменти для роботи зі студійними проєктами доступні як у локальному UI Electron/Web, так і через REST API та MCP для AI-агентів.

## 1. Управління проєктами

- Перегляд списку проєктів: MCP `list_projects(limit)` або `GET /api/projects`.
- Отримання деталей проєкту: MCP `get_project(project_id)`.

## 2. Передпроєктна перевірка (Preflight)

- Перевіряє готовність проєкту перед фінальним рендером або експортом (наявність голосів, валідність сегментів, відсутність незавершених або зламаних асетів).
- **REST API:** `POST /api/projects/{project_id}/preflight`.

## 3. Пакети доставки (Delivery Packages)

- Формує готовий структурований бандл проєкту (майстер-аудіо, доріжки/стеми, субтитри, маніфест).
- **MCP:** `export_delivery_package`
- **REST API:** `/api/delivery-packages/...` (реалізація в `backend/services/delivery_package.py`).

## 4. Розширена пакетна автоматизація та звіти

- Підтримує шаблони іменування вихідних файлів, збережені пресети та формування звітів у форматах **JSON / CSV / HTML**.
- **MCP:** `list_batch_presets`, `create_batch_report`.

## 5. Історія версій (Revision History)

- Зберігає знімки стану проєктів (міграція `0021_project_revisions`) із можливістю порівняння змін і безпечного відкату.
- **MCP:** `list_project_revisions`, `create_project_revision`, `compare_project_revisions`, `restore_project_revision`.
