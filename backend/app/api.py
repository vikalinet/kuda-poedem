"""FastAPI: чат с агентом, лог тулов, метрики, health.

Эндпоинты:
- POST /chat        — сообщение пользователя, ответ агента + лог вызовов тулов
- GET  /trace       — журнал вызовов тулов (панель «выбор инструмента»)
- GET  /metrics     — retrieval-метрики на eval-датасете
- GET  /health      — статус сервиса
"""
from __future__ import annotations

import uuid

from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from langchain.messages import HumanMessage
from langgraph.config import RunnableConfig
from pydantic import BaseModel

load_dotenv()

from app.agent import get_agent  # noqa: E402
from app.rag.store import build_index  # noqa: E402
from app.tools.planner_tools import TOOL_LOG  # noqa: E402


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Индексация базы идей (если ещё не построена) + агент с памятью."""
    app.state.agent = get_agent()
    print(f"[startup] индекс идей: {build_index()} карточек")
    yield


app = FastAPI(title="Kuda Poedem", version="1.0.0", lifespan=lifespan)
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
        import os

        if os.environ.get("LANGFUSE_PUBLIC_KEY"):
            from langfuse.langchain import CallbackHandler

            _CALLBACKS = [CallbackHandler()]
        else:
            _CALLBACKS = []
    return _CALLBACKS


class ChatRequest(BaseModel):
    message: str
    session_id: str | None = None
    user_id: str | None = None


@app.post("/chat")
def chat(req: ChatRequest):
    session_id = req.session_id or str(uuid.uuid4())
    config = RunnableConfig(
        configurable={"thread_id": session_id},
        callbacks=get_callbacks(),
    )
    # user_id/session_id — в трейсы Langfuse (propagate_attributes)
    try:
        import os

        if os.environ.get("LANGFUSE_PUBLIC_KEY"):
            from langfuse import propagate_attributes

            propagate_attributes(
                user_id=req.user_id or "demo-user",
                session_id=session_id,
                tags=["kuda-poedem"],
            )
    except Exception as e:  # noqa: BLE001
        print(f"[langfuse] propagate не сработал: {e}")

    n_before = len(TOOL_LOG)
    try:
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


@app.get("/metrics")
def metrics(k: int = 5):
    from app.eval.retrieval_eval import run_eval

    r = run_eval(k=k)
    return {
        "k": r["k"],
        "n_questions": r["n_questions"],
        "hit_rate": r[f"hit_rate@{k}"],
        "mrr": r["mrr"],
        "precision": r[f"precision@{k}"],
        "rows": r["rows"],
    }


@app.get("/health")
def health():
    return {"status": "ok"}
