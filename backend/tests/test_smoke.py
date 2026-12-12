"""Смоук-тесты: тулы без LLM-ключей, метрики, сборка API.

Запуск: pytest tests/test_smoke.py -v
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ.setdefault("PLANNER_PROVIDER", "gigachat")


def test_cards_corpus():
    from app.rag.cards import load_cards

    cards = load_cards()
    assert len(cards) >= 70
    for c in cards:
        assert c["weather"] in ("indoor", "outdoor", "all_weather")
        assert 0 <= c["age_min"] < c["age_max"] <= 17
        assert c["price_child"] >= 0 and c["price_adult"] >= 0


def test_index_and_search():
    from app.rag.store import build_index, search_ideas

    n = build_index()
    assert n == 70
    hits = search_ideas("динозавры для детей", top_k=3)
    assert hits and hits[0]["id"] == 1


def test_search_filters():
    from app.rag.store import search_ideas

    for h in search_ideas("идеи", top_k=5, max_price=300):
        assert h["price_child"] <= 300
    for h in search_ideas("идеи", top_k=5, age=4, weather="indoor"):
        assert h["age_min"] <= 4 <= h["age_max"]
        assert h["weather"] in ("indoor", "all_weather")


def test_budget_calculator():
    from app.tools.planner_tools import budget_calculator

    out = budget_calculator.invoke(
        {"adults": 2, "children": 2, "price_adult": 600, "price_child": 400, "budget": 2000}
    )
    assert "2000" in out and "влез" in out.lower() or "вписыва" in out.lower()


def test_weather_forecast():
    from app.tools.planner_tools import weather_forecast

    out = weather_forecast.invoke({"city": "Москва", "days": 2})
    assert "прогноз" in out.lower() or "°C" in out


def test_eval_metrics():
    from app.eval.retrieval_eval import run_eval

    r = run_eval(k=5)
    assert r["n_questions"] == 25
    assert r["hit_rate@5"] >= 0.9
    assert r["mrr"] >= 0.7


def test_api_builds():
    from fastapi.testclient import TestClient

    from app.api import app  # noqa: F811 — импорт FastAPI-приложения

    client = TestClient(app)
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_profile_validation():
    from app.schemas import FamilyProfile

    p = FamilyProfile.model_validate(
        {"city": "Казань", "adults": 2, "children": [{"name": "Аня", "age": 6, "interests": ["космос"]}]}
    )
    assert p.children[0].age == 6
