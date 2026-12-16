from __future__ import annotations

import asyncio
import logging

from analysis import technical
from core.pairs import PAIRS, pairs_by_cat, quote_currency
from services.prices import get_quote, get_series

log = logging.getLogger("tasks")

SCAN_POOL = (
    pairs_by_cat("major") + pairs_by_cat("metal") +
    ["EURJPY", "GBPJPY", "AUDJPY", "EURAUD", "EURNZD", "GBPAUD", "AUDCAD",
     "GBPCHF", "CADJPY", "CHFJPY", "NZDJPY"]
)

_scan_cache: dict = {"ts": 0.0, "data": []}


async def _quick_analyze(symbol: str) -> dict | None:
    try:
        series = await asyncio.gather(
            get_series(symbol, "H4"), get_series(symbol, "D1"), return_exceptions=True
        )
        analyses = {}
        for tf, s in zip(("H4", "D1"), series):
            if s and not isinstance(s, Exception) and s.candles:
                analyses[tf] = technical.analyze_series(s)
        if not analyses:
            return None
        bias, agreement, _ = technical.aggregate(analyses)
        direction = "bullish" if bias > 0.12 else "bearish" if bias < -0.12 else "neutral"
        confidence = max(0.0, min(100.0, abs(bias) * 45 + agreement * 25 + 20))
        return {"symbol": symbol, "direction": direction, "confidence": confidence, "bias": bias}
    except Exception:
        return None


async def scan_all(top_n: int = 8, force: bool = False) -> list[dict]:
    import time

    if not force and time.monotonic() - _scan_cache["ts"] < 180 and _scan_cache["data"]:
        return _scan_cache["data"]
    sem = asyncio.Semaphore(4)

    async def one(sym):
        async with sem:
            return await _quick_analyze(sym)

    results = await asyncio.gather(*[one(s) for s in SCAN_POOL], return_exceptions=True)
    rows = [r for r in results if isinstance(r, dict)]
    _scan_cache["ts"] = time.monotonic()
    _scan_cache["data"] = rows
    return rows


STRENGTH_PAIRS = [
    "EURUSD", "GBPUSD", "USDJPY", "USDCHF", "AUDUSD", "USDCAD", "NZDUSD",
    "EURGBP", "EURJPY", "GBPJPY", "AUDJPY", "CADJPY", "CHFJPY",
]


async def currency_strength() -> dict[str, float]:
    scores: dict[str, list[float]] = {}
    series = await asyncio.gather(
        *[get_series(p, "H4") for p in STRENGTH_PAIRS], return_exceptions=True
    )
    for sym, s in zip(STRENGTH_PAIRS, series):
        if not s or isinstance(s, Exception) or not s.candles:
            continue
        a = technical.analyze_series(s)
        base, quote = sym[:3], quote_currency(sym)
        scores.setdefault(base, []).append(a.bias)
        scores.setdefault(quote, []).append(-a.bias)
    out = {}
    for ccy, vals in scores.items():
        out[ccy] = sum(vals) / len(vals)
    return out


async def check_alerts(bot) -> None:
    from core import db

    active = db.alerts_all_active()
    if not active:
        return
    quotes: dict = {}
    for a in active:
        sym = a["pair"]
        if sym not in quotes:
            quotes[sym] = await get_quote(sym)
        q = quotes[sym]
        if not q:
            continue
        hit = (a["direction"] == "above" and q.price >= a["target"]) or (
            a["direction"] == "below" and q.price <= a["target"]
        )
        if hit:
            try:
                await bot.send_message(
                    a["user_id"],
                    f"🔔 <b>Alert terpicu!</b>\n{a['pair']} sekarang {q.price:.5f} "
                    f"({'≥' if a['direction'] == 'above' else '≤'} {a['target']})",
                )
            except Exception:
                pass
            db.alert_mark_triggered(a["id"])


async def record_scan_signals(top_n: int = 6) -> None:
    """Persist high-confidence scanner signals so we can measure real accuracy later."""
    from core import db

    rows = await scan_all(force=True)
    ranked = sorted(
        [r for r in rows if r["direction"] != "neutral" and r["confidence"] >= 65],
        key=lambda r: r["confidence"],
        reverse=True,
    )[:top_n]
    for r in ranked:
        q = await get_quote(r["symbol"])
        if not q:
            continue
        s = await get_series(r["symbol"], "D1")
        atr_v = 0.0
        if s and s.candles:
            o, h, l, c, v = s.arrays()
            from analysis.indicators import atr as atr_fn
            atr_v = atr_fn(h, l, c)
        if atr_v == 0:
            atr_v = q.price * 0.01
        if r["direction"] == "bullish":
            stop, take = q.price - atr_v * 1.5, q.price + atr_v * 3.0
        else:
            stop, take = q.price + atr_v * 1.5, q.price - atr_v * 3.0
        db.signal_record(r["symbol"], r["direction"], r["confidence"], q.price, stop, take,
                         tf="D1", eval_hours=24)


async def evaluate_signals() -> None:
    """Score matured signals against real price movement (honest track record)."""
    from core import db

    due = db.signals_due()
    for sig in due:
        q = await get_quote(sig["symbol"])
        if not q:
            continue
        entry = sig["entry"]
        move = (q.price - entry) / entry * 100 if entry else 0.0
        if sig["direction"] == "bearish":
            move = -move
        # win if moved in signal direction by >= 0.15%, loss if against by >= 0.15%
        if move >= 0.15:
            outcome = "win"
        elif move <= -0.15:
            outcome = "loss"
        else:
            outcome = "neutral"
        db.signal_set_outcome(sig["id"], outcome, round(move, 3))
