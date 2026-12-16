from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass

import numpy as np

from core.cache import cache
from core.config import settings
from core.http import fetch_json
from core.keypool import KeyPool
from core.pairs import TD_INTERVAL, YF_INTERVAL, YF_RANGE, YF_TICKER

log = logging.getLogger("prices")

td_pool = KeyPool(list(settings.twelvedata_keys), settings.twelvedata_rpm_per_key)


@dataclass
class Candle:
    ts: int
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0


@dataclass
class Series:
    symbol: str
    tf: str
    candles: list[Candle]
    source: str
    last: float

    def arrays(self):
        return (
            np.array([c.open for c in self.candles], dtype=float),
            np.array([c.high for c in self.candles], dtype=float),
            np.array([c.low for c in self.candles], dtype=float),
            np.array([c.close for c in self.candles], dtype=float),
            np.array([c.volume for c in self.candles], dtype=float),
        )


def _tf_ttl(tf: str) -> int:
    return {"M15": 120, "H1": 300, "H4": 900, "D1": 1800, "W1": 3600}.get(tf, 300)


async def _fetch_twelvedata(symbol: str, tf: str, size: int = 200) -> Series | None:
    if not td_pool:
        return None
    interval = TD_INTERVAL.get(tf, "1h")
    for _ in range(min(td_pool.size, 3)):
        st = await td_pool.acquire()
        if st is None:
            return None
        data = await fetch_json(
            "https://api.twelvedata.com/time_series",
            params={
                "symbol": symbol,
                "interval": interval,
                "outputsize": size,
                "apikey": st.key,
                "format": "JSON",
                "timezone": "UTC",
            },
        )
        if not data or data.get("status") == "error" or "values" not in data:
            msg = str(data.get("message", "")) if isinstance(data, dict) else ""
            if "limit" in msg.lower() or "credits" in msg.lower() or data is None:
                await td_pool.penalize(st, 90)
            elif "apikey" in msg.lower() or "api key" in msg.lower():
                await td_pool.penalize(st, 600)
            else:
                await td_pool.penalize(st, 30)
            continue
        await td_pool.reward(st)
        candles = []
        for row in reversed(data["values"]):
            try:
                candles.append(
                    Candle(
                        ts=int(time.mktime(time.strptime(row["datetime"][:19], "%Y-%m-%d %H:%M:%S"))),
                        open=float(row["open"]),
                        high=float(row["high"]),
                        low=float(row["low"]),
                        close=float(row["close"]),
                        volume=float(row.get("volume", 0) or 0),
                    )
                )
            except (KeyError, ValueError):
                continue
        if len(candles) < 20:
            return None
        return Series(symbol, tf, candles, "TwelveData", candles[-1].close)
    return None


async def _fetch_yahoo(symbol: str, tf: str) -> Series | None:
    ticker = YF_TICKER.get(symbol, symbol + "=X")
    interval = YF_INTERVAL.get(tf, "60m")
    rng = YF_RANGE.get(tf, "3mo")
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}"
    data = await fetch_json(
        url,
        params={"interval": interval, "range": rng, "includePrePost": "false"},
    )
    if not data:
        return None
    try:
        result = data["chart"]["result"][0]
        ts = result["timestamp"]
        q = result["indicators"]["quote"][0]
    except (KeyError, IndexError, TypeError):
        return None
    candles = []
    for i, t in enumerate(ts):
        o, h, l, c = q["open"][i], q["high"][i], q["low"][i], q["close"][i]
        if None in (o, h, l, c):
            continue
        candles.append(Candle(int(t), float(o), float(h), float(l), float(c), float(q["volume"][i] or 0)))
    if len(candles) < 20:
        return None
    if tf == "H4":
        candles = _resample(candles, 4)
    return Series(symbol, tf, candles, "Yahoo", candles[-1].close)


def _resample(candles: list[Candle], factor: int) -> list[Candle]:
    out: list[Candle] = []
    for i in range(0, len(candles), factor):
        chunk = candles[i : i + factor]
        if not chunk:
            continue
        out.append(
            Candle(
                ts=chunk[0].ts,
                open=chunk[0].open,
                high=max(c.high for c in chunk),
                low=min(c.low for c in chunk),
                close=chunk[-1].close,
                volume=sum(c.volume for c in chunk),
            )
        )
    return out


