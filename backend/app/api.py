"""FastAPI: чат с агентом, лог тулов, метрики, health.

Эндпоинты:
- POST /chat        — сообщение пользователя, ответ агента + лог вызовов тулов
- GET  /trace       — журнал вызовов тулов (панель «выбор инструмента»)
- GET  /metrics     — retrieval-метрики на eval-датасете
- POST /metrics/run — метрики + выгрузка датасета и experiment в Langfuse
- GET  /health      — статус сервиса
"""
from __future__ import annotations

import contextlib
import os
import sys
import uuid

# Windows-консоль по умолчанию в cp1251 — ответы агента содержат «₽», «—» и т.п.
# Переводим stdout в UTF-8, чтобы логи не падали с UnicodeEncodeError.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass

from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from langchain.messages import HumanMessage
from langgraph.config import RunnableConfig
from pydantic import BaseModel

load_dotenv()

from app.agent import get_agent  # noqa: E402
from app.eval.langfuse_dataset import langfuse_enabled, run_langfuse_experiment  # noqa: E402
from app.eval.retrieval_eval import run_eval  # noqa: E402
from app.guards import check_user_message  # noqa: E402
from app.rag.store import build_index  # noqa: E402
from app.rate_limit import (  # noqa: E402
    RATE_LIMIT_ANSWER,
    check_chat_rate_limit,
    check_metrics_run_rate_limit,
)
from app.tools.planner_tools import TOOL_LOG  # noqa: E402


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Индексация базы идей (если ещё не построена) + агент с памятью."""
    app.state.agent = get_agent()
    print(f"[startup] индекс идей: {build_index()} карточек")
    yield


app = FastAPI(title="Куда пойдём-поедем", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Langfuse: трейсинг всех вызовов агента
_CALLBACKS = None


def get_callbacks():
    global _CALLBACKS
    if _CALLBACKS is None:
        if os.environ.get("LANGFUSE_PUBLIC_KEY"):
            # Langfuse опционален: импорт только если трейсинг реально включён.
            from langfuse.langchain import CallbackHandler

            _CALLBACKS = [CallbackHandler()]
        else:
            _CALLBACKS = []
    return _CALLBACKS


class ChatRequest(BaseModel):
    message: str
    session_id: str | None = None
    user_id: str | None = None


class MetricsRunRequest(BaseModel):
    k: int = 5


def _client_ip(request: Request) -> str:
    # X-Real-IP выставляет наш nginx; X-Forwarded-For читаем с конца
    # (левый край может подделать клиент).
    real_ip = request.headers.get("x-real-ip")
    if real_ip:
        return real_ip.strip()
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


def _rate_limited_response(
    session_id: str, retry_after: int, reason: str
) -> JSONResponse:
    return JSONResponse(
        status_code=429,
        headers={"Retry-After": str(retry_after)},
        content={
            "session_id": session_id,
            "answer": RATE_LIMIT_ANSWER,
            "tool_calls": [],
            "guard": {"blocked": True, "reason": reason, "retry_after": retry_after},
        },
    )


def _is_broken_history_error(exc: Exception) -> bool:
    """Модель отвергает историю с assistant tool_call без tool-результата.

    Такая история могла остаться в checkpointer, если тул упал с исключением
    (например, таймаут веб-поиска) — GigaChat отвечает 422 INVALID_PARAMS.
    """
    msg = str(exc).lower()
    return (
        "every assistant function call must have a result" in msg
        or "must be followed by tool messages" in msg
        or "tool_call_id" in msg and "must be followed" in msg
    )


@app.post("/chat")
def chat(req: ChatRequest, request: Request):
    session_id = req.session_id or str(uuid.uuid4())

    allowed, retry_after = check_chat_rate_limit(session_id, _client_ip(request))
    if not allowed:
        print(f"[rate-limit] /chat: сессия {session_id[:8]} превысила лимит")
        return _rate_limited_response(session_id, retry_after, "rate_limit:chat")

    guard = check_user_message(req.message)
    if not guard.allowed:
        print(f"[guard] запрос отклонён: {guard.reason}")
        return {
            "session_id": session_id,
            "answer": guard.answer,
            "tool_calls": [],
            "guard": {"blocked": True, "reason": guard.reason},
        }

    config = RunnableConfig(
        configurable={"thread_id": session_id},
        callbacks=get_callbacks(),
    )
    # user_id/session_id — в трейсы Langfuse (propagate_attributes — контекстный менеджер)
    ctx = contextlib.nullcontext()
    if os.environ.get("LANGFUSE_PUBLIC_KEY"):
        try:
            # Langfuse опционален: импортируем только при включённом трейсинге.
            from langfuse import propagate_attributes

            ctx = propagate_attributes(
                user_id=req.user_id or "demo-user",
                session_id=session_id,
                tags=["kuda-poedem"],
                trace_name="kuda-poedem-chat",
            )
        except Exception as e:  # noqa: BLE001
            print(f"[langfuse] propagate не сработал: {e}")

    n_before = len(TOOL_LOG)
    try:
        with ctx:
            try:
                result = app.state.agent.invoke(
                    {"messages": [HumanMessage(req.message)]}, config
                )
            except Exception as e:  # noqa: BLE001
                if not _is_broken_history_error(e):
                    raise
                # Повреждённая сессия (зависший tool_call в истории): очищаем
                # thread и повторяем запрос один раз, чтобы диалог продолжился.
                print(
                    f"[chat] повреждена история сессии {session_id[:8]}: "
                    f"{type(e).__name__}; сбрасываю thread и повторяю запрос"
                )
                app.state.agent.checkpointer.delete_thread(session_id)
                result = app.state.agent.invoke(
                    {"messages": [HumanMessage(req.message)]}, config
                )
        answer = result["messages"][-1].content
    except Exception as e:  # noqa: BLE001 — чаще всего отсутствие LLM-ключа
        print(f"[chat] ошибка агента: {type(e).__name__}: {e}")
        answer = (
            "Не удалось вызвать LLM. Проверьте ключи в backend/.env "
            "(GIGACHAT_CREDENTIALS или OPENAI_API_KEY) и перезапустите сервис. "
            f"Детали: {type(e).__name__}."
        )

    return {
        "session_id": session_id,
        "answer": answer,
        "tool_calls": TOOL_LOG[n_before:],  # только вызовы этого запроса
    }


@app.get("/trace")
def trace():
    return {"tool_calls": TOOL_LOG}


def _metrics_payload(k: int) -> dict:
    r = run_eval(k=k)
    # В rows метрики названы hit@{k} / precision@{k}; фронт читает hit / precision
    rows = [
        {**row, "hit": row[f"hit@{k}"], "precision": row[f"precision@{k}"]}
        for row in r["rows"]
    ]
    return {
        "k": r["k"],
        "n_questions": r["n_questions"],
        "hit_rate": r[f"hit_rate@{k}"],
        "mrr": r["mrr"],
        "precision": r[f"precision@{k}"],
        "rows": rows,
    }


@app.get("/metrics")
def metrics(k: int = 5):
    return _metrics_payload(k)


@app.post("/metrics/run")
def metrics_run(request: Request, req: MetricsRunRequest | None = None):
    """Считает метрики и выгружает датасет + experiment в Langfuse.

    Без LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY возвращает метрики
    со статусом langfuse=skipped.
    """
    allowed, retry_after = check_metrics_run_rate_limit(_client_ip(request))
    if not allowed:
        print("[rate-limit] /metrics/run: превышен лимит")
        return _rate_limited_response("", retry_after, "rate_limit:metrics_run")

    k = (req or MetricsRunRequest()).k
    payload = _metrics_payload(k)

    if not langfuse_enabled():
        payload["langfuse"] = {
            "status": "skipped",
            "reason": "LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY не заданы",
        }
        return payload

    try:
        payload["langfuse"] = run_langfuse_experiment(k=k)
    except Exception as e:  # noqa: BLE001 — сеть/ключи не должны ронять API
        print(f"[langfuse] experiment не сработал: {type(e).__name__}: {e}")
        payload["langfuse"] = {"status": "error", "error": f"{type(e).__name__}: {e}"}
    return payload


@app.get("/health")
def health():
    return {"status": "ok"}
