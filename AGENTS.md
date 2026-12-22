# AGENTS.md — правила работы с проектом «Куда пойдём-поедем»

## О проекте

«Куда пойдём-поедем» — LLM-агент для планирования семейных выходных:
FastAPI + LangGraph-агент (5 тулов), векторный поиск идей (Qdrant +
multilingual-e5-base), веб-поиск мест, калькулятор бюджета, Next.js-фронтенд,
трейсинг и eval в Langfuse. Учебный проект по «Инженерии больших языковых моделей».

Прод на Beget:
- приложение — https://poidem-poedem.kalinet.tech
- Langfuse UI — https://langfuse.kalinet.tech (basic-auth + вход Langfuse)
- сервер — `141.133.207.79` (Beget VPS, 8 vCPU / 16 GiB / 130 GiB), SSH-алиас
  `adventure-vps`; код в `/opt/poidem-poedem`, общий nginx в `/opt/proxy`.

## Git и коммиты — ВАЖНО

- **Коммиты делает только пользователь.** Агент не выполняет `git commit`,
  `git commit --amend`, `git rebase`, `git reset`, `git push` и не меняет
  историю git без прямого разрешения пользователя.
- После выполнения задачи агент оставляет изменения в рабочей копии и в конце
  ответа даёт **одно название коммита** (короткое, императивное, на английском,
  как в истории репозитория). Название — предложение, финальное решение за
  пользователем.
- Если пользователь просит объединить (squash) несколько последних коммитов,
  агент может подготовить индекс/дать точные команды, но сам коммит не создаёт.
- Не коммитить секреты: `.env`, `beget/.env`, токены, пароли, ключи Langfuse,
  `GIGACHAT_CREDENTIALS`, серверные `.env`. В коде — только `os.environ`.
- Не коммитить игнорируемые артефакты: `artifacts/`, логи, `memory.sqlite*`,
  `qdrant_storage/`, `.next/`, `node_modules/`, `*.tsbuildinfo`.

## Структура

```
backend/            FastAPI, LangGraph-агент, тулы, RAG, eval, скрипты
  app/api.py        /chat /trace /metrics /metrics/run /health
  app/agent.py      create_agent, middleware логирования тулов, SqliteSaver
  app/tools/        extract_family_profile, weekend_ideas_search, weather_forecast,
                    city_web_search, budget_calculator
  app/rag/          Qdrant + e5, карточки data/cards.jsonl (70 шт.)
  app/eval/         25 вопросов, метрики + выгрузка dataset/experiment в Langfuse
  scripts/          run_demo.py (8 реплик), export_artifacts.py (в artifacts/)
data/cards.jsonl    собственный корпус карточек (цены ориентировочные)
frontend/           Next.js 15 App Router: /, /trace, /metrics
  app/fonts/        локальный Nunito (next/font/local)
  app/icon.svg      фавиконка; public/brand-mark.svg — знак в шапке
infra/langfuse/     локальный self-hosted Langfuse v4 (docker-compose)
beget/              прод-стек Beget, nginx-блоки, bootstrap-proxy.sh, README
branding/           лого/фавиконки/палитры/превью стилей (styles*.html)
artifacts/          выгрузки для сдачи (вне git)
```

## Брендинг и UI

- Название: **«Куда пойдём-поедем»** (технический слаг `kuda-poedem` сохранён:
  пакет, датасет `kuda-poedem-retrieval`, ключи и т.п.).
- Палитра: **«Море и коралл»** — `#9ED3E8` (небо), `#0B2545` (тёмно-синий),
  `#FF6B4A` (коралл), `#1B6CA8` (океан), нейтральный кремовый `#FFF7E6`.
- Знак: «Пин-маршрут» (`branding/icon-1-sea.svg`, `logo-1-sea.svg`).
- UI-стиль: **«Нео-море» (15)** — диагональный сплит голубого и кремового,
  контуры 3 px, смещённые тени, коралловые кнопки с тёмным текстом, Nunito.
- **Не использовать белый текст на насыщенном коралловом фоне** — пользователю
  важно, чтобы сообщения не резали глаз: тёмный текст на светлом или светлый
  на тёмно-синем.
- Все варианты стилей/палитр — в `branding/*.html` (превью для выбора).
- Шрифты подключать локально (`next/font/local`), без Google Fonts на проде.

## Команды и проверки

