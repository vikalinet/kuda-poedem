"""Датасет для тестирования векторного поиска и метрики качества извлечения.

Каждый вопрос знает gold-карточку (id). Метрики: hit-rate@k, MRR, precision@k.
Прогон не использует LLM — только эмбеддер и Qdrant, поэтому дёшево.
Датасет выгружается в Langfuse как dataset (см. api.py /metrics/run).
"""
from __future__ import annotations

from app.rag.store import search_ideas

# (question, gold_ids, filter_kwargs)
# gold сверены с data/cards.jsonl по фактическим id карточек
QUESTIONS: list[dict] = [
    {"q": "Что-нибудь про динозавров для ребёнка", "gold": [1, 18]},
    {"q": "Идеи про космос и ракеты", "gold": [2, 30, 17]},
    {"q": "Куда сходить, если весь день дождь", "gold": [3, 5, 13, 25, 55, 63, 66, 69], "f": {"weather": "indoor"}},
    {"q": "Опыты и наука для детей дома", "gold": [8, 22, 37, 19]},
    {"q": "Планетарий: программа про звёзды", "gold": [17, 25]},
    {"q": "Аквариум или океанариум", "gold": [20]},
    {"q": "Куда с ребёнком 4 лет в плохую погоду", "gold": [3, 13, 48, 55, 63, 64, 65, 69], "f": {"age": 4, "weather": "indoor"}},
    {"q": "Активности на улице летом", "gold": [39, 40, 41, 46, 50, 53], "f": {"weather": "outdoor"}},
    {"q": "Зимние развлечения: лыжи и каток", "gold": [42, 43, 65], "f": {"weather": "outdoor"}},
    {"q": "Зоопарк: посмотреть животных", "gold": [38, 44]},
    {"q": "Мастер-класс по лепке или керамика", "gold": [27, 32]},
    {"q": "Готовим вместе с детьми", "gold": [6, 28, 14]},
    {"q": "Настольные игры всей семьёй", "gold": [4, 57]},
    {"q": "Плавание и вода", "gold": [3, 63, 66, 53]},
    {"q": "Скалолазание для детей", "gold": [64, 47]},
    {"q": "Где пообедать с детьми, где есть игровая", "gold": [56, 62, 58]},
    {"q": "Рисование и творчество для дошкольника", "gold": [10, 29, 16]},
    {"q": "Роботы и программирование", "gold": [24, 34, 31]},
    {"q": "Катание на лошадях или пони", "gold": [51]},
    {"q": "Бюджетные идеи до 300 рублей на ребёнка", "gold": [2, 7, 9, 10, 12], "f": {"max_price": 300}},
    {"q": "Что-нибудь спортивное и активное дома", "gold": [13, 48, 68, 69]},
    {"q": "Квест по городу для подростков", "gold": [45, 7, 52]},
    {"q": "Рыбалка с детьми", "gold": [54, 50]},
    {"q": "Мороженое и кафе летом", "gold": [60, 56, 57, 62, 58]},
    {"q": "Театр и спектакли", "gold": [5, 31]},
]


def run_eval(k: int = 5) -> dict:
    """Считает hit-rate@k, MRR, precision@k по датасету QUESTIONS."""
    rows = []
    for item in QUESTIONS:
        found = [h["id"] for h in search_ideas(item["q"], top_k=k, **item.get("f", {}))]
        gold = set(item["gold"])
        hits_rank = [r for r, cid in enumerate(found, 1) if cid in gold]
        rows.append(
            {
                "q": item["q"],
                "gold": sorted(gold),
                "found": found,
                f"hit@{k}": int(bool(hits_rank)),
                "rr": 1 / min(hits_rank) if hits_rank else 0.0,
                f"precision@{k}": len(hits_rank) / k,
            }
        )

    n = len(rows)
    return {
        "k": k,
        "n_questions": n,
        f"hit_rate@{k}": sum(r[f"hit@{k}"] for r in rows) / n,
        "mrr": sum(r["rr"] for r in rows) / n,
        f"precision@{k}": sum(r[f"precision@{k}"] for r in rows) / n,
        "rows": rows,
        "misses": [r for r in rows if not r[f"hit@{k}"]],
    }
