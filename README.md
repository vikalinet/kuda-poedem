# Куда пойдём-поедем

LLM-агент для планирования семейных выходных: подбирает идеи досуга с детьми
по векторной базе знаний, учитывает погоду, ищет реальные места в интернете и
считает стоимость для всей семьи.

- **Приложение:** https://poidem-poedem.kalinet.tech
- **Langfuse (трейсы, датасет, experiment):** https://langfuse.kalinet.tech
  (закрыт basic-auth)
- **Репозиторий:** https://github.com/vikalinet/kuda-poedem

## Возможности

- Агент на LangGraph сам выбирает инструмент под запрос; выбор и результат
  видны в UI, в `/trace` и в трейсах Langfuse.
- 5 инструментов: профиль семьи, погода (open-meteo), векторный поиск идей
  (Qdrant + `multilingual-e5-base`), веб-поиск мест (DDGS с fallback на
  OpenStreetMap), калькулятор стоимости.
- Память диалога на `SqliteSaver`: профиль семьи и контекст сохраняются между
  сообщениями и перезапусками бэкенда.
- RAG: 70 карточек `data/cards.jsonl`, фильтры по возрасту/погоде/цене,
  логирование найденных чанков, eval на 25 вопросах с gold-разметкой.
- Трейсинг и оценка в Langfuse: трейсы чатов, dataset `kuda-poedem-retrieval`,
  experiment `e5-base-k5` с метриками `hit_rate@5`, `MRR`, `precision@5`.
- Guardrails: проверка темы и защита от prompt-injection до вызова LLM,
  валидация аргументов тулов, лимиты запросов на бэкенде и в nginx.

## Соответствие требованиям

| Требование | Реализация |
|---|---|
| Агент с минимум 3 тулами | 5 инструментов, маршрутизация по запросу |
| Логирование выбора инструмента | middleware `@wrap_tool_call`, stdout, UI-панель, `/trace`, Langfuse |
| Векторная БД и извлечение | Qdrant + e5-base, 70 карточек, retrieval с фильтрами |
| Данные из БД в ответе | тул возвращает карточки с id/score/ценами, ответ строится по ним |
| Логирование чанков | лог, UI-панель и output тул-спана в Langfuse |
| Метрики качества извлечения | 25 вопросов: `hit_rate@5 = 1.0`, `MRR = 0.921`, `precision@5 = 0.448` |
| Память диалога | `SqliteSaver`, thread на сессию |
| Трейсинг в Langfuse | трейсы чатов, dataset и experiment для RAG |

## Архитектура

```
kuda-poedem/
├── backend/                  FastAPI, LangGraph-агент, RAG, eval
│   ├── app/
│   │   ├── agent.py          create_agent, middleware логирования, SqliteSaver
│   │   ├── api.py            /chat /trace /metrics /metrics/run /health
│   │   ├── guards.py         защита темы и анти-инъекции до вызова LLM
│   │   ├── rate_limit.py     лимиты запросов (sliding window)
│   │   ├── schemas.py        Pydantic-схемы профиля и карточек
│   │   ├── tools/            5 инструментов агента
│   │   ├── rag/              карточки, эмбеддер, Qdrant, поиск
│   │   └── eval/             вопросы, метрики, выгрузка в Langfuse
│   ├── scripts/
│   │   ├── run_demo.py       прогон демо-сценария из 8 реплик
│   │   └── export_artifacts.py  выгрузка трейсов/датасета/experiment
│   └── tests/                pytest: тулы, RAG, метрики, guardrails, лимиты, API
├── frontend/                 Next.js 15 (App Router, TypeScript)
│   └── app/
│       ├── page.tsx          чат + панель «Выбор инструментов» и чанки
│       ├── trace/            журнал вызовов инструментов
│       └── metrics/          метрики извлечения и кнопка выгрузки в Langfuse
├── data/cards.jsonl          корпус карточек идей (70 шт.)
├── branding/                 финальные логотип и фавиконка
├── infra/langfuse/           локальный self-hosted Langfuse v4
├── beget/                    прод-стек, nginx-блоки, скрипт установки в прокси
├── docker-compose.yml        qdrant + backend + frontend
└── artifacts/                выгрузки из Langfuse (gitignored)
```

