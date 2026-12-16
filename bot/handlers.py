from __future__ import annotations

import asyncio
import logging

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from analysis.engine import analyze, format_report
from bot import keyboards as kb
from bot.states import AI, Alert, Scan, Tool
from core import db
from core.i18n import t
from core.pairs import CATEGORY_LABELS, PAIRS, display, pairs_by_cat, pip_size
from services import ai as ai_svc
from services import calendar as cal_svc
from services import news as news_svc
from services import prices, sentiment
from utils import charts

log = logging.getLogger("handlers")
router = Router()

OWNER_MENTION = ""


def lang_of(user_id: int) -> str:
    u = db.get_user(user_id)
    return (u or {}).get("lang", "id")


@router.message(CommandStart())
async def cmd_start(msg: Message, state: FSMContext) -> None:
    await state.clear()
    db.ensure_user(msg.from_user.id)
    lang = lang_of(msg.from_user.id)
    text = (
        "👋 <b>Rex Forex Scanner</b>\n\n"
        "Scanner forex multi-timeframe: teknikal, makro, berita, kalender, "
        "posisi institusional & AI.\n\n"
        "Pilih bahasa / choose language:"
        if lang == "id"
        else "👋 <b>Rex Forex Scanner</b>\n\nMulti-timeframe FX scanner: technicals, "
        "macro, news, calendar, positioning & AI.\n\nChoose language:"
    )
    await msg.answer(text, reply_markup=kb.lang_picker())


@router.message(Command("menu"))
async def cmd_menu(msg: Message, state: FSMContext) -> None:
    await state.clear()
    db.ensure_user(msg.from_user.id)
    lang = lang_of(msg.from_user.id)
    await msg.answer(t("menu_title", lang), reply_markup=kb.main_menu(lang))


@router.callback_query(F.data == "rfs:noop")
async def cb_noop(cb: CallbackQuery) -> None:
    await cb.answer()


