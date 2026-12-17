"""Карточки идей для выходных — собственный датасет проекта.

Каждая карточка: id, название, описание (текст для векторного поиска),
категория, возраст (min/max), погода (indoor/outdoor/all_weather),
сезон, цена за ребёнка и взрослого в рублях (ориентировочно, условно),
длительность в часах.

Данные составлены для учебного проекта: названия категорий реальные,
цены условные. Пополняется простым добавлением строк в конец файла.
"""
from __future__ import annotations

import json
from pathlib import Path

_HERE = Path(__file__).resolve()
# В репозитории: <root>/backend/app/rag/cards.py → parents[3]/data/cards.jsonl.
# В Docker-образе: /srv/app/rag/cards.py → /srv/data/cards.jsonl (parents[2]).
CARDS_PATH = _HERE.parents[3] / "data" / "cards.jsonl"
if not CARDS_PATH.exists():
    CARDS_PATH = _HERE.parents[2] / "data" / "cards.jsonl"

Card = dict


def load_cards(path: Path | str = CARDS_PATH) -> list[Card]:
    """Читает JSONL-корпус карточек."""
    cards = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            cards.append(json.loads(line))
    return cards


def card_text(card: Card) -> str:
    """Текст карточки для эмбеддинга: название + описание + атрибуты."""
    return (
        f"{card['title']}. {card['description']} "
        f"Категория: {card['category']}. "
        f"Возраст: {card['age_min']}–{card['age_max']} лет. "
        f"Погода: {WEATHER_LABELS[card['weather']]}. "
        f"Длительность: {card['duration_hours']} ч."
    )


WEATHER_LABELS = {
    "indoor": "подходит для дома и плохой погоды",
    "outdoor": "на улице, в хорошую погоду",
    "all_weather": "в любую погоду",
}
