from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from core.i18n import t
from core.pairs import CATEGORY_LABELS, PAIRS, TIMEFRAMES, display

CB = "rfs"


def main_menu(lang: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=t("btn_scan", lang), callback_data=f"{CB}:scan")
    b.button(text=t("btn_scanner", lang), callback_data=f"{CB}:scanner")
    b.button(text=t("btn_strength", lang), callback_data=f"{CB}:strength")
    b.button(text=t("btn_calendar", lang), callback_data=f"{CB}:calendar")
    b.button(text=t("btn_news", lang), callback_data=f"{CB}:news")
    b.button(text=t("btn_tools", lang), callback_data=f"{CB}:tools")
    b.button(text=t("btn_watchlist", lang), callback_data=f"{CB}:watch")
    b.button(text=t("btn_alerts", lang), callback_data=f"{CB}:alerts")
    b.button(text=t("btn_ai", lang), callback_data=f"{CB}:ai")
    b.button(text="📊 Track Record", callback_data=f"{CB}:track")
    b.button(text=t("btn_settings", lang), callback_data=f"{CB}:settings")
    b.button(text=t("btn_help", lang), callback_data=f"{CB}:help")
    b.adjust(2, 2, 2, 2, 2, 1, 1)
    return b.as_markup()


def back_home(lang: str, back_cb: str = f"{CB}:menu") -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=t("back", lang), callback_data=back_cb)
    b.button(text=t("home", lang), callback_data=f"{CB}:menu")
    b.adjust(2)
    return b.as_markup()


