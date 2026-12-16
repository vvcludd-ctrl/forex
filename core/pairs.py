from __future__ import annotations

# Pair universe: symbol -> (display, category)
# Categories: major, minor, exotic, metal, index
PAIRS: dict[str, dict[str, str]] = {
    # ---- Majors ----
    "EURUSD": {"name": "EUR/USD", "cat": "major"},
    "GBPUSD": {"name": "GBP/USD", "cat": "major"},
    "USDJPY": {"name": "USD/JPY", "cat": "major"},
    "USDCHF": {"name": "USD/CHF", "cat": "major"},
    "AUDUSD": {"name": "AUD/USD", "cat": "major"},
    "USDCAD": {"name": "USD/CAD", "cat": "major"},
    "NZDUSD": {"name": "NZD/USD", "cat": "major"},
    # ---- Minors (EUR crosses) ----
    "EURGBP": {"name": "EUR/GBP", "cat": "minor"},
    "EURJPY": {"name": "EUR/JPY", "cat": "minor"},
    "EURCHF": {"name": "EUR/CHF", "cat": "minor"},
    "EURAUD": {"name": "EUR/AUD", "cat": "minor"},
    "EURCAD": {"name": "EUR/CAD", "cat": "minor"},
    "EURNZD": {"name": "EUR/NZD", "cat": "minor"},
    # ---- Minors (GBP crosses) ----
    "GBPJPY": {"name": "GBP/JPY", "cat": "minor"},
    "GBPCHF": {"name": "GBP/CHF", "cat": "minor"},
    "GBPAUD": {"name": "GBP/AUD", "cat": "minor"},
    "GBPCAD": {"name": "GBP/CAD", "cat": "minor"},
    "GBPNZD": {"name": "GBP/NZD", "cat": "minor"},
    # ---- Minors (other) ----
    "AUDJPY": {"name": "AUD/JPY", "cat": "minor"},
    "AUDCHF": {"name": "AUD/CHF", "cat": "minor"},
    "AUDCAD": {"name": "AUD/CAD", "cat": "minor"},
    "AUDNZD": {"name": "AUD/NZD", "cat": "minor"},
    "CADJPY": {"name": "CAD/JPY", "cat": "minor"},
    "CADCHF": {"name": "CAD/CHF", "cat": "minor"},
    "CHFJPY": {"name": "CHF/JPY", "cat": "minor"},
    "NZDJPY": {"name": "NZD/JPY", "cat": "minor"},
    "NZDCAD": {"name": "NZD/CAD", "cat": "minor"},
    "NZDCHF": {"name": "NZD/CHF", "cat": "minor"},
    # ---- Exotics ----
    "USDTRY": {"name": "USD/TRY", "cat": "exotic"},
    "USDZAR": {"name": "USD/ZAR", "cat": "exotic"},
    "USDMXN": {"name": "USD/MXN", "cat": "exotic"},
    "USDSEK": {"name": "USD/SEK", "cat": "exotic"},
    "USDNOK": {"name": "USD/NOK", "cat": "exotic"},
    "USDSGD": {"name": "USD/SGD", "cat": "exotic"},
    "USDHKD": {"name": "USD/HKD", "cat": "exotic"},
    "USDPLN": {"name": "USD/PLN", "cat": "exotic"},
    "USDCNH": {"name": "USD/CNH", "cat": "exotic"},
    # ---- Metals ----
    "XAUUSD": {"name": "XAU/USD (Gold)", "cat": "metal"},
    "XAGUSD": {"name": "XAG/USD (Silver)", "cat": "metal"},
    "XPTUSD": {"name": "XPT/USD (Platinum)", "cat": "metal"},
    # ---- Indices ----
    "US30": {"name": "US30 (Dow)", "cat": "index"},
    "NAS100": {"name": "NAS100 (Nasdaq)", "cat": "index"},
    "SPX500": {"name": "SPX500 (S&P)", "cat": "index"},
    "GER40": {"name": "GER40 (DAX)", "cat": "index"},
    "UK100": {"name": "UK100 (FTSE)", "cat": "index"},
    "JP225": {"name": "JP225 (Nikkei)", "cat": "index"},
    "HK50": {"name": "HK50 (Hang Seng)", "cat": "index"},
    "FRA40": {"name": "FRA40 (CAC)", "cat": "index"},
    "AUS200": {"name": "AUS200 (ASX)", "cat": "index"},
    "EU50": {"name": "EU50 (Euro Stoxx)", "cat": "index"},
}

CATEGORY_LABELS = {
    "major": {"id": "Major", "en": "Majors"},
    "minor": {"id": "Minor", "en": "Minors"},
    "exotic": {"id": "Eksotik", "en": "Exotics"},
    "metal": {"id": "Logam", "en": "Metals"},
    "index": {"id": "Indeks", "en": "Indices"},
}

TIMEFRAMES = ["M15", "H1", "H4", "D1", "W1"]

# Twelve Data interval mapping
TD_INTERVAL = {"M15": "15min", "H1": "1h", "H4": "4h", "D1": "1day", "W1": "1week"}
# Yahoo interval / range mapping
YF_INTERVAL = {"M15": "15m", "H1": "60m", "H4": "60m", "D1": "1d", "W1": "1wk"}
YF_RANGE = {"M15": "5d", "H1": "1mo", "H4": "3mo", "D1": "1y", "W1": "5y"}

# Yahoo ticker mapping
YF_TICKER = {
    "XAUUSD": "GC=F",
    "XAGUSD": "SI=F",
    "XPTUSD": "PL=F",
    "US30": "^DJI",
    "NAS100": "^NDX",
    "SPX500": "^GSPC",
    "GER40": "^GDAXI",
    "UK100": "^FTSE",
    "JP225": "^N225",
    "HK50": "^HSI",
    "FRA40": "^FCHI",
    "AUS200": "^AXJO",
    "EU50": "^STOXX50E",
}

for _sym in PAIRS:
    if _sym not in YF_TICKER:
        YF_TICKER[_sym] = _sym[:3] + _sym[3:] + "=X"

# Internal macro proxies (Yahoo tickers, not shown in UI)
YF_TICKER["DXY"] = "DX-Y.NYB"


def display(symbol: str) -> str:
    return PAIRS.get(symbol, {}).get("name", symbol)


def pairs_by_cat(cat: str) -> list[str]:
    return [s for s, m in PAIRS.items() if m["cat"] == cat]


def pip_size(symbol: str) -> float:
    if symbol in PAIRS and PAIRS[symbol]["cat"] in ("index", "metal"):
        return 0.01 if symbol.startswith("X") else 1.0
    if symbol.endswith("JPY"):
        return 0.01
    return 0.0001


def quote_currency(symbol: str) -> str:
    if symbol in ("US30", "NAS100", "SPX500", "GER40", "UK100", "JP225", "HK50", "FRA40", "AUS200", "EU50"):
        return "USD"
    return symbol[-3:]
