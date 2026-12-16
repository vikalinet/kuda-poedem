"""Прогон демо-сценария из 8 реплик через POST /chat.

Сохраняет ответы (answer, tool_calls) в artifacts/demo_script.json — выгрузка
для сдачи. Сессия одна, чтобы проверить память диалога.

Запуск (бэкенд уже поднят на :8000):
    python scripts/run_demo.py
    python scripts/run_demo.py --base-url http://127.0.0.1:8000 --out ../artifacts/demo_script.json
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

TURNS = [
    "Мы из Екатеринбурга, двое детей: Миша 8 — динозавры и космос, Лена 5 — рисует",
    "Что делать в субботу?",
    "Найди настоящий планетарий у нас",
    "Во сколько обойдётся всей семье?",
    "А подешевле, до 1500 ₽ на всех?",
    "А в воскресенье что-нибудь дома, если дождь?",
    "Хочу в Диснейленд",
    "Напомни интересы детей",
]


def post_chat(base_url: str, message: str, session_id: str, timeout: int = 300) -> dict:
    data = json.dumps(
        {"message": message, "session_id": session_id, "user_id": "demo-family"},
        ensure_ascii=False,
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/chat",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--session-id", default=None)
    parser.add_argument("--from-turn", type=int, default=1, help="с какой реплики начать (1..8)")
    parser.add_argument("--to-turn", type=int, default=len(TURNS), help="по какую реплику включительно")
    parser.add_argument(
        "--out",
        default=str(Path(__file__).resolve().parents[2] / "artifacts" / "demo_script.json"),
    )
    args = parser.parse_args()

    session_id = args.session_id or f"demo-{uuid.uuid4().hex[:8]}"
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Если файл уже есть для этой же сессии (продолжение после перезапуска) — дополняем.
    if out_path.exists():
        try:
            transcript = json.loads(out_path.read_text(encoding="utf-8"))
            if transcript.get("session_id") != session_id:
                transcript = {"session_id": session_id, "turns": []}
        except Exception:  # noqa: BLE001
            transcript = {"session_id": session_id, "turns": []}
    else:
        transcript = {"session_id": session_id, "turns": []}

    if args.from_turn == 1:
        transcript["turns"] = []

    for i in range(args.from_turn, args.to_turn + 1):
        message = TURNS[i - 1]
        started = time.time()
        print(f"\n=== Ход {i}/{len(TURNS)}: {message}", flush=True)
        try:
            resp = post_chat(args.base_url, message, session_id)
        except urllib.error.HTTPError as e:
            print(f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:500]}", flush=True)
            return 1
        except Exception as e:  # noqa: BLE001
            print(f"{type(e).__name__}: {e}", flush=True)
            return 1
        elapsed = time.time() - started
        tools = [tc.get("tool") or tc.get("name") for tc in resp.get("tool_calls", [])]
        print(f"[{elapsed:.1f} с] тулы: {tools}", flush=True)
        print(f"ответ: {resp.get('answer', '')[:600]}", flush=True)
        transcript["turns"].append(
            {
                "turn": i,
                "message": message,
                "answer": resp.get("answer"),
                "tool_calls": resp.get("tool_calls", []),
                "elapsed_s": round(elapsed, 1),
            }
        )
        out_path.write_text(
            json.dumps(transcript, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    print(f"\nСохранено: {out_path}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
