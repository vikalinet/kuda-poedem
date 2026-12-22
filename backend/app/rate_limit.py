"""Простые лимиты запросов (sliding window) без внешних зависимостей.

Нужны, чтобы защитить GigaChat-квоту и тяжёлые эндпоинты:
- /chat: лимит на сессию и на IP;
- /metrics/run: отдельный лимит на IP.
Nginx дополнительно ограничивает частоту запросов по IP на входе.
"""
from __future__ import annotations

import os
import threading
import time
from collections import defaultdict, deque

WINDOW_SECONDS = int(os.environ.get("RATE_LIMIT_WINDOW_SECONDS", "60"))
CHAT_PER_SESSION = int(os.environ.get("RATE_LIMIT_CHAT_SESSION", "12"))
CHAT_PER_IP = int(os.environ.get("RATE_LIMIT_CHAT_IP", "30"))
METRICS_RUN_PER_IP = int(os.environ.get("RATE_LIMIT_METRICS_RUN_IP", "3"))

RATE_LIMIT_ANSWER = (
    "Слишком много запросов. Подождите минуту и попробуйте снова."
)


class SlidingWindowRateLimiter:
    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(
        self, rules: list[tuple[str, int]], now: float | None = None
    ) -> tuple[bool, int]:
        """Проверяет сразу несколько правил (ключ, лимит) и учитывает запрос.

        Возвращает (разрешено, через сколько секунд можно повторить).
        Если хотя бы один лимит превышен, счётчики не увеличиваются.
        """
        now = time.monotonic() if now is None else now
        cutoff = now - WINDOW_SECONDS
        with self._lock:
            for key, _limit in rules:
                q = self._events[key]
                while q and q[0] <= cutoff:
                    q.popleft()
            for key, limit in rules:
                if len(self._events[key]) >= limit:
                    oldest = self._events[key][0]
                    retry_after = max(1, int(oldest + WINDOW_SECONDS - now) + 1)
                    return False, retry_after
            for key, _limit in rules:
                self._events[key].append(now)
            # чистим пустые ключи, чтобы не копить IP-адреса
            for key in list(self._events):
                if not self._events[key]:
                    del self._events[key]
        return True, 0


limiter = SlidingWindowRateLimiter()


def check_chat_rate_limit(session_id: str, client_ip: str) -> tuple[bool, int]:
    return limiter.allow(
        [
            (f"chat:session:{session_id}", CHAT_PER_SESSION),
            (f"chat:ip:{client_ip}", CHAT_PER_IP),
        ]
    )


def check_metrics_run_rate_limit(client_ip: str) -> tuple[bool, int]:
    return limiter.allow([(f"metrics-run:ip:{client_ip}", METRICS_RUN_PER_IP)])
