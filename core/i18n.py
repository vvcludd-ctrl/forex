from __future__ import annotations

STRINGS: dict[str, dict[str, str]] = {
    # ---- generic ----
    "choose_lang": {"id": "Pilih bahasa / Choose language:", "en": "Choose language / Pilih bahasa:"},
    "lang_set": {"id": "Bahasa diatur ke Indonesia.", "en": "Language set to English."},
    "loading": {"id": "Memuat", "en": "Loading"},
    "back": {"id": "⬅️ Kembali", "en": "⬅️ Back"},
    "home": {"id": "🏠 Menu", "en": "🏠 Menu"},
    "cancel": {"id": "✖️ Batal", "en": "✖️ Cancel"},
    "error": {"id": "Terjadi kesalahan. Coba lagi.", "en": "Something went wrong. Try again."},
    "disclaimer": {
        "id": "⚠️ Bukan financial advice. Trading berisiko kehilangan modal.",
        "en": "⚠️ Not financial advice. Trading carries risk of capital loss.",
    },
    # ---- menu ----
    "menu_title": {
        "id": "🏠 <b>REX FOREX SCANNER</b>\n\nPilih menu:",
        "en": "🏠 <b>REX FOREX SCANNER</b>\n\nChoose a menu:",
    },
    "btn_scan": {"id": "🔍 Scan Pair", "en": "🔍 Scan Pair"},
    "btn_scanner": {"id": "📡 Signal Scanner", "en": "📡 Signal Scanner"},
    "btn_strength": {"id": "💪 Currency Strength", "en": "💪 Currency Strength"},
    "btn_calendar": {"id": "📅 Kalender Ekonomi", "en": "📅 Economic Calendar"},
    "btn_news": {"id": "📰 Berita & Sentimen", "en": "📰 News & Sentiment"},
    "btn_tools": {"id": "🧮 Tools", "en": "🧮 Tools"},
    "btn_watchlist": {"id": "⭐ Watchlist", "en": "⭐ Watchlist"},
    "btn_alerts": {"id": "🔔 Price Alert", "en": "🔔 Price Alert"},
    "btn_ai": {"id": "🤖 AI Analyst", "en": "🤖 AI Analyst"},
    "btn_settings": {"id": "⚙️ Pengaturan", "en": "⚙️ Settings"},
    "btn_help": {"id": "ℹ️ Bantuan", "en": "ℹ️ Help"},
    "btn_lang": {"id": "🌐 Bahasa", "en": "🌐 Language"},
    "btn_tf": {"id": "⏱ Timeframe Default", "en": "⏱ Default Timeframe"},
    # ---- scan ----
    "scan_prompt": {
        "id": "🔍 Ketik nama pair (mis. EURUSD, GBPJPY, XAUUSD) atau pilih kategori:",
        "en": "🔍 Type a pair (e.g. EURUSD, GBPJPY, XAUUSD) or pick a category:",
    },
    "scan_not_found": {"id": "Pair tidak dikenali.", "en": "Pair not recognized."},
    "analyzing": {"id": "Menganalisa", "en": "Analyzing"},
    # ---- analysis ----
    "bias": {"id": "Bias", "en": "Bias"},
    "confidence": {"id": "Keyakinan", "en": "Confidence"},
    "entry": {"id": "Entry", "en": "Entry"},
    "sl": {"id": "Stop Loss", "en": "Stop Loss"},
    "tp": {"id": "Take Profit", "en": "Take Profit"},
    "pillar_scores": {"id": "Skor per Pilar", "en": "Pillar Scores"},
    "risk_flags": {"id": "Risk Flags", "en": "Risk Flags"},
    "ai_verdict": {"id": "Verdict AI", "en": "AI Verdict"},
    "bullish": {"id": "Bullish", "en": "Bullish"},
    "bearish": {"id": "Bearish", "en": "Bearish"},
    "neutral": {"id": "Netral", "en": "Neutral"},
    "p_deep": {"id": "🧠 Analisa Mendalam", "en": "🧠 Deep Analysis"},
    "p_refresh": {"id": "🔄 Refresh", "en": "🔄 Refresh"},
    "p_chart": {"id": "📈 Chart", "en": "📈 Chart"},
    "p_watch": {"id": "⭐ Watchlist", "en": "⭐ Watchlist"},
    "p_alert": {"id": "🔔 Alert", "en": "🔔 Alert"},
    "no_ai": {"id": "(AI belum dikonfigurasi)", "en": "(AI not configured)"},
}


def t(key: str, lang: str = "id") -> str:
    entry = STRINGS.get(key)
    if not entry:
        return key
    return entry.get(lang) or entry.get("en") or key
