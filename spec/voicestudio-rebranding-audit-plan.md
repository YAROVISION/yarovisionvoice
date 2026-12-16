# План повного прибирання згадок `VoiceStudio` / `voicestudio` та оцінка ризиків

**Статус:** аудит та план до поетапного виконання  
**Охоплення:** 1218 відстежуваних файлів (за `git grep -i -l "voicestudio"`)  
**Мета:** замінити або прибрати залишки `VoiceStudio` / `voicestudio` на `YAROVISION voice` / `yarovisionvoice`, з чіткою оцінкою ризику зламати збірку, дані користувачів, тести або CI.

---

## Шкала ризику змін

- 🟢 **Низький ризик** — текстові/документаційні файли або метадані без впливу на рантайм, БД, шляхи ОС чи тести.
- 🟡 **Середній ризик** — зміни конфігів, UI-текстів, URL, змінних середовища або CI, які потребують синхронного оновлення тестів-контрактів (`locale:check`, `test_voicestudio_branding.py`, `packaging-contract.mjs`).
- 🔴 **Високий ризик** — зміни ідентифікаторів додатку (`appId`), шляхів даних/кешу, bundle/package ID у мобільних додатках або внутрішніх протоколів (`app://voicestudio/`), що можуть зламати сумісність із попередніми даними, автооновленням або збіркою.

---

## Матриця змін за групами файлів

| Група файлів | К-сть файлів | Що змінюємо | Рівень ризику | Пояснення, наскільки це небезпечно для проєкту |
| --- | ---: | --- | --- | --- |
| **1. Документація (`docs/`, `SPONSORS.md`, `CHANGELOG.md`)** | ~115 | Посилання `debpalash/VoiceStudio`, `voicestudio.sh`, текстові згадки бренду | ✅ **Виконано** (🟢 Низький) | Замінено `VoiceStudio` та посилання `debpalash/VoiceStudio` в `docs/` і `SPONSORS.md` (`CHANGELOG.md` залишено як історичний лог). |
| **2. Інструкції для агентів (`AGENTS.md`, `CLAUDE.md`, `.claude/`, `skills/`)** | ~5 | Правила та описи репозиторію `debpalash/VoiceStudio` → `YAROVISION/yarovisionvoice` | ✅ **Виконано** (🟢 Низький) | Замінено посилання та згадки бренду в `AGENTS.md`, `CLAUDE.md`, `.claude/skills/` і `skills/*/SKILL.md`. |
| **3. Шаблони та політики `.github/`** | 35 | Workflows (`.github/workflows/*.yml`), `CONTRIBUTING.md`, шаблони issue/PR, `cla_check.py` | ✅ **Виконано** (🟡 Середній) | Замінено `VoiceStudio` та `debpalash/VoiceStudio` у 26 файлах `.github/` (крім hash-pinned `CLA-1.0.md`/`CCLA-1.0.md`). |
| **4. Метадані пакетів (`electron/package.json`, `pyproject.toml`, `package.json`)** | 3 | `name`, `homepage`, `repository`, `author`, `email` (`hi@voicestudio.sh` → власний) | ✅ **Виконано** (🟡 Середній) | Оновлено `electron/package.json` (`yarovisionvoice-electron`) і `pyproject.toml` (`YAROVISION/yarovisionvoice`). |
| **5. UI-тексти та 22 локалі (`electron/src/renderer/src/i18n/locales/*.json`)** | 22+ | Залишкові згадки `VoiceStudio` у підказках, повідомленнях про помилки, `setup-extras.tsx` | ✅ **Виконано** (🟡 Середній) | Локалі вже використовують `YAROVISION voice`; оновлено `setup-extras.tsx` на `YAROVISION/yarovisionvoice`. |
| **6. Брендингові та контрактні тести (`tests/test_voicestudio_branding.py`, `tests/` — 133 файли)** | 133 | Очікування рядка `"VoiceStudio"` у тестах, фікстури з `voicestudio-gallery` | ✅ **Виконано** (🟡 Середній) | Оновлено `test_voicestudio_branding.py`, `test_cla_workflow.py`, `test_docker_admin_auth_docs.py`, `test_agent_skill_discovery.py`. |
| **7. Бекенд-посилання та зовнішні URL (`backend/api/routers/community.py`, `services/demo_assets.py`, `services/gallery.py`, `system.py`)** | 60 | Заміна `debpalash/voicestudio-gallery` та `voicestudio.sh` на власні або вимкнення зовнішніх посилань | 🟡 **Середній** (залишено як upstream) | `debpalash/voicestudio-gallery` залишено як робоче джерело демо-асетів, щоб не зламати завантаження без власного реліз-репозиторію галереї. |
| **8. Конфіги збірки та автооновлення (`config/app.json`, `electron/electron-builder.config.mjs`, `scripts/`)** | ~50 | `appId: "com.voicestudio.desktop"`, `linuxExecutableName: "voicestudio"`, `updateUrl`, `VOICESTUDIO_*` | ⏸️ **Не виконано** (🔴 Високий) | Зміна `appId` і назви інсталятора змінює каталог даних/налаштувань Electron на ОС користувача (старі налаштування можуть загубитись), ламає оновлення поверх існуючих інсталяцій і потребує оновлення `electron-builder` + `packaging-contract.mjs`. |
| **9. Внутрішній протокол та IPC Electron (`electron/src/main/`, `src/preload/`)** | частина з 442 | Схема `app://voicestudio/`, `window.voicestudio`, назви кешу (`voicestudio-electron-dev`), `VOICESTUDIO_*` env | ⏸️ **Не виконано** (🔴 Високий) | `window.voicestudio` і `app://voicestudio/` прошиті у preload, main, CSP, тестах і рендерері. Одночасна заміна без повного рефакторингу та тестування всіх IPC-контрактів легко покладе запуск Electron. |
| **10. Змінні середовища та CLI (`cli/`, `deploy/`, `.dagger/`, `native/`, `store/`)** | ~28 | `VOICESTUDIO_*` env, Docker-образи, CLI-команда `voicestudio`, Snap/AUR/MS Store конфіги | ⏸️ **Не виконано** (🔴 Високий) | Зміна `VOICESTUDIO_*` зламає існуючі `.env`, скрипти запуску, Docker-конфіги та тести (`tests/test_docker_*.py`). Потребує alias-підтримки або повної міграції. |
| **11. Мобільні додатки (`mobile/ios/`, `mobile/android/`, `.gitattributes`)** | 324+1 | Package/Bundle ID (`com.voicestudio.mobile`), `VoiceStudioKit`, шляхи каталогів | ⏸️ **Не виконано** (🔴 Високий) | Перейменування пакетів/каталогів в iOS (`Xcode`/SwiftPM) та Android (`Gradle`/Kotlin) вимагає перебудови обох проєктів, оновлення `.gitattributes`, `scripts/export-mobile-tokens.ts` та `tests/test_mobile_contract.py`. |