```powershell
# backend: тесты (8 passed)
cd backend; python -m pytest -q

# backend локально
cd backend; python -m uvicorn app.api:app --host 127.0.0.1 --port 8000

# frontend
cd frontend; npm run dev          # http://localhost:3000
cd frontend; npx tsc --noEmit
cd frontend; npm run build

# локальный Langfuse v4 (UI http://localhost:3001)
docker compose -f infra/langfuse/docker-compose.yml up -d

# демо-сценарий и артефакты (из backend/)
python scripts/run_demo.py
python scripts/export_artifacts.py
```

В PowerShell 5.1 русский вывод может искажаться — выставлять
`[Console]::OutputEncoding=[Text.Encoding]::UTF8`; сложные Python-скрипты
запускать из временного файла, а не длинной строкой `python -c`.

## Технические особенности (не сломать)

- **backend/Dockerfile**: PyTorch ставится CPU-only
  (`--index-url https://download.pytorch.org/whl/cpu`) до `requirements.txt`;
  иначе образ раздувается CUDA-колёсами. Модель e5 кэшируется в volume
  `backend_hf_cache` (`HF_HOME=/root/.cache/huggingface`).
- **frontend/Dockerfile**: `BACKEND_URL` передаётся build-arg (rewrites Next
  фиксируются на сборке); в runner-стадии `HOSTNAME=0.0.0.0` (иначе standalone
  слушает IP контейнера в default-сети и недоступен из `proxy-net`); копировать
  `public/` в standalone-образ.
- **cards.py**: путь к `data/cards.jsonl` ищется от корня репо и с fallback
  для Docker (`/srv/data`).
- **Qdrant healthcheck**: в актуальном образе нет `wget` — проверка через
  `bash -c 'echo > /dev/tcp/127.0.0.1/6333'`.
- **city_web_search**: DDGS на серверных IP нестабилен — перебор бэкендов
  `bing → google → yandex → auto`, затем OpenStreetMap Nominatim; ошибки не
  должны ронять ход агента.
- **/chat**: при 422 GigaChat «every assistant function call must have a result»
  повреждённый thread очищается (`delete_thread`) и запрос повторяется один раз.
- **Langfuse**: код работает без ключей (tracing off). На проде
  `LANGFUSE_HOST=http://langfuse-web:3000`, `LANGFUSE_TIMEOUT=60`. Датасет и
  experiment создаются `POST /metrics/run` (dataset `kuda-poedem-retrieval`).
  Локальный инстанс — v4 (`langfuse/langfuse:4`, clickhouse 26.3), не v3.
- **Секреты**: прод-`.env` только на сервере
  `/opt/poidem-poedem/beget/.env` (chmod 600). Никогда не печатать значения
  ключей/паролей в чат и логи; демо-ключи из `infra/langfuse` не использовать
  в проде.

## Прод и деплой на Beget

- Beget — **общий сервер** с другими проектами (`assistant`, `cvlab`, `study`,
  `adventure` и др.). Не трогать их контейнеры и блоки nginx!
- Правки `/opt/proxy/nginx.conf` — только через `beget/bootstrap-proxy.sh`:
  он делает бэкап, вставляет/обновляет блок по маркерам `# BEGIN/END <domain>`,
  проверяет `nginx -t`, откатывает при ошибке и перезагружает nginx.
- Домены: `poidem-poedem.kalinet.tech` и `langfuse.kalinet.tech` → A
  `141.133.207.79`; сертификаты через общий `proxy-certbot` (webroot).
- Langfuse UI закрыт basic-auth (`admin` / пароль из `.env` на сервере:
  `/opt/proxy/certs/htpasswd-langfuse`, chmod 644) + вход Langfuse
  (`LANGFUSE_ADMIN_EMAIL` / `LANGFUSE_ADMIN_PASSWORD` на сервере). В приложении
  пока нет авторизации — предупреждать пользователя о расходе GigaChat-квоты.
- Проверка после деплоя: `https://poidem-poedem.kalinet.tech/api/health`,
  главная (200, заголовок/фавиконка/новый CSS), `https://langfuse.kalinet.tech`
  (401 без basic-auth), `docker compose ps` в `/opt/poidem-poedem/beget`.
- Подробности — в `beget/README.md`.

## Стиль общения и работы

- Отвечать по-русски, кратко и по делу; пути к файлам указывать явно.
- Перед изменениями читать актуальные файлы, не ломать существующие паттерны.
- После задачи перечислять, что сделано и как проверено; в конце — **название
  предлагаемого коммита** (коммит делает пользователь).
- Для визуальных задач (`branding/*.html`) удобно открывать превью в браузере
  и прикладывать скриншот; проверять адаптивность/контраст.