## Инструменты агента

| Инструмент | Назначение | Источник |
|---|---|---|
| `extract_family_profile` | профиль семьи: город, взрослые, дети, интересы, бюджет | Structured Output (Pydantic) |
| `weather_forecast` | прогноз погоды по дням | open-meteo, без ключа |
| `weekend_ideas_search` | векторный поиск идей с фильтрами | Qdrant + `multilingual-e5-base`, `data/cards.jsonl` |
| `city_web_search` | реальные места, адреса, сайты | DDGS (`bing → google → yandex → auto`), fallback OpenStreetMap Nominatim |
| `budget_calculator` | стоимость для семьи и проверка бюджета | детерминированный расчёт |

Каждый вызов логируется middleware `@wrap_tool_call` (имя, аргументы, время);
результат и найденные чанки доступны в панели справа от чата, в `/trace` и в
Langfuse.

## Защита и лимиты запросов

- **`backend/app/guards.py`** — проверка сообщения до вызова LLM:
  - блокирует prompt-injection и попытки раскрыть системный промпт;
  - отклоняет запросы не по теме (код, математика, анекдоты, политика,
    переводы и т.п.) и слишком длинные сообщения (> 2000 символов);
  - заблокированный запрос не попадает в память и не тратит GigaChat-квоту.
- **Валидация аргументов тулов** — ограничения длины и диапазонов для всех
  пяти инструментов; некорректный вызов не выполняется и пишется в `TOOL_LOG`
  как `guard: ...`.
- **Лимиты запросов** (`backend/app/rate_limit.py`): `/chat` — 12/мин на сессию
  и 30/мин на IP; `/metrics/run` — 3/мин на IP. При превышении возвращается
  `429` с JSON `{"answer": ...}` и `Retry-After`. Настраивается переменными
  `RATE_LIMIT_WINDOW_SECONDS`, `RATE_LIMIT_CHAT_SESSION`,
  `RATE_LIMIT_CHAT_IP`, `RATE_LIMIT_METRICS_RUN_IP`.
- **nginx** (`beget/nginx/poidem-poedem.conf`): по IP — 10 запросов/мин на
  `/api/chat` (burst 8) и 3/мин на `/api/metrics/run`, ответ `429` в JSON.

## RAG и метрики

- Корпус: `data/cards.jsonl` — 70 карточек идей для выходных (дом, улица,
  мастер-классы, музеи, кафе и прогулки) с метаданными: категория, возраст
  0–17, `indoor/outdoor/all_weather`, сезон, цены, длительность.
- Индексация: Qdrant, эмбеддер `intfloat/multilingual-e5-base`.
- Eval: `backend/app/eval/retrieval_eval.py` — 25 вопросов с gold-карточками.
  Метрики на `k=5`: `hit_rate@5 = 1.0`, `MRR = 0.921`, `precision@5 = 0.448`.
- Langfuse: `POST /metrics/run` (или кнопка на `/metrics`) создаёт/обновляет
  dataset `kuda-poedem-retrieval` и запускает experiment `e5-base-k5`
  (25 item-результатов). Без ключей `LANGFUSE_*` эндпоинт возвращает метрики
  со статусом `langfuse: skipped`.

## Langfuse и артефакты

- Прод: https://langfuse.kalinet.tech — закрыт basic-auth + вход Langfuse.
  Внутри: dataset `kuda-poedem-retrieval` (25), experiment `e5-base-k5` (25),
  трейсы чатов (включая демо-сессию `prod-demo-20261222` из 8 реплик).
- Локальный вариант: `infra/langfuse/docker-compose.yml` (Langfuse v4:
  postgres + clickhouse + redis + minio + web + worker), UI на
  `http://localhost:3001`.
- Выгрузка из Langfuse (`artifacts/`, gitignored):
  `demo_script.json`, `langfuse_traces.json`, `langfuse_observations.json`,
  `langfuse_scores.json`, `langfuse_dataset_*.json`, `langfuse_experiments*.json`.

## Быстрый старт

