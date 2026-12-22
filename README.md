# Куда пойдём-поедем (kuda-poedem) — агент для планирования семейных выходных

Финальный проект зачёта по дисциплине «Инженерия больших языковых моделей».
Трек — **«Агент»**, при этом инструмент `weekend_ideas_search` закрывает и требования варианта «Векторный
поиск» (векторная БД, извлечение, логирование чанков, метрики качества).

Проект одновременно разрабатывается как изолированный open-source модуль.

## Что делает

Агент-ассистент, которому родитель описывает семью (город, дети, интересы,
бюджет), а тот предлагает, чем заняться в выходные, учитывая **прогноз погоды**,
**идеи из векторной базы** и **реальные места из веб-поиска**, и считает
**стоимость** для всей семьи.

Агент сам переключается на нужный инструмент в зависимости от запроса —
в UI видно каждый выбор тула, его аргументы, найденные чанки и результат.

## Задание (исходная формулировка)

> ### Агент
>
> Для решения необходимо реализовать агента, который будет в зависимости от
> запроса пользователя переключаться на нужный tool (минимум 3 тула).
>
> ВАЖНО сделать логирование, чтобы было видно, какой инструмент выбрал агент.
>
> ### Векторный поиск
>
> Выбрать векторную бд и записать в нее данные. Реализовать извлечение
> информации из бд, чтобы получать релевантный ответ.
>
> ВАЖНО показать, что используются данные из векторной бд при ответе на вопрос.
> Логгирование чанков. Метрики качества извлечения.
>
> ### Для обоих проектов
>
> Инструменты любые на выбор. Память диалога также лучше учесть. Трейсинг в
> langsmith/langfuse: показать ваши запуски, при наличии rag показать созданный
> датасет для тестирования векторного поиска.

## Архитектура

```
kuda-poedem/
├── backend/                  Python, FastAPI
│   ├── app/
│   │   ├── agent.py          create_agent, провайдер модели (GigaChat / OpenAI-совместимый),
│   │   │                     middleware логирования тулов, SqliteSaver-память
│   │   ├── schemas.py        Pydantic-схемы (профиль семьи, карточки)
│   │   ├── tools/            5 инструментов (см. таблицу)
│   │   ├── rag/              корпус карточек, эмбеддер, Qdrant, retrieval
│   │   ├── eval/             датасет вопросов, hit-rate@k / MRR / precision@k,
│   │   │                     выгрузка датасета + experiment в Langfuse
│   │   ├── api.py            /chat /trace /metrics /metrics/run /health
│   ├── scripts/
│   │   ├── run_demo.py       прогон демо-сценария из 8 реплик → artifacts/demo_script.json
│   │   └── export_artifacts.py  выгрузка трейсов/датасета/experiment → artifacts/
│   └── tests/                смоук: тулы, RAG, метрики, API
├── frontend/                 Next.js 15 (App Router, TypeScript)
│   └── app/
│       ├── page.tsx          чат: панель «выбор инструмента» + чанки из Qdrant
│       ├── trace/            журнал тул-вызовов (автообновление)
│       └── metrics/          метрики извлечения: hit-rate / MRR / precision + таблица
├── infra/langfuse/           локальный self-hosted Langfuse (docker-compose)
├── data/cards.jsonl          корпус карточек мероприятий (собственный датасет, 70 шт.)
├── docker-compose.yml        qdrant + backend + frontend
├── backend/Dockerfile, frontend/Dockerfile
└── artifacts/                выгрузка из Langfuse для сдачи (вне git по умолчанию)
```

## Брендинг

Название — «Куда пойдём-поедем», выбранный знак — «Пин-маршрут» в палитре
«Море и коралл» (`#9ED3E8 / #0B2545 / #FF6B4A / #1B6CA8`): логотип
`branding/logo-1-sea.svg`, фавиконка `branding/icon-1-sea.svg`.
В приложении используются `frontend/app/icon.svg` (фавиконка Next.js) и
`frontend/public/brand-mark.svg` (знак в шапке); остальные концепты и палитры —
черновики в `branding/`.

UI-стиль — **«Нео-море» (15)**: диагональный сплит небесно-голубого и кремового,
тёмно-синие контуры 3 px, крупные смещённые тени, заглавные заголовки, локальный
шрифт Nunito (`frontend/app/fonts/`), коралловые кнопки с тёмным текстом.
Все варианты стилей — в `branding/styles.html` и `branding/styles-more.html`.

## Защита агента и лимиты запросов

- **`backend/app/guards.py`**: до вызова LLM отсекает prompt-injection (попытки
  сменить роль/раскрыть системный промпт) и явно посторонние темы (код,
  математика, анекдоты, политика, переводы и т.п.); лимит сообщения — 2000
  символов. Заблокированный запрос не попадает в память и не тратит GigaChat.
