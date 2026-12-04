"""Forecast screen: daily Open-Meteo forecast (data/forecast_16d.csv), hourly curve and a rule-based 'AI Overview'.

The CSV has daily values; the hourly curve is a standard diurnal interpolation between Tmin (06:00) and Tmax (15:00).
"""
import math
from datetime import date, timedelta
from functools import lru_cache

import pandas as pd

from app.config import DATA_DIR, HEATWAVE_CAPACITY_FACTOR

HOURS = [6, 8, 10, 12, 14, 16, 18, 20]


@lru_cache(maxsize=1)
def _forecast() -> pd.DataFrame:
    df = pd.read_csv(DATA_DIR / "forecast_16d.csv", parse_dates=["time"])
    df["date"] = df["time"].dt.date
    return df


def sites() -> list[str]:
    return sorted(_forecast()["site"].unique())


def _hourly(tmin: float, tmax: float, h: int) -> float:
    if h <= 6:
        return tmin
    if h <= 15:
        return tmin + (tmax - tmin) * (1 - math.cos(math.pi * (h - 6) / 9)) / 2
    return tmax - (tmax - tmin) * 0.6 * (h - 15) / 9


def condition(row) -> tuple[str, bool, str]:
    rain, hum, tmax = row.precipitation_sum, row.relative_humidity_2m_mean, row.temperature_2m_max
    if tmax >= 40:
        return "Heatwave", False, f"Heat stress: reception capacity planned at {int(HEATWAVE_CAPACITY_FACTOR * 100)}%"
    if rain >= 5:
        return "Rainy", False, "Wet fields: picking and transport slowed"
    if rain >= 1:
        return "Showers", True, "Light showers: pick in dry hours"
    if hum >= 85:
        return "Humid", True, "High humidity: watch for soft fruit"
    return ("Sunny" if row.shortwave_radiation_sum >= 10 else "Cloudy"), True, "Dry conditions: ideal tomato picking"


def forecast(site: str, start: date, pending_t: float = 0) -> dict:
    df = _forecast()
    df = df[df["site"] == site].sort_values("date")
    if df.empty:
        raise KeyError(site)
    days = df[df["date"] >= start].head(8)
    if days.empty:
        days = df.tail(8)
    today = days.iloc[0]
    label, favorable, why = condition(today)
    outlook = []
    for r in days.iloc[1:8].itertuples():
        c, fav, _ = condition(r)
        outlook.append({"date": r.date.isoformat(), "weekday": r.date.strftime("%a"), "condition": c, "favorable": fav,
                        "t_max": r.temperature_2m_max, "t_min": r.temperature_2m_min, "rain_mm": r.precipitation_sum})
    hourly = [{"hour": h, "label": f"{(h - 1) % 12 + 1} {'AM' if h < 12 else 'PM'}",
               "temp_c": round(_hourly(today.temperature_2m_min, today.temperature_2m_max, h))} for h in HOURS]
    return {
        "site": site, "date": today["date"].isoformat(), "source": "Open-Meteo forecast (data/forecast_16d.csv)",
        "today": {"condition": label, "favorable_harvest_window": favorable, "summary": why,
                  "t_max": today.temperature_2m_max, "t_min": today.temperature_2m_min,
                  "humidity_pct": today.relative_humidity_2m_mean, "rain_mm": today.precipitation_sum},
        "hourly": hourly, "outlook": outlook,
        "ai_overview": overview_text(site, days, pending_t),
    }


def overview_text(site: str, days: pd.DataFrame, pending_t: float) -> str:
    good = [r for r in days.itertuples() if condition(r)[1]]
    bad = [r for r in days.itertuples() if not condition(r)[1]]
    peak = days["temperature_2m_max"].max()
    name = site.replace("_", " ")
    if not bad:
        text = f"Clear, workable conditions are expected across the {name} basin all week. "
    else:
        bad_days = ", ".join(r.date.strftime("%a %d") for r in bad[:3])
        text = f"Harvest conditions in the {name} basin are mixed: avoid planning pickups on {bad_days}. "
    text += f"Temperatures peak around {peak:.0f}°C in the early afternoon; schedule pickups before midday to keep fruit firm. "
    if pending_t:
        text += f"{pending_t:.0f} t of declared supply from this basin is still waiting for a delivery slot"
        text += f", with {len(good)} favorable days available to absorb it." if good else "."
    return text


def is_heat_day(site: str, d: date) -> bool:
    df = _forecast()
    r = df[(df["site"] == site) & (df["date"] == d)]
    return bool(len(r) and r.iloc[0].temperature_2m_max >= 40)


def next_days(start: date, n: int) -> list[date]:
    return [start + timedelta(days=k) for k in range(n)]
