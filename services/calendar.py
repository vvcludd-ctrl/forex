from __future__ import annotations

import logging
from dataclasses import dataclass

from core.cache import cache
from core.http import fetch_json

log = logging.getLogger("calendar")

HIGH_IMPACT = {"High"}
_CCY_ALIASES = {"USD", "EUR", "GBP", "JPY", "CHF", "AUD", "CAD", "NZD", "CNY", "TRY", "ZAR", "MXN", "SEK", "NOK", "SGD", "HKD", "PLN"}


@dataclass
class EconEvent:
    title: str
    country: str
    date: str
    time: str
    impact: str
    forecast: str
    previous: str
    actual: str


async def get_calendar() -> list[EconEvent]:
    async def factory():
        events: list[EconEvent] = []
        for week in ("thisweek",):
            data = await fetch_json(
                f"https://nfs.faireconomy.media/ff_calendar_{week}.json",
                params={"t": str(int(__import__("time").time()))},
            )
            if not data:
                continue
            for row in data:
                try:
                    events.append(
                        EconEvent(
                            title=row.get("title", ""),
                            country=row.get("country", ""),
                            date=row.get("date", ""),
                            time=row.get("time", ""),
                            impact=row.get("impact", ""),
                            forecast=str(row.get("forecast", "") or ""),
                            previous=str(row.get("previous", "") or ""),
                            actual=str(row.get("actual", "") or ""),
                        )
                    )
                except Exception:
                    continue
        return events

    return await cache.get_or_set("calendar:all", 900, factory) or []


def events_for_currencies(events: list[EconEvent], currencies: set[str], high_only: bool = True) -> list[EconEvent]:
    out = [e for e in events if e.country.upper() in currencies]
    if high_only:
        out = [e for e in out if e.impact in HIGH_IMPACT]
    return out


def upcoming_high_impact(events: list[EconEvent], within_hours: int = 24) -> list[EconEvent]:
    import datetime as dt

    now = dt.datetime.now(dt.timezone.utc)
    soon = []
    for e in events:
        if e.impact not in HIGH_IMPACT:
            continue
        parsed = _parse_dt(e.date, e.time)
        if parsed and 0 <= (parsed - now).total_seconds() <= within_hours * 3600:
            soon.append(e)
    return soon


def _to_number(s: str) -> float | None:
    if not s:
        return None
    raw = s.strip().replace("%", "").replace(",", "")
    mult = 1.0
    if raw.endswith("K"):
        mult, raw = 1e3, raw[:-1]
    elif raw.endswith("M"):
        mult, raw = 1e6, raw[:-1]
    elif raw.endswith("B"):
        mult, raw = 1e9, raw[:-1]
    try:
        return float(raw) * mult
    except ValueError:
        return None


async def recent_surprises(base: str, quote: str, within_hours: int = 12) -> float | None:
    """Signed average economic surprise (actual vs forecast) for base/quote.

    Positive means data came in stronger than forecast -> currency bullish.
    Returns None if no released events with numeric data in the window.
    """
    import datetime as dt

    events = await get_calendar()
    now = dt.datetime.now(dt.timezone.utc)
    scores: list[float] = []
    for e in events:
        if e.impact not in HIGH_IMPACT:
            continue
        if e.country.upper() not in {base.upper(), quote.upper()}:
            continue
        if not e.actual or not e.forecast:
            continue
        ts = _parse_dt(e.date, e.time)
        if not ts:
            continue
        delta_h = (now - ts).total_seconds() / 3600
        if not (0 <= delta_h <= within_hours):
            continue
        a, f = _to_number(e.actual), _to_number(e.forecast)
        if a is None or f is None:
            continue
        denom = abs(f) if abs(f) > 1e-9 else 1.0
        z = max(-3.0, min(3.0, (a - f) / denom))
        # currency perspective: base strength adds, quote strength subtracts
        sign = 1.0 if e.country.upper() == base.upper() else -1.0
        scores.append(z * sign)
    if not scores:
        return None
    return sum(scores) / len(scores)


def _parse_dt(date: str, time_str: str):
    import datetime as dt

    try:
        base = date.strip()
        for fmt in ("%Y-%m-%d", "%m-%d-%Y", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S"):
            try:
                d = dt.datetime.strptime(base, fmt)
                break
            except ValueError:
                continue
        else:
            return None
        if d.tzinfo is None:
            d = d.replace(tzinfo=dt.timezone.utc)
        tm = (time_str or "").strip().lower()
        if tm and ":" in tm and not tm.startswith("all"):
            try:
                tpart = dt.datetime.strptime(tm.replace("am", "AM").replace("pm", "PM"), "%I:%M%p").time()
            except ValueError:
                try:
                    tpart = dt.datetime.strptime(tm, "%H:%M").time()
                except ValueError:
                    tpart = dt.time(0, 0)
            d = d.replace(hour=tpart.hour, minute=tpart.minute)
        return d
    except Exception:
        return None