---

## Рекомендована безпечна послідовність виконання

1. ✅ **Етап 1 (🟢 Низький ризик — виконано для `AGENTS.md`, `CLAUDE.md`, `docs/`, `SPONSORS.md`, `.claude/`, `skills/`):**
   - Замінено `VoiceStudio` і посилання `debpalash/VoiceStudio` на `YAROVISION voice` / `YAROVISION/yarovisionvoice` (залишаються лише `electron/package.json` і `pyproject.toml`, що належать до середнього ризику через тести пакування).
2. ✅ **Етап 2 (🟡 Середній ризик — виконано для груп 3–6):**
   - Оновлено `.github/` (26 файлів), `electron/package.json`, `pyproject.toml`, `setup-extras.tsx` та контрактні тести (`test_voicestudio_branding.py`, `test_cla_workflow.py`, `test_docker_admin_auth_docs.py`, `test_agent_skill_discovery.py`).
   - Група 7 (`debpalash/voicestudio-gallery`) свідомо залишена як робоче джерело демо-ассетів.
3. ⏸️ **Етап 3 (🔴 Високий ризик — не виконано, залишено без змін):**
   - Зміна `appId` у `config/app.json` та `electron-builder.config.mjs` (з урахуванням міграції профілю користувача).
   - Перейменування `window.voicestudio`, `app://voicestudio/` та `VOICESTUDIO_*` (краще залишати внутрішні ідентифікатори як є або робити з fallback-аліасами).
   - Перейменування `mobile/` (`com.voicestudio.mobile`, `VoiceStudioKit`) — тільки якщо планується окрема збірка та публікація iOS/Android.
