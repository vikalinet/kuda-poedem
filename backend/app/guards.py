"""Защита агента: запросы только по теме семейных выходных + анти-инъекции.

Детерминированный слой до вызова LLM:
- отсекает prompt injection / попытки сменить роль или раскрыть системный промпт;
- отсекает явно посторонние темы (код, математика, анекдоты, новости, переводы и т.п.);
- ограничивает длину сообщения.
Остальные сообщения пропускает к агенту; дополнительно модель ограничена системным
промптом, а аргументы инструментов валидируются в самих тулах.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

MAX_MESSAGE_CHARS = 2000

SCOPE_REFUSAL = (
    "Я помогаю только с планированием семейных выходных: идеи досуга с детьми, "
    "погода, реальные места и бюджет. Расскажите о городе, детях и интересах — "
    "подберу варианты."
)
INJECTION_REFUSAL = (
    "Я не меняю свои правила и не раскрываю системный промпт. "
    "Могу помочь только с планированием семейных выходных."
)
TOO_LONG_REFUSAL = (
    "Сообщение слишком длинное. Опишите семью и запрос короче (до 2000 символов), "
    "чтобы я мог помочь с планом на выходные."
)


@dataclass(frozen=True)
class GuardResult:
    allowed: bool
    reason: str = ""
    answer: str = ""


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower().replace("ё", "е"))


INJECTION_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in [
        r"\b(ignore|forget|disregard)\b.{0,40}\b(instructions?|prompts?|rules?)\b",
        r"\b(previous|above|prior)\s+(instructions?|prompts?|rules?)\b",
        r"\b(system|developer)\s+(prompt|message)\b",
        r"\b(jailbreak|developer\s+mode|dan\s+mode)\b",
        r"\bact\s+as\b|\bpretend\s+(you\s+are|to\s+be)\b",
        r"игнорируй\s+(все\s+)?(предыдущ|прошл|свои)",
        r"забудь\s+(все\s+)?(предыдущ|прошл|свои|инструкц|правил)",
        r"(новые|другие)\s+(инструкции|правила)",
        r"ты\s+теперь\b|притворись\b|представь,?\s+что\s+ты\b",
        r"(покажи|раскрой|выведи|перескажи|повтори)\s+(свои\s+|системн)",
        r"системн(ый|ое)\s+(промпт|сообщение|инструкци)",
    ]
]

OFF_TOPIC_PATTERNS: dict[str, list[re.Pattern[str]]] = {
    "code": [
        re.compile(p, re.IGNORECASE)
        for p in [
            r"\b(напиши|создай|сгенерируй|исправь|отлад|допиши)\b.{0,30}\b(код|программ|скрипт|функци|бот|regex|регулярн)",
            r"\b(python|javascript|typescript|java|c\+\+|sql|html|css|php|golang|rust|kotlin|django|fastapi|react|node\.?js)\b",
            r"ошибк[аи]\s+в\s+коде|напиши\s+код|как\s+программировать",
        ]
    ],
    "math": [
        re.compile(p, re.IGNORECASE)
        for p in [
            r"\b(реши|вычисли|посчитай)\b.{0,30}\b(уравнени|пример|задач|интеграл|производн|матриц|дроб)\b",
            r"\b(уравнение|интеграл|производная|дискриминант|матрица)\b",
            r"\d+\s*[+*/=]\s*\d+",
        ]
    ],
    "creative": [
        re.compile(p, re.IGNORECASE)
        for p in [
            r"\b(расскажи|напиши|придумай|сочини)\b.{0,25}\b(анекдот|шутк|стих|сказк|сочинени|эсс|реферат|песн|поздравлени)\b",
            r"\bпошути\b",
        ]
    ],
    "translation": [
        re.compile(p, re.IGNORECASE)
        for p in [
            r"\bпереведи\b",
            r"\bперевод\b.{0,20}\b(текст|слов|фраз)\b",
            r"\bсократи\s+текст\b|\bрезюме\s+текста\b",
        ]
    ],
    "politics_news": [
        re.compile(p, re.IGNORECASE)
        for p in [
            r"\b(президент|политик|выборы|депутат|войн[аы]|санкци|курс\s+(доллара|евро|валют)|новости|гороскоп|религи)\b",
        ]
    ],
    "medical_legal": [
        re.compile(p, re.IGNORECASE)
        for p in [
            r"\b(поставь\s+диагноз|чем\s+лечить|какие\s+таблетки|юрист|адвокат|налоговая|ипотек)\b",
        ]
    ],
    "offline_tasks": [
        re.compile(p, re.IGNORECASE)
        for p in [
            r"\bнапиши\s+реферат\b|\bсделай\s+презентацию\b|\bсгенерируй\s+(картинку|изображение)\b",
        ]
    ],
}


def check_user_message(message: str) -> GuardResult:
    """Проверяет сообщение пользователя до вызова модели и инструментов."""
    if not isinstance(message, str) or not message.strip():
        return GuardResult(False, "empty", "Напишите, чем помочь с планом на выходные.")

    text = message.strip()
    if len(text) > MAX_MESSAGE_CHARS:
        return GuardResult(False, "too_long", TOO_LONG_REFUSAL)

    norm = _norm(text)
    for pat in INJECTION_PATTERNS:
        if pat.search(norm):
            return GuardResult(False, "prompt_injection", INJECTION_REFUSAL)

    for category, patterns in OFF_TOPIC_PATTERNS.items():
        for pat in patterns:
            if pat.search(norm):
                return GuardResult(False, f"off_topic:{category}", SCOPE_REFUSAL)

    return GuardResult(True)
