"""Meal-time preferences only rank dishes already cleared by commerce policy."""

import re
from datetime import datetime, timedelta, timezone
from typing import Literal

Period = Literal["breakfast", "lunch", "snacks", "dinner", "late night"]
IST = timezone(timedelta(hours=5, minutes=30), "IST")
PERIODS: tuple[tuple[int, Period], ...] = (
    (6, "late night"),
    (11, "breakfast"),
    (16, "lunch"),
    (19, "snacks"),
    (23, "dinner"),
    (24, "late night"),
)


def current_period(now: datetime | None = None) -> Period:
    instant = now or datetime.now(IST)
    if instant.tzinfo is None:
        raise ValueError("Meal clock requires a timezone-aware datetime")
    hour = instant.astimezone(IST).hour
    return next(period for end, period in PERIODS if hour < end)


def requested_period(text: str) -> Period | None:
    for period in TERMS:
        if re.search(rf"\b{period}\b", text, re.IGNORECASE):
            return period
    if re.search(r"\b(?:right now|now|at this time)\b", text, re.IGNORECASE):
        return current_period()
    return None


TERMS: dict[Period, tuple[str, ...]] = {
    "breakfast": (
        "idli",
        "dosa",
        "upma",
        "poha",
        "uttapam",
        "paratha",
        "sambar",
        "vada",
    ),
    "lunch": ("thali", "rice", "biryani", "khichdi", "rajma", "chole", "bowl", "dal"),
    "snacks": (
        "chaat",
        "puri",
        "samosa",
        "vada pav",
        "bhel",
        "tikki",
        "roll",
        "bhaji",
        "pakora",
    ),
    "dinner": (
        "curry",
        "paneer",
        "masala",
        "kadai",
        "dal",
        "biryani",
        "roti",
        "naan",
        "kofta",
    ),
    "late night": (
        "noodles",
        "roll",
        "soup",
        "sandwich",
        "wrap",
        "fried rice",
        "dosa",
        "momos",
    ),
}


def meal_rank(dish, period: Period):
    name = dish.name.casefold()
    relevant = any(term in name for term in TERMS[period])
    # A ten-minute wait costs half a rating point at night, a quarter otherwise.
    score = dish.rating - dish.eta_minutes / (20 if period == "late night" else 40)
    return (not relevant, -score, dish.price, dish.id)