- **Валидация аргументов тулов**: длина/диапазоны для всех 5 инструментов;
  некорректный вызов не выполняется и пишется в `TOOL_LOG` с префиксом
  `guard: ...` (видно в UI и `/trace`).
- **Лимиты запросов** (sliding window, `backend/app/rate_limit.py`):
  `/chat` — 12 запросов/мин на сессию и 30/мин на IP; `/metrics/run` — 3/мин
  на IP. Настраивается через `RATE_LIMIT_*` (`RATE_LIMIT_WINDOW_SECONDS`,
  `RATE_LIMIT_CHAT_SESSION`, `RATE_LIMIT_CHAT_IP`,
  `RATE_LIMIT_METRICS_RUN_IP`). При превышении — `429` с JSON `{"answer": ...}`.
- **nginx** (`beget/nginx/poidem-poedem.conf`): по IP — 10 запросов/мин на
  `/api/chat` (burst 8) и 3/мин на `/api/metrics/run`, ответ `429` в JSON.
- Тесты: `backend/tests/test_guards.py`, `backend/tests/test_rate_limit.py`
  (всего 23 passed).

## Прод на Beget

- Приложение: **https://poidem-poedem.kalinet.tech**
- Langfuse: **https://langfuse.kalinet.tech** (закрыт basic-auth; UI — вход Langfuse)
- Стек: `beget/docker-compose.yml` (app + Langfuse v4, наружу только общий
  `proxy-nginx` через `proxy-net`), nginx-блоки в `beget/nginx/`,
  установка в прокси — `beget/bootstrap-proxy.sh`; подробности в `beget/README.md`.
- Бэкенд собран с CPU-only PyTorch; на сервере 8 vCPU / 16 GiB RAM,
  в работе стек занимает ~3 GiB RAM.

## Инструменты агента

| tool | тип | источник данных |
|---|---|---|
| `extract_family_profile` | Structured Output (Pydantic) | текст пользователя → состояние |
| `weather_forecast` | внешний API | open-meteo, без ключа |
| `weekend_ideas_search` | **векторный поиск** | Qdrant + sentence-transformers, карточки `data/cards.jsonl` |
| `city_web_search` | внешний поиск | DuckDuckGo (ddgs), без ключа |
| `budget_calculator` | детерминированный | цены карточек × состав семьи |

## Как закрыты требования «ВАЖНО»

- **Видно, какой инструмент выбрал агент** — middleware `@wrap_tool_call` пишет
  каждый вызов (имя, аргументы, время) в лог и в ответ API; в UI — панель
  «выбор инструмента» справа от чата; в Langfuse — tool calls в трейсе.
- **Данные из векторной БД в ответе** — тул возвращает карточки с id, score и
  метаданными (возраст, погода, цены); ответ агента строится по ним. Контрольный
  сценарий: запрос с бюджетом/фильтрами, ответимый только через базу.
- **Логирование чанков** — найденные карточки печатаются в чат-панели, пишутся
  в лог и в output тул-вызова в Langfuse.
- **Метрики качества извлечения** — `backend/app/eval`: 25 вопросов по
  карточкам с gold-разметкой; hit-rate@k, MRR, precision@k; страница `/metrics`
  и REST `/api/metrics`. Выгрузка датасета и experiment в Langfuse —
  `POST /api/metrics/run` (или кнопка «Выгрузить датасет и прогнать experiment
  в Langfuse» на странице `/metrics`): создаётся dataset `kuda-poedem-retrieval`
  (вопрос + фильтры → gold id) и запускается experiment `retrieval-eval`
  с item-метриками hit@k / rr / precision@k и run-метриками hit_rate@k / mrr /
  precision@k. Без ключей `LANGFUSE_*` эндпоинт возвращает метрики со статусом
  `langfuse: skipped`.
- **Память диалога** — LangGraph checkpointer (`SqliteSaver`), thread на сессию:
  профиль семьи и контекст не переспрашиваются; виден между перезапусками.
- **Трейсинг** — Langfuse (опционально, off по умолчанию): трейсы демо-сценариев
  и experiment по метрикам; выгрузка для сдачи — `artifacts/`.

## Демо-сценарий (для прогона и выгрузки)

1. «Мы из Екатеринбурга, двое детей: Миша 8 — динозавры и космос, Лена 5 —
   рисует» → `extract_family_profile`
2. «Что делать в субботу?» → `weather_forecast` → `weekend_ideas_search`
   (фильтр по погоде и возрасту, чанки видны)
3. «Найди настоящий планетарий у нас» → `city_web_search`
4. «Во сколько обойдётся всей семье?» → `budget_calculator`
5. «А подешевле, до 1500 ₽ на всех?» → повторный поиск с фильтром цены
6. «А в воскресенье что-нибудь дома, если дождь?» → погода + смена категории
7. «Хочу в Диснейленд» → «в базе нет» (контроль галлюцинаций)
8. «Напомни интересы детей» → память; + проверка персистентности между
   перезапусками сервиса.

