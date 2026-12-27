"""City-centre forecasts only. Never send user data or precise coordinates."""

from math import isfinite
from time import monotonic

import httpx

from app.commerce import CENTRES

_cache = {}


async def conditions(city):
    now = monotonic()
    if city in _cache and _cache[city][0] > now:
        return _cache[city][1]
    lat, lon = CENTRES[city]
    try:
        async with httpx.AsyncClient(timeout=4) as client:
            res = await client.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude": lat,
                    "longitude": lon,
                    "current": "temperature_2m,precipitation",
                },
            )
            res.raise_for_status()
            current = res.json()["current"]
            temp, rain = (
                float(current["temperature_2m"]),
                float(current["precipitation"]),
            )
            if not isfinite(temp) or not isfinite(rain):
                raise ValueError
            if rain > 0 or temp < 20:
                mood, keywords = (
                    ("Rainy" if rain > 0 else "Cool"),
                    (
                        "sambar",
                        "dal",
                        "vada",
                        "pav bhaji",
                        "khichdi",
                        "biryani",
                        "paratha",
                        "curry",
                    ),
                )
            elif temp >= 30:
                mood, keywords = (
                    "Hot",
                    (
                        "salad",
                        "chaat",
                        "lemon rice",
                        "pani puri",
                        "bhel",
                        "custard",
                        "rasmalai",
                        "idli",
                    ),
                )
            else:
                mood, keywords = "Mild", ("dosa", "rice", "roll", "idli", "chaat")
            value = (f"{mood} in {city} · {temp:.0f}°C (Open-Meteo). ", keywords)
    except (httpx.HTTPError, KeyError, ValueError, TypeError):
        value = ("Weather unavailable. Here’s a top-rated option instead. ", ())
    _cache[city] = (now + (600 if value[1] else 30), value)
    return value
