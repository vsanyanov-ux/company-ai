# 🤖 AGENTS.md — Company AI
> **Контекстный манифест для AI-агентов, ассистентов и разработчиков**  
> Версия регламента: `1.0.0` | Архитектура: **Двухконтурный корпоративный ИИ-ассистент («Светофор данных»)**

Добро пожаловать в репозиторий **Company AI**! Этот файл является главным источником правды для всех AI-агентов при работе с кодовой базой.

Проект создан как **универсальное «Одно окно» без привязки к конкретной компании**, объединившее проверенные модули трёх корпоративных систем:
- Каркас FastAPI + React/Vite и опыт локального GPU-инференса — от **Protocolist**.
- Защита данных (152-ФЗ, `PIIMaskingContext`), маршрутизатор и `core.doctor` — от **AI Admin**.
- Гибридный RAG и парсинг документов/таблиц — от **Corporate Bot**.

---

## 🏛️ 1. Архитектура и «Светофор данных»

Ключевая задача **Company AI** — безопасная работа с документами, файлами и таблицами в двух контурах через единый маршрутизатор [`SecurityRouter`](file:///c:/Users/vanya/Antigravity%20Projects/Corporate/Company%20AI/backend/core/security_router.py):

| Режим (`SecurityMode`) | Контур исполнения | Как работает |
|---|---|---|
| **🔴 `local`** | Локальная видеокарта (Ollama GPU) | Данные **не покидают ПК**. Запросы идут строго на `127.0.0.1:11434` (`qwen3.5:9b`, `trust_env=False`). Любой внешний URL блокируется исключением `LocalSecurityViolation`. |
| **🟡 `cloud_masked`** | Российский облачный контур (RouterAI → DeepSeek) | Текст и контекст предварительно обезличиваются через `PIIMaskingContext.mask()`, отправляются в `https://routerai.ru/api/v1` (`deepseek/deepseek-v4.1-flash-1017`), а в ответе токены восстанавливаются локально через `unmask()`. |
| **🤖 `auto`** | Автоматический «Светофор» | Сканирует **полный текст** загруженных файлов и запрос через `scan_pii_risks()`. При обнаружении уровня `red` (грифы `ДСП`/`СЕКРЕТНО`/`КОНФИДЕНЦИАЛЬНО`, паспорта, СНИЛС, р/с, карты) или отсутствии `ROUTERAI_API_KEY` автоматически переводит запрос в локальный контур `local`. |

---

## 🗺️ 2. Карта репозитория

### Backend (`backend/`, FastAPI на порту `8010`)
- [`backend/main.py`](file:///c:/Users/vanya/Antigravity%20Projects/Corporate/Company%20AI/backend/main.py) — FastAPI-сервер и эндпоинты:
  - `GET /api/health` — статус приложения и результат `run_diagnostics()`.
  - `GET /api/skills` — список доступных YAML-скилов из `skills/`.
  - `POST /api/files/parse` и `DELETE /api/files/{file_id}` — загрузка/парсинг файлов в сессионное хранилище `_FILE_STORE` и первичный PII-скан.
  - `POST /api/preview-mask` — предпросмотр маскирования перед отправкой в облако.
  - `POST /api/chat` — основной пайплайн (скил → скан полных файлов → при необходимости гибридный RAG → `SecurityRouter.execute()`).
  - `POST /api/export` — экспорт ответа в `docx`, `xlsx` или `md`.
- `backend/core/` — ядро, конфигурация и безопасность:
  - [`config.py`](file:///c:/Users/vanya/Antigravity%20Projects/Corporate/Company%20AI/backend/core/config.py) — `Settings` из корневого `.env` (`OLLAMA_URL`, `OLLAMA_MODEL`, `OLLAMA_EMBED_MODEL`, `ROUTERAI_API_KEY`, `ROUTERAI_API_URL`, `ROUTERAI_MODEL`, `MAX_DIRECT_CONTEXT_CHARS=40000`).
  - [`pii_guard.py`](file:///c:/Users/vanya/Antigravity%20Projects/Corporate/Company%20AI/backend/core/pii_guard.py) — `PIIMaskingContext` и `scan_pii_risks()` (телефоны, email, ИНН/КПП/ОГРН, паспорта РФ, СНИЛС, р/с, к/с, БИК, карты, договоры, ФИО, юрлица, суммы, маркеры секретности).
  - [`security_router.py`](file:///c:/Users/vanya/Antigravity%20Projects/Corporate/Company%20AI/backend/core/security_router.py) — `SecurityRouter`, `SecurityMode`, `RoutedExecutionResult`.
  - [`skills_loader.py`](file:///c:/Users/vanya/Antigravity%20Projects/Corporate/Company%20AI/backend/core/skills_loader.py) — загрузка YAML-скилов из `skills/`.
  - [`doctor.py`](file:///c:/Users/vanya/Antigravity%20Projects/Corporate/Company%20AI/backend/core/doctor.py) — самодиагностика (Ollama, модели `qwen3.5:9b` и `nomic-embed-text`, GPU VRAM, ключ RouterAI, скилы).
- `backend/providers/` — провайдеры LLM:
  - [`base.py`](file:///c:/Users/vanya/Antigravity%20Projects/Corporate/Company%20AI/backend/providers/base.py) — `BaseLLMProvider`, `LLMResponse`.
  - [`ollama_provider.py`](file:///c:/Users/vanya/Antigravity%20Projects/Corporate/Company%20AI/backend/providers/ollama_provider.py) — строго локальный провайдер Ollama (`_validate_local_url`, `LocalSecurityViolation`).
  - [`routerai_provider.py`](file:///c:/Users/vanya/Antigravity%20Projects/Corporate/Company%20AI/backend/providers/routerai_provider.py) — провайдер российского облачного шлюза RouterAI.
- `backend/ingestion/` — работа с документами и поиск:
  - [`file_parser.py`](file:///c:/Users/vanya/Antigravity%20Projects/Corporate/Company%20AI/backend/ingestion/file_parser.py) — парсер `PDF`, `DOCX`, `XLSX/XLSM`, `CSV`, `TXT`, `MD`.
  - [`rag_engine.py`](file:///c:/Users/vanya/Antigravity%20Projects/Corporate/Company%20AI/backend/ingestion/rag_engine.py) — гибридный RAG (BM25 + локальные эмбеддинги Ollama `nomic-embed-text`) при превышении `MAX_DIRECT_CONTEXT_CHARS`.
- `backend/export/` — [`doc_exporter.py`](file:///c:/Users/vanya/Antigravity%20Projects/Corporate/Company%20AI/backend/export/doc_exporter.py) (генерация `DOCX`, `XLSX`, `Markdown`).
- `backend/tests/` — [`test_security_routing.py`](file:///c:/Users/vanya/Antigravity%20Projects/Corporate/Company%20AI/backend/tests/test_security_routing.py) (автотесты маршрутизатора и защиты ПДн).

### Frontend (`frontend/`, React + Vite на порту `5180`)
- [`frontend/vite.config.js`](file:///c:/Users/vanya/Antigravity%20Projects/Corporate/Company%20AI/frontend/vite.config.js) — dev-сервер `:5180` с проксированием `/api` на `http://127.0.0.1:8010`.
- [`frontend/src/api.js`](file:///c:/Users/vanya/Antigravity%20Projects/Corporate/Company%20AI/frontend/src/api.js) и [`frontend/src/App.jsx`](file:///c:/Users/vanya/Antigravity%20Projects/Corporate/Company%20AI/frontend/src/App.jsx) — интерфейс «Одно окно».

### Скилы и запуск
- `skills/` — настраиваемые YAML-рецепты задач: `analyze_table.yaml`, `draft_reply.yaml`, `review_contract.yaml`, `summarize_doc.yaml`.
- [`Запустить_Company_AI.bat`](file:///c:/Users/vanya/Antigravity%20Projects/Corporate/Company%20AI/Запустить_Company_AI.bat) — быстрый запуск Ollama-проверки, Backend (`:8010`) и Frontend (`:5180`).
- [`.env.example`](file:///c:/Users/vanya/Antigravity%20Projects/Corporate/Company%20AI/.env.example) / [`.env`](file:///c:/Users/vanya/Antigravity%20Projects/Corporate/Company%20AI/.env) — переменные окружения (никогда не коммитить реальные ключи из `.env`).

---

## ⚡ 3. Золотые правила (Golden Rules) для агентов

1. **🔒 Изоляция локального контура (`local`):**
   - Категорически запрещено ослаблять `_validate_local_url()` или убирать `trust_env=False` в `OllamaProvider`.
   - Локальный контур и локальные эмбеддинги (`nomic-embed-text`) должны работать без доступа в интернет.
2. **🚦 Сканирование полных файлов ДО нарезки RAG:**
   - В `POST /api/chat` сканирование `scan_pii_risks(files_text)` выполняется по **полному** тексту документов до вызова `retrieve_relevant_chunks()`, а найденные `force_local_reasons` передаются в `_ROUTER.execute()`. Нельзя переносить скан после RAG — иначе критичные данные в отброшенных чанках не заблокируют облачный маршрут.
3. **🛡️ Обратимость маскирования (152-ФЗ):**
   - При изменении `pii_guard.py` или `_TOKEN_PRESERVATION_INSTRUCTION` в `security_router.py` обязательно проверять, что токены вида `[FIO_1]`, `[PHONE_1]`, `[INN_1]` корректно маскируются и восстанавливаются.
   - Новые детекторы ПДн/реквизитов и правила маршрутизации обязательно покрываются тестами в `backend/tests/test_security_routing.py`.
4. **🏢 Универсальность ядра:**
   - Не добавлять в `backend/` и `frontend/` хардкод под конкретную компанию, отрасль или клиента. Специализированные сценарии оформляются как отдельные YAML-файлы в `skills/`.
5. **🔄 Verification Loop (Обязательная проверка):**
   - После любых правок в бэкенде агент обязан прогнать `pytest` и `core.doctor`; после правок во фронтенде — проверить сборку `npm run build`.

---

## 🛠️ 4. Команды и Runbook

```powershell
# 1. Запуск системы целиком (Windows)
.\Запустить_Company_AI.bat

# 2. Экспресс-диагностика окружения (Ollama, GPU, модели, RouterAI, скилы)
cd backend
.venv\Scripts\python.exe -m core.doctor

# 3. Запуск автотестов безопасности и маршрутизации
cd backend
.venv\Scripts\python.exe -m pytest tests/ -v

# 4. Проверка сборки фронтенда
cd frontend
npm run build
```