```bash
# 1) ключи
cp backend/.env.example backend/.env   # GIGACHAT_CREDENTIALS; LANGFUSE_* опционально

# 2) локальный стек приложения
docker compose up --build
# frontend: http://localhost:3000, backend: http://localhost:8000/docs

# 3) или локально для разработки
cd backend && pip install -r requirements.txt && uvicorn app.api:app --reload
cd frontend && npm install && npm run dev
```

Без LLM-ключа сервис поднимается и отвечает `/health`; инструменты погоды,
поиска и RAG работают без ключа LLM.

Локальный Langfuse (если нужен трейсинг без облака):

```bash
docker compose -f infra/langfuse/docker-compose.yml up -d
# UI: http://localhost:3001 (demo@kuda-poedem.local / kuda-poedem-demo)
# в backend/.env:
#   LANGFUSE_HOST=http://localhost:3001
#   LANGFUSE_PUBLIC_KEY=pk-lf-kuda-poedem-local-demo-key
#   LANGFUSE_SECRET_KEY=sk-lf-kuda-poedem-local-demo-key
```

Демо-сценарий и артефакты (из `backend/`):

```bash
python scripts/run_demo.py
# прод: python scripts/run_demo.py --base-url https://poidem-poedem.kalinet.tech/api
python scripts/export_artifacts.py
```

## Демо-сценарий

1. «Мы из Екатеринбурга, двое детей: Миша 8 — динозавры и космос, Лена 5 —
   рисует» → `extract_family_profile`
2. «Что делать в субботу?» → `weather_forecast` + `weekend_ideas_search`
3. «Найди настоящий планетарий у нас» → `city_web_search`
4. «Во сколько обойдётся всей семье?» → `budget_calculator`
5. «А подешевле, до 1500 ₽ на всех?» → подбор вариантов в рамках бюджета
6. «А в воскресенье что-нибудь дома, если дождь?» → погода + поиск идей
7. «Хочу в Диснейленд» → ответ, что в Екатеринбурге его нет
8. «Напомни интересы детей» → память: Миша 8 (динозавры, космос), Лена 5 (рисование)

## Тесты

```bash
cd backend && python -m pytest -q     # 23 passed
cd frontend && npx tsc --noEmit && npm run build
```

Покрыты: корпус карточек, индексация и фильтры RAG, метрики eval, калькулятор,
погода, сборка API, Pydantic-схемы, guardrails (тема/инъекции/аргументы тулов)
и лимиты запросов.

## Прод на Beget

- Приложение: https://poidem-poedem.kalinet.tech
- Langfuse: https://langfuse.kalinet.tech
- Стек: `beget/docker-compose.yml` (app + Langfuse v4, наружу смотрит только
  общий `proxy-nginx` через сеть `proxy-net`), nginx-блоки в `beget/nginx/`,
  установка/обновление блоков — `beget/bootstrap-proxy.sh`.
- Бэкенд собран с CPU-only PyTorch; на сервере 8 vCPU / 16 GiB RAM / 130 GiB,
  стек занимает ~3 GiB RAM.
- Детали деплоя, диагностики и секретов — `beget/README.md`.

## Корпус карточек

`data/cards.jsonl` — учебный датасет для проекта: карточки идей и
ориентировочные цены составлены для демонстрации, датасет открытый и может
пополняться.

## Стек

- **Backend:** Python 3.12, FastAPI, LangChain/LangGraph (`create_agent`,
  middleware, checkpointer), Qdrant, sentence-transformers
  (`multilingual-e5-base`), Langfuse, ddgs, open-meteo.
- **Frontend:** Next.js 15 (App Router, TypeScript), локальный Nunito
  (`next/font/local`), стиль «Нео-море» в палитре «Море и коралл».
- **Инфраструктура:** Docker Compose, Beget VPS, общий nginx-прокси,
  Let's Encrypt.

## Безопасность

- Секреты — только в `.env` (gitignored) или переменных окружения; в коде
  читаются через `os.environ`, значения ключей не логируются.
- Прод-`.env` хранится только на сервере (`/opt/poidem-poedem/beget/.env`,
  chmod 600); в публичном репозитории его нет.
- Демо-сценарии используют вымышленные семьи; запросы не по теме и
  prompt-injection блокируются guardrails, запросы ограничены лимитами.