@router.callback_query(F.data.startswith("rfs:menu"))
async def cb_menu(cb: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    lang = lang_of(cb.from_user.id)
    await cb.message.edit_text(t("menu_title", lang), reply_markup=kb.main_menu(lang))
    await cb.answer()


@router.callback_query(F.data.startswith("rfs:lang:"))
async def cb_lang(cb: CallbackQuery) -> None:
    lang = cb.data.split(":")[2]
    db.set_lang(cb.from_user.id, lang)
    await cb.message.edit_text(t("menu_title", lang), reply_markup=kb.main_menu(lang))
    await cb.answer(t("lang_set", lang))


@router.callback_query(F.data == "rfs:setlang")
async def cb_setlang(cb: CallbackQuery) -> None:
    await cb.message.edit_text("🌐 Bahasa / Language:", reply_markup=kb.lang_picker())
    await cb.answer()


@router.callback_query(F.data == "rfs:settings")
async def cb_settings(cb: CallbackQuery) -> None:
    lang = lang_of(cb.from_user.id)
    u = db.get_user(cb.from_user.id) or {}
    kb.set_tf_cur(u.get("default_tf", "H1"))
    text = (
        f"⚙️ <b>Pengaturan</b>\n\n"
        f"🌐 Bahasa: <b>{'Indonesia' if lang=='id' else 'English'}</b>\n"
        f"⏱ TF default: <b>{u.get('default_tf','H1')}</b>"
    )
    await cb.message.edit_text(text, reply_markup=kb.settings_menu(lang))
    await cb.answer()


@router.callback_query(F.data == "rfs:settf")
async def cb_settf(cb: CallbackQuery) -> None:
    lang = lang_of(cb.from_user.id)
    await cb.message.edit_text("⏱ Pilih timeframe default:", reply_markup=kb.tf_settings(lang))
    await cb.answer()


@router.callback_query(F.data.startswith("rfs:tfset:"))
async def cb_tfset(cb: CallbackQuery) -> None:
    tf = cb.data.split(":")[2]
    db.set_default_tf(cb.from_user.id, tf)
    kb.set_tf_cur(tf)
    lang = lang_of(cb.from_user.id)
    await cb.message.edit_text(f"✅ TF default: <b>{tf}</b>", reply_markup=kb.settings_menu(lang))
    await cb.answer()


@router.callback_query(F.data == "rfs:help")
async def cb_help(cb: CallbackQuery) -> None:
    lang = lang_of(cb.from_user.id)
    if lang == "id":
        text = (
            "ℹ️ <b>Bantuan</b>\n\n"
            "• <b>Scan Pair</b>: analisa lengkap satu pair.\n"
            "• <b>Signal Scanner</b>: ranking semua pair.\n"
            "• <b>Currency Strength</b>: kekuatan tiap mata uang.\n"
            "• <b>Kalender</b>: event ekonomi + dampak.\n"
            "• <b>AI Analyst</b>: tanya apa saja soal market.\n\n"
            "Masukkan pair seperti <code>EURUSD</code>, <code>GBPJPY</code>, <code>XAUUSD</code>.\n\n"
            "⚠️ Semua analisa bersifat edukasi, bukan financial advice."
        )
    else:
        text = (
            "ℹ️ <b>Help</b>\n\n"
            "• <b>Scan Pair</b>: full analysis of one pair.\n"
            "• <b>Signal Scanner</b>: rank all pairs.\n"
            "• <b>Currency Strength</b>: strength per currency.\n"
            "• <b>Calendar</b>: economic events + impact.\n"
            "• <b>AI Analyst</b>: ask anything about the market.\n\n"
            "Type pairs like <code>EURUSD</code>, <code>GBPJPY</code>, <code>XAUUSD</code>.\n\n"
            "⚠️ All analysis is educational, not financial advice."
        )
    await cb.message.edit_text(text, reply_markup=kb.back_home(lang))
    await cb.answer()


# ---------------- SCAN ----------------

@router.callback_query(F.data == "rfs:scan")
async def cb_scan(cb: CallbackQuery, state: FSMContext) -> None:
    lang = lang_of(cb.from_user.id)
    await state.set_state(Scan.typing)
    await cb.message.edit_text(t("scan_prompt", lang), reply_markup=kb.categories(lang))
    await cb.answer()


@router.callback_query(F.data.startswith("rfs:cat:"))
async def cb_cat(cb: CallbackQuery) -> None:
    _, _, cat, page = cb.data.split(":")
    lang = lang_of(cb.from_user.id)
    label = CATEGORY_LABELS.get(cat, {}).get(lang, cat)
    await cb.message.edit_text(f"📂 <b>{label}</b>\n{display_cat_desc(cat, lang)}", reply_markup=kb.pair_grid(cat, int(page), lang))
    await cb.answer()


def display_cat_desc(cat: str, lang: str) -> str:
    n = len(pairs_by_cat(cat))
    return f"{n} pair" if lang == "en" else f"{n} pair"


@router.message(Scan.typing)
async def msg_pair(msg: Message, state: FSMContext) -> None:
    await state.clear()
    lang = lang_of(msg.from_user.id)
    symbol = normalize_symbol(msg.text or "")
    if not symbol:
        await msg.answer(t("scan_not_found", lang), reply_markup=kb.main_menu(lang))
        return
    await run_analysis(msg, symbol, lang)


def normalize_symbol(text: str) -> str | None:
    raw = text.strip().upper().replace("/", "").replace("-", "").replace(" ", "")
    if raw in PAIRS:
        return raw
    # aliases
    alias = {"GOLD": "XAUUSD", "SILVER": "XAGUSD", "XAU": "XAUUSD", "XAG": "XAGUSD",
             "DOW": "US30", "NASDAQ": "NAS100", "SPX": "SPX500", "SP500": "SPX500", "DAX": "GER40"}
    if raw in alias:
        return alias[raw]
    return None


async def run_analysis(target, symbol: str, lang: str, with_ai: bool = True) -> None:
    """target is a Message or CallbackQuery.message."""
    msg = target.message if isinstance(target, CallbackQuery) else target
    placeholder = await msg.answer(f"⏳ {t('analyzing', lang)} {display(symbol)} …\n░░░░░░░░░░")

    async def progress():
        steps = ["Harga", "Likuiditas", "Teknikal", "Makro", "Berita", "AI"]
        for i in range(1, len(steps) + 1):
            await asyncio.sleep(0.7)
            try:
                await placeholder.edit_text(
                    f"⏳ {t('analyzing', lang)} {display(symbol)} …\n"
                    + charts.render_progress(i, len(steps), steps[i - 1])
                )
            except Exception:
                pass

    prog_task = asyncio.create_task(progress())
    try:
        report = await analyze(symbol, lang=lang, with_ai=with_ai)
    except Exception as exc:
        log.exception("analysis failed: %s", exc)
        prog_task.cancel()
        await placeholder.edit_text(t("error", lang))
        return
    prog_task.cancel()
    try:
        await prog_task
    except (asyncio.CancelledError, Exception):
        pass
    text = format_report(report, lang)
    try:
        await placeholder.edit_text(text, reply_markup=kb.pair_actions(symbol, lang))
    except Exception:
        await placeholder.edit_text(text[:4000], reply_markup=kb.pair_actions(symbol, lang))

    if with_ai and report.direction != "neutral" and report.confidence >= 65 and report.entry:
        try:
            db.signal_record(symbol, report.direction, report.confidence,
                             report.entry, report.stop, report.take, tf="D1", eval_hours=24)
        except Exception:
            pass


@router.callback_query(F.data.startswith("rfs:pick:"))
async def cb_pick(cb: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    symbol = cb.data.split(":")[2]
    lang = lang_of(cb.from_user.id)
    await cb.answer()
    await run_analysis(cb.message, symbol, lang)


@router.callback_query(F.data.startswith("rfs:deep:"))
async def cb_deep(cb: CallbackQuery) -> None:
    symbol = cb.data.split(":")[2]
    lang = lang_of(cb.from_user.id)
    await cb.answer("🧠 Analisa mendalam…")
    await run_analysis(cb.message, symbol, lang, with_ai=True)


@router.callback_query(F.data.startswith("rfs:chart:"))
async def cb_chart(cb: CallbackQuery) -> None:
    symbol = cb.data.split(":")[2]
    lang = lang_of(cb.from_user.id)
    u = db.get_user(cb.from_user.id) or {}
    tf = u.get("default_tf", "H1")
    await cb.answer()
    await send_chart(cb.message, symbol, tf, lang, with_tf_picker=True)


async def send_chart(msg: Message, symbol: str, tf: str, lang: str, with_tf_picker: bool = False) -> None:
    from aiogram.types import BufferedInputFile

    s = await prices.get_series(symbol, tf)
    if not s:
        await msg.answer("⚠️ Data chart tidak tersedia.", reply_markup=kb.back_home(lang, f"rfs:pick:{symbol}"))
        return
    try:
        png = charts.render_chart(s, display(symbol), tf)
    except Exception:
        await msg.answer("⚠️ Gagal render chart.", reply_markup=kb.back_home(lang, f"rfs:pick:{symbol}"))
        return
    markup = kb.tf_picker(symbol, lang) if with_tf_picker else kb.back_home(lang, f"rfs:pick:{symbol}")
    await msg.answer_photo(
        BufferedInputFile(png, filename=f"{symbol}_{tf}.png"),
        caption=f"📈 <b>{display(symbol)}</b> · {tf} · {s.source}",
        reply_markup=markup,
    )


@router.callback_query(F.data.startswith("rfs:charttf:"))
async def cb_chart_tf(cb: CallbackQuery) -> None:
    _, _, symbol, tf = cb.data.split(":")
    lang = lang_of(cb.from_user.id)
    await cb.answer(f"📈 {tf}")
    await send_chart(cb.message, symbol, tf, lang, with_tf_picker=True)


# ---------------- WATCHLIST ----------------

@router.callback_query(F.data.startswith("rfs:watchadd:"))
async def cb_watchadd(cb: CallbackQuery) -> None:
    symbol = cb.data.split(":")[2]
    db.watchlist_add(cb.from_user.id, symbol)
    await cb.answer(f"⭐ {display(symbol)} ditambahkan ke watchlist")


@router.callback_query(F.data == "rfs:watch")
async def cb_watch(cb: CallbackQuery) -> None:
    lang = lang_of(cb.from_user.id)
    pairs = db.watchlist_get(cb.from_user.id)
    if not pairs:
        await cb.message.edit_text(
            "⭐ Watchlist kosong.\nGunakan tombol ⭐ di halaman analisa."
            if lang == "id"
            else "⭐ Watchlist empty.\nUse the ⭐ button on an analysis page.",
            reply_markup=kb.back_home(lang),
        )
        await cb.answer()
        return
    await cb.answer("⏳ Memuat harga…")
    quotes = await prices.get_quotes(pairs)
    rows = []
    lines = [f"⭐ <b>Watchlist</b> ({len(pairs)})\n"]
    for s in pairs:
        q = quotes.get(s)
        if q:
            arrow = "🟢" if q.change_pct >= 0 else "🔴"
            lines.append(f"{arrow} {display(s)}  <code>{q.price:.5f}</code>  {q.change_pct:+.2f}%")
            rows.append({"symbol": s, "change": q.change_pct})
        else:
            lines.append(f"⚪ {display(s)}  —")
            rows.append({"symbol": s, "change": 0.0})
    await cb.message.edit_text("\n".join(lines), reply_markup=kb.watchlist_live_kb(rows, lang))


@router.callback_query(F.data == "rfs:watchrmmenu")
async def cb_watchrmmenu(cb: CallbackQuery) -> None:
    lang = lang_of(cb.from_user.id)
    pairs = db.watchlist_get(cb.from_user.id)
    if not pairs:
        await cb.message.edit_text("⭐ Watchlist kosong.", reply_markup=kb.back_home(lang))
    else:
        await cb.message.edit_text(
            "⭐ <b>Hapus dari Watchlist</b>\nTap untuk hapus:",
            reply_markup=kb.watchlist_kb(pairs, lang),
        )
    await cb.answer()


@router.callback_query(F.data.startswith("rfs:watchrm:"))
async def cb_watchrm(cb: CallbackQuery) -> None:
    symbol = cb.data.split(":")[2]
    db.watchlist_remove(cb.from_user.id, symbol)
    lang = lang_of(cb.from_user.id)
    pairs = db.watchlist_get(cb.from_user.id)
    if pairs:
        await cb.message.edit_text(
            f"⭐ <b>Watchlist</b> ({len(pairs)})\nTap untuk hapus:",
            reply_markup=kb.watchlist_kb(pairs, lang),
        )
    else:
        await cb.message.edit_text("⭐ Watchlist kosong.", reply_markup=kb.back_home(lang))
    await cb.answer()


# ---------------- ALERTS ----------------

@router.callback_query(F.data.startswith("rfs:alertnew:"))
async def cb_alertnew(cb: CallbackQuery, state: FSMContext) -> None:
    symbol = cb.data.split(":")[2]
    lang = lang_of(cb.from_user.id)
    await state.set_state(Alert.price)
    await state.update_data(pair=symbol)
    await cb.message.answer(
        (f"🔔 Pair: <b>{display(symbol)}</b>\nKetik target harga, mis. <code>1.0850</code>"
         if lang == "id" else
         f"🔔 Pair: <b>{display(symbol)}</b>\nSend target price, e.g. <code>1.0850</code>"),
        reply_markup=kb.cancel_kb(lang),
    )
    await cb.answer()


@router.message(Alert.price)
async def msg_alert_price(msg: Message, state: FSMContext) -> None:
    data = await state.get_data()
    symbol = data.get("pair")
    lang = lang_of(msg.from_user.id)
    try:
        target = float((msg.text or "").replace(",", "."))
    except ValueError:
        await msg.answer("⚠️ Angka tidak valid.", reply_markup=kb.cancel_kb(lang))
        return
    q = await prices.get_quote(symbol)
    if q:
        direction = "above" if target > q.price else "below"
    else:
        direction = "above"
    db.alert_add(msg.from_user.id, symbol, direction, target)
    await state.clear()
    await msg.answer(
        f"✅ Alert dibuat: {display(symbol)} {'≥' if direction=='above' else '≤'} {target}",
        reply_markup=kb.back_home(lang),
    )


@router.callback_query(F.data == "rfs:alerts")
async def cb_alerts(cb: CallbackQuery) -> None:
    lang = lang_of(cb.from_user.id)
    rows = db.alert_list(cb.from_user.id)
    if not rows:
        text = "🔔 Belum ada alert aktif." if lang == "id" else "🔔 No active alerts."
        await cb.message.edit_text(text, reply_markup=kb.back_home(lang))
    else:
        lines = ["🔔 <b>Alert Aktif</b>\n" if lang == "id" else "🔔 <b>Active Alerts</b>\n"]
        for r in rows:
            sym = "≥" if r["direction"] == "above" else "≤"
            lines.append(f"• {display(r['pair'])} {sym} {r['target']}")
        await cb.message.edit_text(
            "\n".join(lines), reply_markup=kb.alerts_kb(rows, lang)
        )
    await cb.answer()


@router.callback_query(F.data.startswith("rfs:alertrm:"))
async def cb_alertrm(cb: CallbackQuery) -> None:
    alert_id = int(cb.data.split(":")[2])
    db.alert_remove(alert_id, cb.from_user.id)
    lang = lang_of(cb.from_user.id)
    rows = db.alert_list(cb.from_user.id)
    if rows:
        lines = ["🔔 <b>Alert Aktif</b>\n" if lang == "id" else "🔔 <b>Active Alerts</b>\n"]
        for r in rows:
            sym = "≥" if r["direction"] == "above" else "≤"
            lines.append(f"• {display(r['pair'])} {sym} {r['target']}")
        await cb.message.edit_text("\n".join(lines), reply_markup=kb.alerts_kb(rows, lang))
    else:
        await cb.message.edit_text(
            "🔔 Belum ada alert aktif." if lang == "id" else "🔔 No active alerts.",
            reply_markup=kb.back_home(lang),
        )
    await cb.answer()


# ---------------- AI ----------------

@router.callback_query(F.data == "rfs:ai")
async def cb_ai(cb: CallbackQuery) -> None:
    lang = lang_of(cb.from_user.id)
    status = "✅ aktif" if ai_svc.is_configured() else "❌ belum dikonfigurasi"
    await cb.message.edit_text(
        f"🤖 <b>AI Analyst</b>\nStatus DeepSeek: {status}",
        reply_markup=kb.ai_menu(lang),
    )
    await cb.answer()


@router.callback_query(F.data == "rfs:aifree")
async def cb_aifree(cb: CallbackQuery, state: FSMContext) -> None:
    lang = lang_of(cb.from_user.id)
    if not ai_svc.is_configured():
        await cb.answer("AI belum dikonfigurasi (isi DEEPSEEK_API_KEY).", show_alert=True)
        return
    await state.set_state(AI.asking)
    await cb.message.answer("💬 Ketik pertanyaan Anda soal market:")
    await cb.answer()


@router.message(AI.asking)
async def msg_ai(msg: Message, state: FSMContext) -> None:
    await state.clear()
    lang = lang_of(msg.from_user.id)
    thinking = await msg.answer("🤔 Berpikir…" if lang == "id" else "🤔 Thinking…")
    answer = await ai_svc.free_ask(msg.text or "", lang=lang)
    if not answer:
        await thinking.edit_text("⚠️ AI tidak merespons.")
        return
    await thinking.edit_text(answer[:4000], reply_markup=kb.back_home(lang))


# ---------------- SETTINGS / TOOLS ----------------

@router.callback_query(F.data == "rfs:tools")
async def cb_tools(cb: CallbackQuery) -> None:
    lang = lang_of(cb.from_user.id)
    await cb.message.edit_text("🧮 <b>Tools</b>", reply_markup=kb.tools_menu(lang))
    await cb.answer()


@router.callback_query(F.data.startswith("rfs:tool:"))
async def cb_tool(cb: CallbackQuery, state: FSMContext) -> None:
    tool = cb.data.split(":")[2]
    lang = lang_of(cb.from_user.id)
    if tool == "sessions":
        text = sessions_text()
        await cb.message.edit_text(text, reply_markup=kb.back_home(lang, "rfs:tools"))
    elif tool == "possize":
        await state.set_state(Tool.possize)
        await cb.message.answer("Masukkan: balance, risk%, entry, stop — dipisah spasi.\nContoh: 1000 1 1.0850 1.0800")
    elif tool == "pip":
        await state.set_state(Tool.pip)
        await cb.message.answer("Masukkan pair & lot, mis. <code>EURUSD 1</code>")
    elif tool == "corr":
        await state.set_state(Tool.corr)
        await cb.message.answer("🔗 Masukkan 2 pair dipisah spasi, mis. <code>EURUSD GBPUSD</code>")
    await cb.answer()


@router.message(Tool.possize)
async def msg_possize(msg: Message, state: FSMContext) -> None:
    await state.clear()
    lang = lang_of(msg.from_user.id)
    try:
        parts = (msg.text or "").replace(",", ".").split()
        balance, risk_pct, entry, stop = float(parts[0]), float(parts[1]), float(parts[2]), float(parts[3])
    except (ValueError, IndexError):
        await msg.answer("⚠️ Format salah. Contoh: 1000 1 1.0850 1.0800")
        return
    risk_amt = balance * risk_pct / 100
    dist = abs(entry - stop)
    lots = risk_amt / dist if dist else 0
    await msg.answer(
        f"📐 Risk: {risk_amt:.2f}\nDistance: {dist:.5f}\n<-> Estimated lots (USD quote): {lots:.2f}",
        reply_markup=kb.back_home(lang, "rfs:tools"),
    )


@router.message(Tool.pip)
async def msg_pip(msg: Message, state: FSMContext) -> None:
    await state.clear()
    lang = lang_of(msg.from_user.id)
    try:
        parts = (msg.text or "").upper().split()
        symbol, lot = parts[0], float(parts[1])
    except (ValueError, IndexError):
        await msg.answer("⚠️ Contoh: EURUSD 1")
        return
    ps = pip_size(symbol)
    value = ps * lot * 100000
    await msg.answer(f"💲 {display(symbol)} · {lot} lot · pip value ≈ ${value:.2f}",
                     reply_markup=kb.back_home(lang, "rfs:tools"))


@router.message(Tool.corr)
async def msg_corr(msg: Message, state: FSMContext) -> None:
    await state.clear()
    lang = lang_of(msg.from_user.id)
    parts = (msg.text or "").upper().split()
    if len(parts) != 2:
        await msg.answer("⚠️ Contoh: EURUSD GBPUSD", reply_markup=kb.back_home(lang, "rfs:tools"))
        return
    a_sym, b_sym = parts
    import numpy as np
    sa = await prices.get_series(a_sym, "H1")
    sb = await prices.get_series(b_sym, "H1")
    if not sa or not sb:
        await msg.answer("⚠️ Data pair tidak lengkap.", reply_markup=kb.back_home(lang, "rfs:tools"))
        return
    n = min(len(sa.candles), len(sb.candles), 200)
    ca = np.array([c.close for c in sa.candles[-n:]])
    cb_ = np.array([c.close for c in sb.candles[-n:]])
    ra = np.diff(ca) / ca[:-1]
    rb = np.diff(cb_) / cb_[:-1]
    corr = float(np.corrcoef(ra, rb)[0, 1]) if len(ra) > 2 else 0.0
    strength = "kuat" if abs(corr) >= 0.7 else "sedang" if abs(corr) >= 0.4 else "lemah"
    kind = "positif" if corr >= 0 else "negatif"
    await msg.answer(
        f"🔗 <b>Korelasi {display(a_sym)} vs {display(b_sym)}</b>\n"
        f"H1, {n} candle terakhir: <b>{corr:+.2f}</b>\n{kind} · {strength}",
        reply_markup=kb.back_home(lang, "rfs:tools"),
    )


def sessions_text() -> str:
    return (
        "🕐 <b>Sesi Pasar (UTC)</b>\n"
        "Sydney 21:00–06:00\nTokyo 00:00–09:00\nLondon 07:00–16:00\nNew York 12:00–21:00\n\n"
        "🔥 Overlap London+NY 12:00–16:00 = volatilitas tertinggi."
    )


# ---------------- SCANNER / STRENGTH / CAL / NEWS ----------------

@router.callback_query(F.data == "rfs:scanner")
async def cb_scanner(cb: CallbackQuery) -> None:
    lang = lang_of(cb.from_user.id)
    await cb.message.edit_text("📡 <b>Signal Scanner</b>\nPilih mode:", reply_markup=kb.scanner_menu(lang))
    await cb.answer()


@router.callback_query(F.data.startswith("rfs:scanlist:"))
async def cb_scanlist(cb: CallbackQuery) -> None:
    mode = cb.data.split(":")[2]
    lang = lang_of(cb.from_user.id)
    await cb.answer("⏳ Scanning…")
    placeholder = await cb.message.edit_text("⏳ Scanning pairs…\n░░░░░░░░░░")
    from bot.tasks import scan_all
    rows = await scan_all(top_n=8)
    if not rows:
        await placeholder.edit_text("⚠️ Tidak ada data.", reply_markup=kb.back_home(lang))
        return
    if mode == "bull":
        rows = [r for r in rows if r["direction"] == "bullish"]
    elif mode == "bear":
        rows = [r for r in rows if r["direction"] == "bearish"]
    rows = sorted(rows, key=lambda r: r["confidence"], reverse=True)[:10]
    if not rows:
        await placeholder.edit_text("⚠️ Tidak ada pair yang cocok.", reply_markup=kb.back_home(lang, "rfs:scanner"))
        return
    lines = ["📡 <b>Scanner</b> (tap pair untuk analisa)"]
    for r in rows:
        arrow = {"bullish": "🟢", "bearish": "🔴", "neutral": "⚪"}[r["direction"]]
        lines.append(f"{arrow} {display(r['symbol'])} · {r['confidence']:.0f}%")
    await placeholder.edit_text("\n".join(lines), reply_markup=kb.scan_results(rows, lang))


@router.callback_query(F.data == "rfs:track")
async def cb_track(cb: CallbackQuery) -> None:
    lang = lang_of(cb.from_user.id)
    stats = db.signal_stats()
    if stats["total"] == 0:
        text = (
            "📊 <b>Track Record</b>\n\nBelum ada sinyal yang dievaluasi.\n"
            "Bot mencatat sinyal high-confidence tiap 4 jam dan mengevaluasinya "
            "setelah 24 jam untuk mengukur akurasi nyata."
            if lang == "id"
            else "📊 <b>Track Record</b>\n\nNo evaluated signals yet.\n"
            "The bot records high-confidence signals every 4h and evaluates them "
            "after 24h to measure real accuracy."
        )
    else:
        wr = stats["winrate"]
        text = (
            f"📊 <b>Track Record</b> (nyata)\n\n"
            f"Total sinyal dievaluasi: <b>{stats['total']}</b>\n"
            f"✅ Win: {stats['wins']}  ❌ Loss: {stats['losses']}  ⚪ Netral: {stats['neutral']}\n"
            f"🎯 Win rate: <b>{wr:.1f}%</b>\n"
            f"📈 Rata-rata gerak: <b>{stats['avg_pct']:+.2f}%</b>\n\n"
            f"<i>Diukur dari gerak harga 24 jam ke arah sinyal (ambang ±0.15%). "
            f"Bukan financial advice.</i>"
        )
    await cb.message.edit_text(text, reply_markup=kb.back_home(lang))
    await cb.answer()


@router.callback_query(F.data == "rfs:strength")
async def cb_strength(cb: CallbackQuery) -> None:
    lang = lang_of(cb.from_user.id)
    placeholder = await cb.message.edit_text("💪 Menghitung currency strength…\n░░░░░░░░░░")
    await cb.answer()
    from bot.tasks import currency_strength
    strength = await currency_strength()
    if not strength:
        await placeholder.edit_text("⚠️ Data tidak tersedia.", reply_markup=kb.back_home(lang))
        return
    lines = ["💪 <b>Currency Strength</b>\n"]
    for ccy, val in sorted(strength.items(), key=lambda kv: kv[1], reverse=True):
        bar = charts.render_progress(int((val + 1) * 5), 10, "")
        lines.append(f"{'🟢' if val >= 0 else '🔴'} {ccy}  {val:+.2f}  {bar}")
    await placeholder.edit_text("\n".join(lines), reply_markup=kb.back_home(lang))


@router.callback_query(F.data == "rfs:calendar")
async def cb_calendar(cb: CallbackQuery) -> None:
    lang = lang_of(cb.from_user.id)
    await cb.answer("⏳ Memuat kalender…")
    events = await cal_svc.get_calendar()
    near = cal_svc.upcoming_high_impact(events, within_hours=72)
    if not near:
        await cb.message.edit_text("📅 Tidak ada event high-impact 72 jam ke depan.",
                                   reply_markup=kb.back_home(lang))
        return
    lines = ["📅 <b>Event High-Impact (72 jam)</b>\n"]
    for e in near[:25]:
        lines.append(f"• <b>{e.country}</b> {e.title}\n  {e.date} {e.time} · f:{e.forecast} p:{e.previous}")
    await cb.message.edit_text("\n".join(lines), reply_markup=kb.back_home(lang))


@router.callback_query(F.data == "rfs:news")
async def cb_news(cb: CallbackQuery) -> None:
    lang = lang_of(cb.from_user.id)
    await cb.answer("⏳ Memuat berita…")
    items = await news_svc.get_news(12)
    if not items:
        await cb.message.edit_text("📰 Tidak ada berita.", reply_markup=kb.back_home(lang))
        return
    lines = ["📰 <b>Berita Terbaru</b>\n"]
    for n in items[:12]:
        lines.append(f"• <a href='{n.link}'>{n.title[:90]}</a>\n  <i>{n.source}</i>")
    await cb.message.edit_text("\n".join(lines), reply_markup=kb.back_home(lang),
                               disable_web_page_preview=True)


@router.message(F.text)
async def fallback(msg: Message) -> None:
    lang = lang_of(msg.from_user.id)
    symbol = normalize_symbol(msg.text or "")
    if symbol:
        await run_analysis(msg, symbol, lang)
    else:
        await msg.answer(t("menu_title", lang), reply_markup=kb.main_menu(lang))
