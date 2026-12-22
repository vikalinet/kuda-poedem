"""Инструменты агента. Каждый тул: docstring (по нему модель выбирает),
логирование вызова и найденных чанков, безопасные внешние запросы."""
from __future__ import annotations

import datetime as dt
import json
import os
import time

import requests
from langchain.tools import tool

from app.rag.store import NO_ANSWER_THRESHOLD, search_ideas
from app.schemas import FamilyProfile

# Журнал вызовов тулов — читает API для панели «выбор инструмента» в UI.
TOOL_LOG: list[dict] = []


def _log(tool: str, args: dict, result: str, chunks: list[dict] | None = None):
    entry = {
        "tool": tool,
        "args": args,
        "result": result[:2000],
        "chunks": chunks or [],
        "ts": time.strftime("%H:%M:%S"),
    }
    TOOL_LOG.append(entry)
    print(f"[тул] {tool}({json.dumps(args, ensure_ascii=False)})")
    if chunks:
        preview = "; ".join(
            f"#{c.get('id')} {c.get('score')} {c.get('title', '')}" for c in chunks[:5]
        )
        print(f"[чанки] {tool}: {preview}")


def _invalid_args(tool: str, args: dict, reason: str) -> str:
    """Защита инструментов: некорректные аргументы не выполняем, а логируем."""
    print(f"[guard] {tool}: {reason}")
    _log(tool, args, f"guard: {reason}")
    return f"Некорректные аргументы инструмента {tool}: {reason}. Исправь вызов."


@tool
def extract_family_profile(text: str) -> str:
    """Разбирает описание семьи (город, число взрослых, дети с возрастами
    и интересами, бюджет) и сохраняет его. Вызывать, когда пользователь
    впервые рассказывает о семье."""
    # Разбор делает LLM: тул принимает уже структурированный JSON из
    # structured-output шага агента; здесь — валидация и сохранение.
    if not isinstance(text, str) or not text.strip() or len(text) > 5000:
        return _invalid_args(
            "extract_family_profile",
            {"text": str(text)[:200]},
            "text должен быть строкой до 5000 символов",
        )
    try:
        data = json.loads(text)
        profile = FamilyProfile.model_validate(data)
    except Exception as e:  # noqa: BLE001 — модель может прислать мусор
        return f"Не удалось разобрать профиль семьи: {e}. Попроси JSON по схеме."

    global CURRENT_PROFILE
    CURRENT_PROFILE = profile.model_dump()
    _log("extract_family_profile", {"text": text[:200]}, f"profile saved: {CURRENT_PROFILE}")
    return f"Профиль сохранён: {profile.model_dump_json()}"


CURRENT_PROFILE: dict | None = None


@tool
def weekend_ideas_search(
    query: str,
    age: int | None = None,
    weather: str | None = None,
    max_price: int | None = None,
    top_k: int = 5,
) -> str:
    """Поиск идей для выходных в векторной базе знаний. Отвечает на вопросы
    «чем заняться», «что делать в выходные». Фильтры: age — возраст ребёнка,
    weather — 'indoor' (дом/плохая погода) или 'outdoor' (улица/хорошая
    погода), max_price — максимальная цена за ребёнка. Возвращает карточки
    с ценами и метаданными."""
    bad = None
    if not isinstance(query, str) or not query.strip() or len(query) > 300:
        bad = "query должен быть непустой строкой до 300 символов"
    elif age is not None and not (0 <= age <= 17):
        bad = "age должен быть от 0 до 17"
    elif weather is not None and weather not in ("indoor", "outdoor"):
        bad = "weather должен быть indoor или outdoor"
    elif max_price is not None and not (0 <= max_price <= 1_000_000):
        bad = "max_price должен быть от 0 до 1 000 000"
    elif not (1 <= top_k <= 10):
        bad = "top_k должен быть от 1 до 10"
    if bad:
        return _invalid_args(
            "weekend_ideas_search",
            {"query": str(query)[:100], "age": age, "weather": weather, "max_price": max_price, "top_k": top_k},
            bad,
        )
    query = query.strip()
    start = time.perf_counter()
    hits = search_ideas(
        query, top_k=top_k, age=age, weather=weather, max_price=max_price
    )
    elapsed = round(time.perf_counter() - start, 3)

    top_score = hits[0]["score"] if hits else 0.0
    if top_score < NO_ANSWER_THRESHOLD:
        _log(
            "weekend_ideas_search",
            {"query": query, "age": age, "weather": weather, "max_price": max_price},
            f"ничего не найдено (score {top_score})",
            chunks=hits,
        )
        return (
            f"В базе идей ничего подходящего не найдено "
            f"(лучший score {top_score:.2f} ниже порога {NO_ANSWER_THRESHOLD})."
        )

    # Логирование чанков: id, score, метаданные
    chunk_log = [
        {
            "id": h["id"],
            "score": h["score"],
            "title": h["title"],
            "category": h.get("category_label"),
            "weather": h["weather"],
            "ages": [h["age_min"], h["age_max"]],
            "prices": [h["price_child"], h["price_adult"]],
        }
        for h in hits
    ]
    _log(
        "weekend_ideas_search",
        {"query": query, "age": age, "weather": weather, "max_price": max_price},
        f"{len(hits)} карточек, {elapsed} c, топ-score {top_score}",
        chunks=chunk_log,
    )

    blocks = [
        f"[идея #{h['id']}] {h['title']} (категория: {h['category_label']}, "
        f"возраст {h['age_min']}–{h['age_max']}, {h['weather']}, "
        f"цена: ребёнок {h['price_child']} ₽ / взрослый {h['price_adult']} ₽, "
        f"~{h['duration_hours']} ч, score {h['score']})\n{h['description']}"
        for h in hits
    ]
    return (
        "Найдено в базе идей. Отвечай строго по этим карточкам, если ничего "
        "подходящего нет — так и скажи:\n\n" + "\n\n".join(blocks)
    )


