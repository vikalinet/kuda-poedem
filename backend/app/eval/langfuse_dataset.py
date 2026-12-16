"""Выгрузка eval-датасета в Langfuse и experiment по метрикам извлечения.

- Датасет `kuda-poedem-retrieval`: 25 вопросов с gold-карточками (input — вопрос
  и фильтры, expected_output — gold id).
- Experiment: task достаёт top-k из Qdrant, item- и run-эвалуаторы считают
  hit@k, RR и precision@k — те же метрики, что в /metrics.

Работает только при заданных LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY;
без ключей вызывающий код получает статус skipped и API остаётся рабочим.
"""
from __future__ import annotations

import os

from app.eval.retrieval_eval import QUESTIONS
from app.rag.store import search_ideas

DATASET_NAME = "kuda-poedem-retrieval"
EXPERIMENT_NAME = "retrieval-eval"


def langfuse_enabled() -> bool:
    return bool(
        os.environ.get("LANGFUSE_PUBLIC_KEY")
        and os.environ.get("LANGFUSE_SECRET_KEY")
    )


def _get_langfuse():
    from langfuse import get_client

    return get_client()


def _field(obj, name):
    """Достаёт поле из объекта Evaluation / dict."""
    return obj[name] if isinstance(obj, dict) else getattr(obj, name)


def sync_dataset(langfuse=None) -> dict:
    """Создаёт/обновляет датасет вопросов в Langfuse (идемпотентно по id)."""
    lf = langfuse or _get_langfuse()
    lf.create_dataset(
        name=DATASET_NAME,
        description=(
            "Eval-датасет векторного поиска идей выходных: вопрос → gold id карточек "
            "из data/cards.jsonl. Используется для метрик hit@k / MRR / precision@k."
        ),
        metadata={"corpus": "data/cards.jsonl", "n_questions": len(QUESTIONS)},
    )
    for i, item in enumerate(QUESTIONS):
        lf.create_dataset_item(
            # id уникален на уровне проекта — префикс датасета, чтобы не конфликтовать
            # с другими датасетами и при повторном создании.
            id=f"{DATASET_NAME}-q{i:02d}",
            dataset_name=DATASET_NAME,
            input={"query": item["q"], "filters": item.get("f", {})},
            expected_output={"gold_ids": item["gold"]},
            metadata={"kind": "retrieval", "n_gold": len(item["gold"])},
        )
    print(f"[langfuse] датасет {DATASET_NAME}: {len(QUESTIONS)} вопросов")
    return {"dataset": DATASET_NAME, "items": len(QUESTIONS)}


def _make_task(k: int):
    def task(*, item, **kwargs):
        inp = item["input"] if isinstance(item, dict) else item.input
        hits = search_ideas(
            inp["query"], top_k=k, **(inp.get("filters") or {})
        )
        return {
            "found_ids": [h["id"] for h in hits],
            "found": [
                {"id": h["id"], "title": h["title"], "score": h["score"]}
                for h in hits
            ],
        }

    return task


def _make_evaluators(k: int):
    from langfuse import Evaluation

    def retrieval_evaluator(*, input, output, expected_output, metadata=None, **kwargs):
        gold = set(expected_output["gold_ids"])
        found = output["found_ids"]
        ranks = [r for r, cid in enumerate(found, 1) if cid in gold]
        rank = min(ranks) if ranks else None
        return [
            Evaluation(
                name=f"hit@{k}",
                value=1.0 if rank else 0.0,
                comment=f"gold {sorted(gold)}, найдено {found}",
            ),
            Evaluation(
                name="rr",
                value=1.0 / rank if rank else 0.0,
                comment=f"позиция первого попадания: {rank}",
            ),
            Evaluation(
                name=f"precision@{k}",
                value=len(ranks) / k,
                comment=f"попаданий {len(ranks)} из {k}",
            ),
        ]

    def run_evaluator(*, item_results, **kwargs):
        def mean(name: str) -> float:
            vals = [
                _field(e, "value")
                for r in item_results
                for e in r.evaluations
                if _field(e, "name") == name
            ]
            return sum(vals) / len(vals) if vals else 0.0

        n = len(item_results)
        return [
            Evaluation(
                name=f"hit_rate@{k}",
                value=mean(f"hit@{k}"),
                comment=f"среднее по {n} вопросам",
            ),
            Evaluation(name="mrr", value=mean("rr"), comment=f"среднее по {n} вопросам"),
            Evaluation(
                name=f"precision@{k}",
                value=mean(f"precision@{k}"),
                comment=f"среднее по {n} вопросам",
            ),
        ]

    return [retrieval_evaluator], [run_evaluator]


def run_langfuse_experiment(k: int = 5) -> dict:
    """Выгружает датасет и прогоняет experiment с метриками извлечения."""
    lf = _get_langfuse()
    dataset_info = sync_dataset(lf)

    dataset = lf.get_dataset(DATASET_NAME)
    evaluators, run_evaluators = _make_evaluators(k)
    result = dataset.run_experiment(
        name=EXPERIMENT_NAME,
        run_name=f"e5-base-k{k}",
        description=(
            "Векторный поиск идей выходных: multilingual-e5-base + Qdrant, "
            f"top-{k}, метрики hit@k / MRR / precision@k."
        ),
        task=_make_task(k),
        evaluators=evaluators,
        run_evaluators=run_evaluators,
        metadata={"embedder": "intfloat/multilingual-e5-base", "top_k": str(k)},
    )

    run_scores = {
        _field(e, "name"): _field(e, "value") for e in result.run_evaluations
    }
    lf.flush()
    print(
        f"[langfuse] experiment {result.experiment_id}: "
        f"{result.experiment_url or 'url недоступен'}, метрики: {run_scores}"
    )
    return {
        "status": "ok",
        "dataset": dataset_info["dataset"],
        "experiment_id": result.experiment_id,
        "experiment_url": result.experiment_url,
        "run_metrics": run_scores,
        "items": len(result.item_results),
    }
