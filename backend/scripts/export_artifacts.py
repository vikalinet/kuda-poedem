"""Выгрузка трейсов, датасета и experiment из Langfuse в artifacts/ (для сдачи).

Читает LANGFUSE_HOST / LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY из backend/.env.
Langfuse v4 (events-only): трейсы и наблюдения читаются через /api/public/v2/observations
(SDK observations.get_many), оценки — через scores.get_many, experiment — через
experiments.list/list_items. Датасет с items и runs — GET /api/public/datasets/{name}.

Запуск (из папки backend):
    python scripts/export_artifacts.py
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
from collections import defaultdict
from pathlib import Path

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
DATASET_NAME = "kuda-poedem-retrieval"


def _dump(obj):
    if hasattr(obj, "model_dump"):
        return obj.model_dump(mode="json")
    return obj


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[artifacts] {path.name}: {len(json.dumps(data, ensure_ascii=False))} байт")


def _all_pages(fetch, limit: int = 100) -> list[dict]:
    """Собирает все страницы курсорной выдачи SDK (observations / scores)."""
    items: list[dict] = []
    cursor = None
    while True:
        resp = _dump(fetch(limit=limit, cursor=cursor))
        page = resp.get("data") or []
        if isinstance(page, dict):
            page = page.get("data") or []
        items.extend(page)
        cursor = (resp.get("meta") or {}).get("cursor")
        if not cursor or not page:
            break
    return items


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default=str(ROOT / "artifacts"))
    args = parser.parse_args()
    out_dir = Path(args.out_dir)

    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    host = os.environ["LANGFUSE_HOST"].rstrip("/")
    pk = os.environ["LANGFUSE_PUBLIC_KEY"]
    sk = os.environ["LANGFUSE_SECRET_KEY"]
    auth = (pk, sk)

    from langfuse import Langfuse

    lf = Langfuse(public_key=pk, secret_key=sk, host=host)
    try:
        # 1. Наблюдения и оценки (v4 events-only API) → группируем по traceId.
        observations = _all_pages(lambda **kw: lf.api.observations.get_many(**kw))
        _write(out_dir / "langfuse_observations.json", observations)
        scores = _all_pages(lambda **kw: lf.api.scores.get_many(**kw))
        _write(out_dir / "langfuse_scores.json", scores)

        by_trace: dict[str, list[dict]] = defaultdict(list)
        for obs in observations:
            by_trace[obs["traceId"]].append(obs)
        scores_by_trace: dict[str, list[dict]] = defaultdict(list)
        for sc in scores:
            tid = sc.get("traceId") or (sc.get("metadata") or {}).get("traceId")
            if tid:
                scores_by_trace[tid].append(sc)

        traces = []
        for tid, obs_list in by_trace.items():
            root = next(
                (o for o in obs_list if o.get("isRootObservation")), obs_list[0]
            )
            traces.append(
                {
                    "id": tid,
                    "name": root.get("name"),
                    "timestamp": root.get("startTime"),
                    "latency": root.get("latency"),
                    "userId": root.get("userId"),
                    "sessionId": root.get("sessionId"),
                    "tags": root.get("tags"),
                    "observations": obs_list,
                    "scores": scores_by_trace.get(tid, []),
                }
            )
        traces.sort(key=lambda t: t.get("timestamp") or "")
        _write(out_dir / "langfuse_traces.json", {"data": traces, "count": len(traces)})

        # 2. Датасет (items + runs) и список датасетов.
        ds = requests.get(
            f"{host}/api/public/datasets/{DATASET_NAME}", auth=auth, timeout=60
        )
        ds.raise_for_status()
        ds_json = ds.json()
        _write(out_dir / "langfuse_dataset_retrieval.json", ds_json)
        if ds_json.get("items"):
            _write(out_dir / "langfuse_dataset_items.json", ds_json["items"])
        _write(out_dir / "langfuse_datasets.json", _dump(lf.api.datasets.list(limit=100)))

        # 3. Experiments и item-результаты.
        since = dt.datetime(2020, 1, 1, tzinfo=dt.timezone.utc)
        exps = _dump(lf.api.experiments.list(from_start_time=since, limit=100))
        _write(out_dir / "langfuse_experiments.json", exps)
        exp_list = exps.get("data", []) if isinstance(exps, dict) else []
        if exp_list:
            items = _dump(
                lf.api.experiments.list_items(
                    from_start_time=since, experiment_id=exp_list[0]["id"], limit=100
                )
            )
            _write(out_dir / "langfuse_experiment_items.json", items)
    finally:
        lf.flush()

    print(f"[artifacts] готово: {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