async def get_series(symbol: str, tf: str, use_cache: bool = True) -> Series | None:
    key = f"series:{symbol}:{tf}"

    async def factory():
        # Try Twelve Data first, then Yahoo. Cross-source consensus happens
        # at the quote level in get_quote().
        td = await _fetch_twelvedata(symbol, tf)
        if td:
            return td
        return await _fetch_yahoo(symbol, tf)

    if not use_cache:
        return await factory()
    return await cache.get_or_set(key, _tf_ttl(tf), factory)


async def get_series_multi(symbol: str, tfs: list[str]) -> dict[str, Series]:
    results = await asyncio.gather(*[get_series(symbol, tf) for tf in tfs], return_exceptions=True)
    return {tf: r for tf, r in zip(tfs, results) if isinstance(r, Series)}


# ---------------- quotes with consensus ----------------

@dataclass
class Quote:
    symbol: str
    price: float
    prev_close: float
    change_pct: float
    high: float
    low: float
    sources: list[float]
    divergence: float  # max relative spread between sources (0..1)


async def _quote_twelvedata(symbol: str) -> float | None:
    if not td_pool:
        return None
    st = await td_pool.acquire()
    if st is None:
        return None
    data = await fetch_json(
        "https://api.twelvedata.com/quote",
        params={"symbol": symbol, "apikey": st.key},
    )
    if not data or data.get("status") == "error":
        await td_pool.penalize(st, 60)
        return None
    try:
        await td_pool.reward(st)
        return float(data["close"])
    except (KeyError, ValueError):
        await td_pool.penalize(st, 30)
        return None


async def _quote_yahoo(symbol: str) -> dict | None:
    ticker = YF_TICKER.get(symbol, symbol + "=X")
    data = await fetch_json(
        f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}",
        params={"interval": "1d", "range": "5d"},
    )
    if not data:
        return None
    try:
        meta = data["chart"]["result"][0]["meta"]
        return {
            "price": float(meta["regularMarketPrice"]),
            "prev": float(meta.get("chartPreviousClose") or meta.get("previousClose") or meta["regularMarketPrice"]),
            "high": float(meta.get("regularMarketDayHigh") or meta["regularMarketPrice"]),
            "low": float(meta.get("regularMarketDayLow") or meta["regularMarketPrice"]),
        }
    except (KeyError, IndexError, TypeError, ValueError):
        return None


async def get_quote(symbol: str) -> Quote | None:
    key = f"quote:{symbol}"

    async def factory():
        td_price, yf = await asyncio.gather(_quote_twelvedata(symbol), _quote_yahoo(symbol))
        prices = [p for p in [td_price, (yf or {}).get("price")] if p]
        if not prices:
            return None
        price = float(np.median(prices))
        divergence = 0.0
        if len(prices) > 1:
            divergence = (max(prices) - min(prices)) / (price or 1)
        prev = (yf or {}).get("prev", price)
        change = ((price - prev) / prev * 100) if prev else 0.0
        high = (yf or {}).get("high", price)
        low = (yf or {}).get("low", price)
        return Quote(symbol, price, prev, change, high, low, prices, divergence)

    return await cache.get_or_set(key, 60, factory)


async def get_quotes(symbols: list[str]) -> dict[str, Quote]:
    sem = asyncio.Semaphore(6)

    async def one(sym):
        async with sem:
            return sym, await get_quote(sym)

    results = await asyncio.gather(*[one(s) for s in symbols], return_exceptions=True)
    return {s: q for r in results if isinstance(r, tuple) for s, q in [r] if isinstance(q, Quote)}


async def dxy_change() -> float | None:
    """US Dollar Index daily % change (Yahoo, internal macro proxy)."""
    data = await fetch_json(
        "https://query1.finance.yahoo.com/v8/finance/chart/DX-Y.NYB",
        params={"interval": "1d", "range": "5d"},
    )
    if not data:
        return None
    try:
        meta = data["chart"]["result"][0]["meta"]
        price = float(meta["regularMarketPrice"])
        prev = float(meta.get("chartPreviousClose") or meta.get("previousClose") or price)
        return (price - prev) / prev * 100 if prev else None
    except (KeyError, IndexError, TypeError, ValueError):
        return None


async def last_closes(symbol: str, tf: str = "H1", n: int = 60) -> list[float]:
    s = await get_series(symbol, tf)
    if not s:
        return []
    return [c.close for c in s.candles[-n:]]