## Корпус карточек

`data/cards.jsonl` — собственный датасет ~70 карточек идей для выходных
(дома / на улице / мастер-классы / музеи / кафе и прогулки) с метаданными:
категория, минимальный/максимальный возраст, indoor/outdoor/all-weather,
сезон, цена за ребёнка и взрослого, длительность.

# @TODO - заменить на реальные данные
**Честная пометка:** карточки составлены для проекта, цены ориентировочные
и условные. Датасет открытый (MIT вместе с кодом), может пополняться.

## Запуск

```bash
# 1) ключи
cp backend/.env.example backend/.env   # GIGACHAT_CREDENTIALS, LANGFUSE_* (опц.)

# 2) всё через docker compose
docker compose up --build
# frontend: http://localhost:3000, backend: http://localhost:8000/docs

# 3) или локально для разработки
cd backend && pip install -r requirements.txt && uvicorn app.api:app --reload
cd frontend && npm install && npm run dev
```

Без ключей LLM сервис поднимается и отвечает `/health`, чат честно сообщает,
что нужна модель; тулы погоды/поиска/RAG работают без LLM-ключа.

### Langfuse: локальный трейсинг

Langfuse Cloud из сети проекта недоступен (403 от AWS LB), поэтому в репозитории
есть локальный self-hosted Langfuse (v4: postgres + clickhouse + redis + minio +
web + worker):

```bash
docker compose -f infra/langfuse/docker-compose.yml up -d
# UI: http://localhost:3001 (demo@kuda-poedem.local / kuda-poedem-demo)
# в backend/.env прописать:
#   LANGFUSE_HOST=http://localhost:3001
#   LANGFUSE_PUBLIC_KEY=pk-lf-kuda-poedem-local-demo-key
#   LANGFUSE_SECRET_KEY=sk-lf-kuda-poedem-local-demo-key
```

Датасет `kuda-poedem-retrieval` (25 вопросов) и experiment `retrieval-eval`
(метрики hit@5 / MRR / precision@5) создаются в Langfuse:

```bash
curl -X POST http://localhost:8000/metrics/run -H "Content-Type: application/json" -d '{"k": 5}'
# или кнопка «Выгрузить датасет и прогнать experiment в Langfuse» на странице /metrics
```

Демо-сценарий (8 реплик, одна сессия) и выгрузка артефактов для сдачи:

```bash
cd backend
python scripts/run_demo.py          # → artifacts/demo_script.json
python scripts/export_artifacts.py  # → artifacts/langfuse_*.json (трейсы, датасет, experiment)
```

## Стек

- **Backend**: Python 3.11+, FastAPI, LangChain/LangGraph (create_agent,
  middleware, checkpointer), Qdrant (embedded/сервер), sentence-transformers
  (multilingual-e5-base), langfuse (опционально), ddgs, open-meteo.
- **Frontend**: Next.js 14+ (App Router), TypeScript.
- **Инфраструктура**: Docker Compose.

## Ключи и безопасность

Ключи — только в `.env` (в `.gitignore`) или секретах окружения. В коде —
через `os.getenv`, без литералов. Демо-сценарии используют вымышленные семьи;
персональные данные в запросы не попадают (PII-guard — в планах, см. issues).

## Статус

- [x] Тема и архитектура
- [x] Backend: 5 тулов, агент, middleware-логирование, SqliteSaver-память
- [x] RAG: корпус 70 карточек, Qdrant + e5, retrieval с фильтрами
- [x] Eval: 25 вопросов, hit_rate@5 = 1.0, MRR = 0.92, precision@5 = 0.45
- [x] FastAPI: /chat /trace /metrics /health
- [x] Frontend: чат + панель тулов и чанков, /trace, /metrics (build проходит)
- [x] Docker Compose (qdrant + backend + frontend) и Dockerfile
- [x] Смоук-тесты: 8/8 (pytest: корпус, индекс, фильтры, калькулятор, погода,
      метрики, API, Pydantic-схемы)
- [x] Выгрузка датасета и experiment в Langfuse: `POST /api/metrics/run`
      (кнопка на `/metrics`), dataset `kuda-poedem-retrieval`, experiment
      `retrieval-eval`
- [x] Прогон демо-сценария из 8 реплик с ключом GigaChat (GigaChat-3-Ultra);
      агент сам вызывает все 5 тулов, память переживает перезапуск бэкенда
      (трейсы и ответы — в `artifacts/`, вне git)
- [x] Выгрузка из Langfuse в artifacts/ (трейсы демо + dataset/experiment):
      локальный self-hosted Langfuse v4 (`infra/langfuse/`), dataset
      `kuda-poedem-retrieval` (25 вопросов), experiment `retrieval-eval` /
      `e5-base-k5` (hit_rate@5 = 1.0, MRR = 0.921, precision@5 = 0.448)
