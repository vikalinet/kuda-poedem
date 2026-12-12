"""Векторный индекс идей выходных: Qdrant + sentence-transformers.

Индексация корпуса карточек и retrieval с фильтрами по возрасту, погоде
и цене. Эмбеддер — multilingual-e5-base (префиксы query/passage).
Qdrant — встроенный режим (локальная папка) или сервер (QDRANT_URL).
"""
from __future__ import annotations

import os
from pathlib import Path

from qdrant_client import QdrantClient, models

from .cards import card_text, load_cards

EMBED_MODEL = "intfloat/multilingual-e5-base"
COLLECTION = "weekend_ideas"
DATA_DIR = Path(os.environ.get("PLANNER_DATA_DIR", "data"))
QDRANT_DIR = Path(os.environ.get("PLANNER_QDRANT_DIR", "qdrant_storage"))

NO_ANSWER_THRESHOLD = 0.35  # ниже — «в базе нет подходящих идей»

_EMBEDDER = None
_CLIENT = None


def get_embedder():
    global _EMBEDDER
    if _EMBEDDER is None:
        from sentence_transformers import SentenceTransformer

        _EMBEDDER = SentenceTransformer(EMBED_MODEL)
    return _EMBEDDER


def get_client() -> QdrantClient:
    global _CLIENT
    if _CLIENT is None:
        url = os.environ.get("QDRANT_URL")
        _CLIENT = (
            QdrantClient(url=url, api_key=os.environ.get("QDRANT_API_KEY") or None)
            if url
            else QdrantClient(path=str(QDRANT_DIR))
        )
    return _CLIENT


def _must_filters(
    age: int | None = None,
    weather: str | None = None,
    max_price: int | None = None,
) -> list[models.FieldCondition] | None:
    """Qdrant-фильтр: возраст ребёнка, погода (indoor/outdoor/all_weather),
    максимальная цена за ребёнка."""
    conditions = []
    if age is not None:
        conditions += [
            models.FieldCondition(key="age_min", range=models.Range(lte=age)),
            models.FieldCondition(key="age_max", range=models.Range(gte=age)),
        ]
    if weather:
        # all_weather подходит под любой запрос; иначе — точное совпадение
        conditions.append(
            models.FieldCondition(
                key="weather", match=models.MatchAny(any=[weather, "all_weather"])
            )
        )
    if max_price is not None:
        conditions.append(
            models.FieldCondition(key="price_child", range=models.Range(lte=max_price))
        )
    return conditions or None


def build_index(rebuild: bool = False) -> int:
    """Индексирует карточки из data/cards.jsonl. Возвращает число точек."""
    cards = load_cards()
    client = get_client()
    if client.collection_exists(COLLECTION):
        if not rebuild:
            return len(cards)
        client.delete_collection(COLLECTION)

    dim = get_embedder().get_sentence_embedding_dimension()
    client.create_collection(
        COLLECTION,
        vectors_config=models.VectorParams(size=dim, distance=models.Distance.COSINE),
    )

    texts = [card_text(c) for c in cards]
    vectors = get_embedder().encode(
        ["passage: " + t for t in texts], normalize_embeddings=True
    )
    client.upsert(
        COLLECTION,
        points=models.Batch(
            ids=[c["id"] for c in cards],
            vectors=vectors.tolist(),
            payloads=cards,
        ),
    )
    return len(cards)


def search_ideas(
    query: str,
    top_k: int = 5,
    age: int | None = None,
    weather: str | None = None,
    max_price: int | None = None,
) -> list[dict]:
    """Поиск идей: ближайшие карточки + score + метаданные (чанки для лога)."""
    vector = get_embedder().encode(["query: " + query], normalize_embeddings=True)[0]
    result = get_client().query_points(
        COLLECTION,
        query=vector.tolist(),
        limit=top_k,
        query_filter=models.Filter(must=_must_filters(age, weather, max_price)),
    )
    return [
        {"id": int(p.id), "score": round(float(p.score), 3), **p.payload}
        for p in result.points
    ]