@tool
def weather_forecast(city: str, days: int = 3) -> str:
    """Прогноз погоды в городе на ближайшие дни (open-meteo, бесплатные
    данные). Возвращает температуру, осадки и ветер по дням. Вызывать
    перед рекомендациями активностей на улице."""
    if not isinstance(city, str) or not city.strip() or len(city) > 100:
        return _invalid_args(
            "weather_forecast", {"city": str(city)[:100], "days": days}, "city должен быть строкой до 100 символов"
        )
    if not (1 <= days <= 7):
        return _invalid_args("weather_forecast", {"city": city, "days": days}, "days должен быть от 1 до 7")
    city = city.strip()
    try:
        geo = requests.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": city, "count": 1, "language": "ru"},
            timeout=10,
        ).json()
        if "results" not in geo:
            _log("weather_forecast", {"city": city}, "город не найден")
            return f"Город '{city}' не найден."
        place = geo["results"][0]
        forecast = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": place["latitude"],
                "longitude": place["longitude"],
                "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,wind_speed_10m_max",
                "timezone": "auto",
                "forecast_days": min(days, 7),
            },
            timeout=10,
        ).json()["daily"]
    except Exception as e:  # noqa: BLE001 — не роняем ход агента из-за сети
        print(f"[тул] weather_forecast недоступен: {type(e).__name__}: {e}")
        _log("weather_forecast", {"city": city}, f"прогноз недоступен: {type(e).__name__}")
        return (
            f"Прогноз погоды сейчас недоступен ({type(e).__name__}). "
            "Предложи идеи с оговоркой, что погоду стоит проверить."
        )

    WEEKDAYS = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"]

    lines = []
    for i, date in enumerate(forecast["time"]):
        d = dt.date.fromisoformat(date)
        lines.append(
            f"{d.strftime('%d.%m')} ({WEEKDAYS[d.weekday()]}): "
            f"от {forecast['temperature_2m_min'][i]:.0f} до {forecast['temperature_2m_max'][i]:.0f}°C, "
            f"осадки {forecast['precipitation_sum'][i]:.1f} мм, "
            f"ветер до {forecast['wind_speed_10m_max'][i]:.0f} км/ч"
        )
    text = "Прогноз погоды для " + city + ":\n" + "\n".join(lines)
    _log("weather_forecast", {"city": city, "days": days}, text)
    return text


