from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from core.cache import cache
from core.http import fetch_json, fetch_text

log = logging.getLogger("sentiment")

# --- CFTC COT (institutional positioning) -------------------------------
# We use the Traders in Financial Futures report (TFF) via the CFTC's
# public Socrata endpoint. It is keyless and updated weekly (Friday).
COT_URL = "https://publicreporting.cftc.gov/resource/gpe5-46if.json"

_CCY_CODE = {
    "EUR": "099741",
    "GBP": "096742",
    "JPY": "097741",
    "CHF": "092741",
    "AUD": "232741",
    "CAD": "090741",
    "NZD": "112741",
    "MXN": "095741",
}

_CONTRACT_CCY = {
    "EURO FX": "EUR",
    "BRITISH POUND": "GBP",
    "JAPANESE YEN": "JPY",
    "SWISS FRANC": "CHF",
    "AUSTRALIAN DOLLAR": "AUD",
    "CANADIAN DOLLAR": "CAD",
    "NEW ZEALAND DOLLAR": "NZD",
    "MEXICAN PESO": "MXN",
}


@dataclass
class CotPosition:
    currency: str
    long: float
    short: float
    net: float
    net_pct: float
    date: str


async def get_cot() -> dict[str, CotPosition]:
    async def factory():
        meta = await fetch_json(
            COT_URL,
            params={"$select": "report_date_as_yyyy_mm_dd", "$order": "report_date_as_yyyy_mm_dd DESC", "$limit": 1},
            retries=1,
        )
        if not meta:
            return {}
        latest = meta[0]["report_date_as_yyyy_mm_dd"]
        data = await fetch_json(
            COT_URL,
            params={
                "$where": f"report_date_as_yyyy_mm_dd='{latest}'",
                "$select": (
                    "market_and_exchange_names,"
                    "asset_mgr_positions_long,asset_mgr_positions_short,"
                    "lev_money_positions_long,lev_money_positions_short"
                ),
                "$limit": 300,
            },
            retries=1,
        )
        if not data:
            return {}
        out: dict[str, CotPosition] = {}
        for row in data:
            name = (row.get("market_and_exchange_names") or "").upper()
            if "XRATE" in name:
                continue
            ccy = None
            for k, v in _CONTRACT_CCY.items():
                if name.startswith(k):
                    ccy = v
                    break
            if not ccy or ccy in out:
                continue
            try:
                am_long = float(row.get("asset_mgr_positions_long") or 0)
                am_short = float(row.get("asset_mgr_positions_short") or 0)
                lev_long = float(row.get("lev_money_positions_long") or 0)
                lev_short = float(row.get("lev_money_positions_short") or 0)
                long_total = am_long + lev_long
                short_total = am_short + lev_short
                net = long_total - short_total
                net_pct = net / (long_total + short_total) * 100 if (long_total + short_total) else 0.0
                out[ccy] = CotPosition(
                    ccy, long_total, short_total, net, net_pct, str(latest)[:10]
                )
            except (TypeError, ValueError):
                continue
        return out

    return await cache.get_or_set("cot:all", 3600, factory) or {}


# --- Retail sentiment (contrarian) --------------------------------------
# Myfxbook community outlook page is keyless and shows % long/short for
# the major pairs. We parse it with a conservative regex and fall back
# to an empty map if the layout changes.

MYFXBOOK_URL = "https://www.myfxbook.com/community/outlook"


@dataclass
class RetailSentiment:
    symbol: str
    long_pct: float
    short_pct: float


async def get_retail_sentiment() -> dict[str, RetailSentiment]:
    async def factory():
        html = await fetch_text(MYFXBOOK_URL, retries=1)
        if not html:
            return {}
        out: dict[str, RetailSentiment] = {}
        # Row pattern is brittle; match "EURUSD ... 50% ... 50%" wrappers
        for sym in ("EURUSD", "GBPUSD", "USDJPY", "USDCHF", "AUDUSD", "USDCAD", "NZDUSD"):
            m = re.search(rf"{sym}.{{0,400}}?(\d{{1,3}})%\s*</[^>]+>\s*<[^>]+>\s*(\d{{1,3}})%", html, re.S)
            if m:
                long_pct = float(m.group(1))
                short_pct = float(m.group(2))
                out[sym] = RetailSentiment(sym, long_pct, short_pct)
        return out

    return await cache.get_or_set("retail:all", 1800, factory) or {}


def contrarian_score(retail: RetailSentiment | None) -> float:
    """Return score in [-1, 1]; extreme retail long => bearish (contrarian)."""
    if not retail:
        return 0.0
    net = retail.long_pct - retail.short_pct  # -100..100
    return max(-1.0, min(1.0, -net / 50.0))


# --- Fear & Greed (crypto, used as broad risk-appetite proxy) ------------

async def get_risk_proxy() -> int | None:
    async def factory():
        data = await fetch_json("https://api.alternative.me/fng/?limit=1")
        try:
            return int(data["data"][0]["value"])
        except Exception:
            return None

    return await cache.get_or_set("riskproxy", 1800, factory)
