"""Тесты лимитов запросов (sliding window + API 429)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def test_sliding_window_limiter():
    from app.rate_limit import SlidingWindowRateLimiter

    limiter = SlidingWindowRateLimiter()
    assert limiter.allow([("k", 2)], now=100)[0] is True
    assert limiter.allow([("k", 2)], now=101)[0] is True
    allowed, retry_after = limiter.allow([("k", 2)], now=102)
    assert allowed is False and retry_after >= 1
    # окно 60 секунд: в 161 запрос снова проходит
    assert limiter.allow([("k", 2)], now=161)[0] is True


def test_chat_rate_limit_returns_429():
    from fastapi.testclient import TestClient

    from app.api import app

    client = TestClient(app)
    headers = {"x-real-ip": "203.0.113.77"}
    # Первые 12 запросов сессии проходят guard (off-topic -> 200 blocked),
    # 13-й уже режется лимитом сессии и получает 429.
    for i in range(12):
        r = client.post(
            "/chat",
            json={"message": "Напиши код на Python", "session_id": "rate-limit-test"},
            headers=headers,
        )
        assert r.status_code == 200, (i, r.status_code, r.text)
    r = client.post(
        "/chat",
        json={"message": "Напиши код на Python", "session_id": "rate-limit-test"},
        headers=headers,
    )
    assert r.status_code == 429
    data = r.json()
    assert data["guard"]["reason"] == "rate_limit:chat"
    assert "Слишком много запросов" in data["answer"]
    assert "Retry-After" in r.headers