def categories(lang: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for cat, labels in CATEGORY_LABELS.items():
        b.button(text=labels[lang], callback_data=f"{CB}:cat:{cat}:0")
    b.button(text=t("back", lang), callback_data=f"{CB}:menu")
    b.adjust(2, 2, 1, 1)
    return b.as_markup()


def pair_grid(cat: str, page: int, lang: str, prefix: str = "pick") -> InlineKeyboardMarkup:
    symbols = [s for s, m in PAIRS.items() if m["cat"] == cat]
    per_page = 12
    total_pages = max(1, (len(symbols) + per_page - 1) // per_page)
    page = max(0, min(page, total_pages - 1))
    chunk = symbols[page * per_page : (page + 1) * per_page]

    b = InlineKeyboardBuilder()
    for s in chunk:
        b.button(text=display(s), callback_data=f"{CB}:{prefix}:{s}")
    b.adjust(2)
    nav = InlineKeyboardBuilder()
    if page > 0:
        nav.button(text="◀️", callback_data=f"{CB}:cat:{cat}:{page-1}")
    nav.button(text=f"{page+1}/{total_pages}", callback_data=f"{CB}:noop")
    if page < total_pages - 1:
        nav.button(text="▶️", callback_data=f"{CB}:cat:{cat}:{page+1}")
    nav.button(text=t("back", lang), callback_data=f"{CB}:scan")
    nav.button(text=t("home", lang), callback_data=f"{CB}:menu")
    nav.adjust(3, 2)
    b.attach(nav)
    return b.as_markup()


def pair_actions(symbol: str, lang: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=t("p_deep", lang), callback_data=f"{CB}:deep:{symbol}")
    b.button(text=t("p_chart", lang), callback_data=f"{CB}:chart:{symbol}")
    b.button(text=t("p_refresh", lang), callback_data=f"{CB}:pick:{symbol}")
    b.button(text=t("p_watch", lang), callback_data=f"{CB}:watchadd:{symbol}")
    b.button(text=t("p_alert", lang), callback_data=f"{CB}:alertnew:{symbol}")
    b.button(text=t("back", lang), callback_data=f"{CB}:scan")
    b.button(text=t("home", lang), callback_data=f"{CB}:menu")
    b.adjust(2, 2, 1, 2)
    return b.as_markup()


def tf_picker(symbol: str, lang: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for tf in TIMEFRAMES:
        b.button(text=tf, callback_data=f"{CB}:charttf:{symbol}:{tf}")
    b.button(text=t("back", lang), callback_data=f"{CB}:menu")
    b.adjust(5, 1)
    return b.as_markup()


def scanner_menu(lang: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="🔥 Top Confidence", callback_data=f"{CB}:scanlist:top")
    b.button(text="📈 Bullish", callback_data=f"{CB}:scanlist:bull")
    b.button(text="📉 Bearish", callback_data=f"{CB}:scanlist:bear")
    b.button(text="🌍 Semua Pair", callback_data=f"{CB}:scanlist:all")
    b.button(text=t("back", lang), callback_data=f"{CB}:menu")
    b.adjust(2, 2, 1)
    return b.as_markup()


def scan_results(rows: list[dict], lang: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for r in rows[:10]:
        arrow = {"bullish": "🟢", "bearish": "🔴", "neutral": "⚪"}[r["direction"]]
        b.button(text=f"{arrow} {display(r['symbol'])} {r['confidence']:.0f}%",
                 callback_data=f"{CB}:pick:{r['symbol']}")
    b.button(text=t("back", lang), callback_data=f"{CB}:scanner")
    b.button(text=t("home", lang), callback_data=f"{CB}:menu")
    b.adjust(2, 1)
    return b.as_markup()


def watchlist_live_kb(rows: list[dict], lang: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for r in rows:
        arrow = "🟢" if r["change"] >= 0 else "🔴"
        b.button(text=f"{arrow} {display(r['symbol'])} {r['change']:+.2f}%",
                 callback_data=f"{CB}:pick:{r['symbol']}")
    if rows:
        b.button(text="🗑 Hapus", callback_data=f"{CB}:watchrmmenu")
    b.button(text=t("back", lang), callback_data=f"{CB}:menu")
    b.adjust(2, 1)
    return b.as_markup()


def settings_menu(lang: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=t("btn_lang", lang), callback_data=f"{CB}:setlang")
    b.button(text=f"{t('btn_tf', lang)} ({_tf_cur})", callback_data=f"{CB}:settf")
    b.button(text=t("back", lang), callback_data=f"{CB}:menu")
    b.adjust(1)
    return b.as_markup()


_tf_cur = "H1"


def set_tf_cur(v: str) -> None:
    global _tf_cur
    _tf_cur = v


def lang_picker() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="🇮🇩 Indonesia", callback_data=f"{CB}:lang:id")
    b.button(text="🇬🇧 English", callback_data=f"{CB}:lang:en")
    b.adjust(2)
    return b.as_markup()


def tf_settings(lang: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for tf in TIMEFRAMES:
        b.button(text=tf, callback_data=f"{CB}:tfset:{tf}")
    b.button(text=t("back", lang), callback_data=f"{CB}:settings")
    b.adjust(5, 1)
    return b.as_markup()


def watchlist_kb(pairs: list[str], lang: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for s in pairs[:20]:
        b.button(text=f"❌ {display(s)}", callback_data=f"{CB}:watchrm:{s}")
    b.button(text=t("back", lang), callback_data=f"{CB}:menu")
    b.adjust(2)
    return b.as_markup()


def tools_menu(lang: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="📐 Position Size", callback_data=f"{CB}:tool:possize")
    b.button(text="💲 Pip Value", callback_data=f"{CB}:tool:pip")
    b.button(text="🔗 Korelasi Pair", callback_data=f"{CB}:tool:corr")
    b.button(text="🕐 Sesi Pasar", callback_data=f"{CB}:tool:sessions")
    b.button(text=t("back", lang), callback_data=f"{CB}:menu")
    b.adjust(2, 2, 1)
    return b.as_markup()


def cancel_kb(lang: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=t("cancel", lang), callback_data=f"{CB}:menu")
    return b.as_markup()


def alerts_kb(rows: list[dict], lang: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for r in rows[:20]:
        sym = "≥" if r["direction"] == "above" else "≤"
        b.button(text=f"❌ {display(r['pair'])} {sym} {r['target']}", callback_data=f"{CB}:alertrm:{r['id']}")
    b.button(text=t("back", lang), callback_data=f"{CB}:menu")
    b.adjust(1)
    return b.as_markup()


def ai_menu(lang: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="💬 Tanya Bebas", callback_data=f"{CB}:aifree")
    b.button(text="🧠 Analisa Pair", callback_data=f"{CB}:scan")
    b.button(text=t("back", lang), callback_data=f"{CB}:menu")
    b.adjust(1)
    return b.as_markup()
