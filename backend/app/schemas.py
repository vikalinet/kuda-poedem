"""Pydantic-схемы состояния и тулов агента."""
from __future__ import annotations

from pydantic import BaseModel, Field


class Child(BaseModel):
    name: str = Field(min_length=1, max_length=60, description="Имя ребёнка")
    age: int = Field(ge=0, le=17, description="Возраст")
    interests: list[str] = Field(default_factory=list, max_length=20, description="Интересы")


class FamilyProfile(BaseModel):
    city: str | None = Field(default=None, max_length=100, description="Город семьи")
    adults: int = Field(default=1, ge=1, le=10, description="Сколько взрослых")
    children: list[Child] = Field(default_factory=list, max_length=10, description="Дети")
    budget: int | None = Field(
        default=None, ge=0, le=10_000_000, description="Бюджет выходных на семью, руб."
    )


class ForecastDay(BaseModel):
    date: str
    weekday: str
    temp_max: float
    temp_min: float
    precipitation_mm: float
    wind_kmh: float
    summary: str


class ActivityIdea(BaseModel):
    id: int
    title: str
    category_label: str
    score: float
    age_min: int
    age_max: int
    weather: str
    price_child: int
    price_adult: int
    duration_hours: int
    description: str