def _search_web(query: str, max_results: int = 5) -> tuple[list[dict], str]:
    """Нестабильный веб-поиск без API-ключей: перебираем бэкенды ddgs, затем OSM.

    На серверных IP часть движков ddgs периодически отвечает «No results found»,
    поэтому одного вызова недостаточно — пробуем bing, google, yandex и auto,
    а в крайнем случае — OpenStreetMap Nominatim (реальные места и адреса).
    """
    from ddgs import DDGS

    errors: list[str] = []
    attempts: list[tuple[str, dict]] = [
        ("bing", {"backend": "bing"}),
        ("google", {"backend": "google"}),
        ("yandex", {"backend": "yandex"}),
        ("auto", {}),
    ]
    for label, kwargs in attempts:
        try:
            results = list(DDGS().text(query, max_results=max_results, **kwargs))
            if results:
                return results, label
        except Exception as e:  # noqa: BLE001
            errors.append(f"{label}: {type(e).__name__}: {str(e)[:80]}")

    # Запасной источник: OpenStreetMap Nominatim (без ключа, с обязательным UA).
    try:
        resp = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params={
                "q": query,
                "format": "jsonv2",
                "limit": max_results,
                "accept-language": "ru",
            },
            headers={"User-Agent": "kuda-poedem/1.0 (family weekend planner)"},
            timeout=8,
        )
        if resp.ok:
            items = []
            for p in (resp.json() or [])[:max_results]:
                display = p.get("display_name") or p.get("name") or ""
                osm_type = p.get("osm_type", "node")
                osm_id = p.get("osm_id", "")
                items.append(
                    {
                        "title": display.split(",")[0] or display,
                        "body": display,
                        "href": f"https://www.openstreetmap.org/{osm_type}/{osm_id}",
                    }
                )
            if items:
                return items, "openstreetmap"
    except Exception as e:  # noqa: BLE001
        errors.append(f"openstreetmap: {type(e).__name__}: {str(e)[:80]}")

    raise RuntimeError("; ".join(errors) or "нет результатов")


@tool
def city_web_search(query: str) -> str:
    """Поиск реальных мест и мероприятий в интернете (DuckDuckGo/Google/Bing). Вызывать,
    когда нужны конкретные адреса, сайты и расписание в городе пользователя,
    а не идеи из базы знаний."""
    if not isinstance(query, str) or not query.strip() or len(query) > 300:
        return _invalid_args(
            "city_web_search", {"query": str(query)[:100]}, "query должен быть непустой строкой до 300 символов"
        )
    query = query.strip()
    try:
        results, source = _search_web(query)
    except Exception as e:  # noqa: BLE001 — сеть/таймаут поиска не должны ронять ход агента
        print(f"[тул] city_web_search недоступен: {type(e).__name__}: {e}")
        _log("city_web_search", {"query": query}, f"поиск недоступен: {type(e).__name__}")
        return (
            f"Веб-поиск сейчас недоступен ({type(e).__name__}). "
            "Ответь по базе знаний и честно предупреди, что адреса/сайты не проверены."
        )
    if not results:
        _log("city_web_search", {"query": query}, "ничего не найдено")
        return "Поиск не дал результатов."
    print(f"[тул] city_web_search: источник {source}, результатов {len(results)}")

    text = "\n---\n".join(
        f"{r.get('title', '')}\n{r.get('body', '')}\n{r.get('href', '')}"
        for r in results
    )
    _log("city_web_search", {"query": query}, text[:2000])
    return "Результаты веб-поиска:\n" + text


@tool
def budget_calculator(
    adults: int,
    children: int,
    price_adult: int,
    price_child: int,
    budget: int | None = None,
) -> str:
    """Считает стоимость идеи для всей семьи: взрослых × цена взрослого +
    детей × цена ребёнка. Если передан budget — сравнивает и говорит,
    влезает ли. Использовать для любых вопросов про стоимость."""
    bad = None
    if not (1 <= adults <= 10):
        bad = "adults должен быть от 1 до 10"
    elif not (0 <= children <= 10):
        bad = "children должен быть от 0 до 10"
    elif not (0 <= price_adult <= 1_000_000):
        bad = "price_adult должен быть от 0 до 1 000 000"
    elif not (0 <= price_child <= 1_000_000):
        bad = "price_child должен быть от 0 до 1 000 000"
    elif budget is not None and not (0 <= budget <= 100_000_000):
        bad = "budget должен быть от 0 до 100 000 000"
    if bad:
        return _invalid_args(
            "budget_calculator",
            {
                "adults": adults,
                "children": children,
                "price_adult": price_adult,
                "price_child": price_child,
                "budget": budget,
            },
            bad,
        )
    total = adults * price_adult + children * price_child
    lines = [
        f"{adults} × {price_adult} ₽ (взрослые) + {children} × {price_child} ₽ (дети) = {total} ₽"
    ]
    if budget is not None:
        diff = budget - total
        if diff >= 0:
            lines.append(f"Вписывается в бюджет {budget} ₽ с запасом {diff} ₽.")
        else:
            lines.append(f"Превышает бюджет {budget} ₽ на {-diff} ₽.")
    text = "\n".join(lines)
    _log(
        "budget_calculator",
        {"adults": adults, "children": children, "price_adult": price_adult, "price_child": price_child, "budget": budget},
        text,
    )
    return text


TOOLS = [
    extract_family_profile,
    weekend_ideas_search,
    weather_forecast,
    city_web_search,
    budget_calculator,
]
