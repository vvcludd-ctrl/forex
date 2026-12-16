from __future__ import annotations

import asyncio
from dataclasses import dataclass, field

from analysis import technical
from analysis.indicators import atr as atr_fn
from core.pairs import display, pip_size, quote_currency
from services import ai, calendar, news, sentiment
from services.prices import Quote, Series, get_quote, get_series_multi

TIMEFRAMES_ALL = ["M15", "H1", "H4", "D1", "W1"]


@dataclass
class Pillar:
    key: str
    label_id: str
    label_en: str
    weight: float
    direction: float  # -1..1 (bearish..bullish)
    data_quality: float  # 0..1
    notes: list[str] = field(default_factory=list)

    @property
    def score(self) -> float:
        """Display score 0..100 where 50 = neutral."""
        return max(0.0, min(100.0, 50 + self.direction * 50))


@dataclass
class AnalysisReport:
    symbol: str
    quote: Quote | None
    tf_analyses: dict[str, technical.TFAnalysis]
    tv_bias: float
    agreement: float
    pillars: list[Pillar]
    total_score: float  # directional aggregate mapped 0..100
    direction: str  # bullish/bearish/neutral
    confidence: float  # 0..100
    entry: float
    stop: float
    take: float
    atr: float
    risk_flags: list[str]
    news_items: list[news.NewsItem]
    econ_near: list[calendar.EconEvent]
    cot_note: str
    retail: sentiment.RetailSentiment | None
    ai_text: str | None
    lang: str
    data_quality: float = 0.5

    @property
    def name(self) -> str:
        return display(self.symbol)


def _clamp(x: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, x))


def _clamp1(x: float) -> float:
    return max(-1.0, min(1.0, x))


async def _macro_pillar(symbol: str, tv_bias: float) -> Pillar:
    base, quote = symbol[:3], quote_currency(symbol)
    from services import prices as price_svc
    from services import calendar as cal_svc

    dxy = await price_svc.dxy_change()
    events = await cal_svc.get_calendar()
    q = quote_currency(symbol)
    rel = cal_svc.events_for_currencies(events, {base, q}, high_only=True)[:6]
    notes: list[str] = []

    direction = 0.0
    quality = 0.25
    if dxy is not None:
        quality += 0.25
        notes.append(f"DXY {dxy:+.2f}% hari ini")
        # DXY strength vs USD leg
        usd_long = symbol.endswith("USD")
        if usd_long:
            direction += _clamp1(dxy / 0.6) * 0.5
        elif symbol.startswith("USD"):
            direction -= _clamp1(dxy / 0.6) * 0.5
        else:
            # cross without USD: neutral macro animal spirits
            direction += _clamp1(dxy / 1.2) * 0.15

    # realized economic surprises (actual vs forecast) from calendar
    surprises = await cal_svc.recent_surprises(base, q)
    if surprises:
        quality += 0.2
        direction += _clamp1(surprises / 2.0) * 0.35
        notes.append(f"Surprise data 7h: {surprises:+.1f}")

    if rel:
        quality += 0.1
        notes.append(f"{len(rel)} event {base}/{q} minggu ini")
    else:
        notes.append("Data makro relevan terbatas")

    # small structural trend tie-in (macro shouldn't fight a strong trend)
    direction = _clamp1(direction + tv_bias * 0.15)
    return Pillar("macro", "Makro & Fundamental", "Macro & Fundamental", 0.20, direction, min(1.0, quality), notes)


def _calendar_pillar(near_for_pair: list[calendar.EconEvent], high_events_count: int) -> Pillar:
    # Calendar is primarily a *risk* pillar: crowded calendar reduces confidence,
    # clean calendar slightly boosts directional conviction.
    direction = 0.0
    quality = 1.0 if high_events_count else 0.3
    if near_for_pair:
        # no directional edge; we encode "low conviction" via near-zero score
        direction = 0.0
    return Pillar(
        "calendar",
        "Kalender Ekonomi",
        "Economic Calendar",
        0.15,
        direction,
        min(1.0, quality),
        [f"{e.country} {e.title}" for e in near_for_pair[:3]],
    )


async def _positioning_pillar(symbol: str, tv_bias: float) -> tuple[Pillar, str, sentiment.RetailSentiment | None]:
    base, q = symbol[:3], quote_currency(symbol)
    cot = await sentiment.get_cot()
    retail = None
    if symbol in ("EURUSD", "GBPUSD", "USDJPY", "USDCHF", "AUDUSD", "USDCAD", "NZDUSD"):
        retail = (await sentiment.get_retail_sentiment()).get(symbol)

    direction = 0.0
    quality = 0.2
    cot_note = "COT tidak tersedia"
    if cot:
        base_cot = cot.get(base)
        quote_cot = cot.get(q)
        if base_cot and quote_cot:
            net = base_cot.net_pct - quote_cot.net_pct
            direction += _clamp1(net / 40.0) * 0.6
            quality = 0.85
            cot_note = f"COT net: {base} {base_cot.net_pct:+.1f}% vs {q} {quote_cot.net_pct:+.1f}%"
        elif base_cot:
            direction += _clamp1(base_cot.net_pct / 40.0) * 0.6
            quality = 0.6
            cot_note = f"COT net {base} {base_cot.net_pct:+.1f}%"
    if retail:
        contr = sentiment.contrarian_score(retail)
        direction = direction * 0.6 + contr * 0.4
        quality = min(1.0, quality + 0.15)
        cot_note += f" · Retail {retail.long_pct:.0f}% long"
        cot_note += f" (contrarian {'bullish' if contr > 0 else 'bearish'})"
    direction = _clamp1(direction + tv_bias * 0.1)
    return Pillar("positioning", "Posisi & Sentimen", "Positioning & Sentiment", 0.10, direction, quality, [cot_note]), cot_note, retail


_CCY_WORDS = {
    "USD": ("dollar", "usd", "greenback", "fed", "fomc", "powell"),
    "EUR": ("euro", "eur", "ecb", "lagarde", "eurozone"),
    "GBP": ("pound", "gbp", "sterling", "boe", "bailey"),
    "JPY": ("yen", "jpy", "boj", "ueda"),
    "CHF": ("franc", "chf", "snb"),
    "AUD": ("aussie", "aud", "rba"),
    "CAD": ("loonie", "cad", "boc"),
    "NZD": ("kiwi", "nzd", "rbnz"),
}

_POS_WORDS = ("rise", "rises", "rising", "surge", "gain", "gains", "strong", "stronger", "rally",
              "beat", "hawkish", "climb", "jump", "soar", "higher", "boost", "rebound", "firm")
_NEG_WORDS = ("fall", "falls", "weak", "weaker", "slump", "down", "miss", "dovish", "plunge",
              "slide", "lower", "decline", "drop", "drops", "sink", "pressure", "dip")


def _headline_currency_tone(title: str) -> tuple[str | None, int]:
    t = title.lower()
    tone = 0
    if any(w in t for w in _POS_WORDS):
        tone += 1
    if any(w in t for w in _NEG_WORDS):
        tone -= 1
    if tone == 0:
        return None, 0
    found = None
    for ccy, words in _CCY_WORDS.items():
        if any(w in t for w in words):
            found = ccy
            break
    return found, tone


async def _news_pillar(symbol: str) -> tuple[Pillar, list[news.NewsItem]]:
    base, quote = symbol[:3], quote_currency(symbol)
    items = await news.get_news_for(symbol)
    direction = 0.0
    if items:
        net = 0.0
        scored = 0
        for n in items[:8]:
            ccy, tone = _headline_currency_tone(n.title)
            if not ccy or tone == 0:
                continue
            # tone applies to the mentioned currency; for USD-quoted pairs
            # (EURUSD etc.) positive USD tone is bearish for the pair.
            if ccy == base:
                net += tone
            elif ccy == quote:
                net -= tone
            else:
                # third currency mentioned in a pair headline - ignore
                continue
            scored += 1
        if scored:
            direction = _clamp1(net / max(2, scored))
    quality = min(1.0, len(items) / 6)
    return (
        Pillar("news", "Berita & Sentimen AI", "News & AI Sentiment", 0.20, direction, quality,
               [n.title[:70] for n in items[:3]]),
        items,
    )


async def analyze(symbol: str, lang: str = "id", with_ai: bool = True) -> AnalysisReport:
    series_map: dict[str, Series] = await get_series_multi(symbol, TIMEFRAMES_ALL)
    quote = await get_quote(symbol)

    tf_analyses = {tf: technical.analyze_series(s) for tf, s in series_map.items() if s.candles}
    tv_bias, agreement, _ = technical.aggregate(tf_analyses)

    # ---- Pillar 1: Technical multi-TF (30%) ----
    tech_quality = min(1.0, len(tf_analyses) / 5)
    tech_notes = []
    for tf in ["D1", "H4", "H1"]:
        a = tf_analyses.get(tf)
        if a:
            tech_notes.append(f"{tf}: bias {a.bias:+.2f} · RSI {a.rsi:.1f}")
    tech = Pillar("technical", "Teknikal Multi-TF", "Multi-TF Technical", 0.30, tv_bias, tech_quality, tech_notes)

    # ---- Pillar 2: Macro (20%) ----
    macro = await _macro_pillar(symbol, tv_bias)

    # ---- Pillar 3: News (20%) ----
    news_p, pair_news = await _news_pillar(symbol)

    # ---- Pillar 4: Calendar (15%) ----
    all_events = await calendar.get_calendar()
    base, q = symbol[:3], quote_currency(symbol)
    near = calendar.upcoming_high_impact(all_events, within_hours=24)
    near_for_pair = [e for e in near if e.country.upper() in {base, q}]
    cal = _calendar_pillar(near_for_pair, len(near))

    # ---- Pillar 5: Positioning (10%) ----
    pos, cot_note, retail = await _positioning_pillar(symbol, tv_bias)

    # ---- Pillar 6: Strength / correlation (5%) ----
    strength_p = Pillar("strength", "Korelasi & Kekuatan", "Correlation & Strength", 0.05,
                        _clamp1(tv_bias * 0.8), 0.5, [])

    pillars = [tech, macro, news_p, cal, pos, strength_p]

    # ---- Aggregate direction (excluding calendar = risk-only) ----
    directional = [p for p in pillars if p.key != "calendar"]
    total_w = sum(p.weight for p in directional)
    bias = _clamp1(sum(p.direction * p.weight for p in directional) / total_w) if total_w else 0.0

    if bias > 0.10:
        direction = "bullish"
    elif bias < -0.10:
        direction = "bearish"
    else:
        direction = "neutral"

    # ---- Data quality ----
    data_quality = sum(p.data_quality * p.weight for p in pillars) / sum(p.weight for p in pillars)
    if quote:
        data_quality = min(1.0, data_quality + 0.05)
        if quote.divergence > 0.003:
            data_quality = max(0.0, data_quality - 0.15)

    # ---- Confidence: magnitude + agreement + data quality, penalised by event risk ----
    magnitude = abs(bias)
    conf = (
        magnitude * 45.0
        + agreement * 25.0
        + data_quality * 25.0
        + 5.0
    )
    if near_for_pair:
        conf *= 0.82
    if direction == "neutral":
        conf *= 0.55
    confidence = _clamp(conf, 0.0, 100.0)

    # ---- Entry / SL / TP from ATR ----
    ref_tf = "D1" if "D1" in tf_analyses else (next(iter(tf_analyses)) if tf_analyses else None)
    last = quote.price if quote else (tf_analyses[ref_tf].close if ref_tf else 0.0)
    atr_v = tf_analyses[ref_tf].atr if ref_tf else 0.0
    if not atr_v and ref_tf:
        s = series_map.get(ref_tf)
        if s:
            o, h, l, c, v = s.arrays()
            atr_v = atr_fn(h, l, c)
    if atr_v == 0:
        atr_v = last * 0.01 if last else 0.0

    if direction == "bullish":
        entry, stop, take = last, last - atr_v * 1.5, last + atr_v * 3.0
    elif direction == "bearish":
        entry, stop, take = last, last + atr_v * 1.5, last - atr_v * 3.0
    else:
        entry = stop = take = last

    # ---- Risk flags ----
    flags: list[str] = []
    if agreement < 0.5:
        flags.append("Timeframe tidak searah (konfluensi lemah)")
    if near_for_pair:
        flags.append(f"{len(near_for_pair)} event high-impact <24 jam ({near_for_pair[0].country})")
    if abs(bias) < 0.15:
        flags.append("Tren ambigu / sideways")
    if quote and quote.divergence > 0.003:
        flags.append(f"Divergensi harga antar sumber {quote.divergence*100:.2f}%")
    if not series_map.get("D1"):
        flags.append("Data D1 terbatas, akurasi lebih rendah")
    if data_quality < 0.45:
        flags.append("Kualitas data rendah (sumber terbatas)")

    # ---- AI verdict ----
    ai_text = None
    if with_ai and ai.is_configured():
        brief = _build_brief(symbol, quote, tf_analyses, tv_bias, agreement, pillars, cot_note,
                             near_for_pair, pair_news, confidence, direction)
        ai_text = await ai.analyze_pair(brief, lang=lang)

    return AnalysisReport(
        symbol=symbol,
        quote=quote,
        tf_analyses=tf_analyses,
        tv_bias=tv_bias,
        agreement=agreement,
        pillars=pillars,
        total_score=50 + bias * 50,
        direction=direction,
        confidence=confidence,
        entry=entry,
        stop=stop,
        take=take,
        atr=atr_v,
        risk_flags=flags,
        news_items=pair_news,
        econ_near=near_for_pair,
        cot_note=cot_note,
        retail=retail,
        ai_text=ai_text,
        lang=lang,
        data_quality=data_quality,
    )


def _build_brief(symbol, quote, tfs, tv_bias, agreement, pillars, cot_note, econ, news_items,
                 confidence, direction) -> str:
    lines = [f"Pair: {display(symbol)} ({symbol})"]
    if quote:
        lines.append(f"Price: {quote.price:.5f} ({quote.change_pct:+.2f}% 24h), divergence {quote.divergence*100:.3f}%")
    lines.append(f"Model verdict: {direction}, confidence {confidence:.0f}%")
    lines.append(f"Aggregate technical bias: {tv_bias:+.2f} (-1..1), TF agreement {agreement*100:.0f}%")
    for tf in ["W1", "D1", "H4", "H1", "M15"]:
        a = tfs.get(tf)
        if a:
            lines.append(f"  {tf}: bias {a.bias:+.2f}, RSI {a.rsi:.1f}, MACD hist {a.macd_hist:+.5f}, ATR {a.atr:.5f}, pattern {a.pattern}")
    lines.append("Pillar scores (0-100, 50=neutral) and direction:")
    for p in pillars:
        lines.append(f"  {p.label_en}: score {p.score:.0f} dir {p.direction:+.2f} w {p.weight:.0%} quality {p.data_quality:.0%}")
        for n in p.notes[:2]:
            lines.append(f"    - {n}")
    lines.append(f"COT: {cot_note}")
    if econ:
        lines.append("Upcoming high-impact: " + "; ".join(f"{e.country} {e.title}" for e in econ[:3]))
    if news_items:
        lines.append("Recent headlines: " + " | ".join(n.title[:60] for n in news_items[:4]))
    return "\n".join(lines)


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def format_report(r: AnalysisReport, lang: str = "id") -> str:
    from core.i18n import t

    arrow = {"bullish": "🟢", "bearish": "🔴", "neutral": "⚪"}[r.direction]
    bias_lbl = {"bullish": t("bullish", lang), "bearish": t("bearish", lang), "neutral": t("neutral", lang)}[r.direction]
    price = f"{r.quote.price:.5f}" if r.quote else "—"
    chg = f"{r.quote.change_pct:+.2f}%" if r.quote else ""
    lines = [
        f"<b>{_esc(r.name)}</b>  {arrow} <b>{bias_lbl}</b>",
        f"💰 <code>{price}</code>  {chg}",
        f"🎯 {t('confidence', lang)}: <b>{r.confidence:.0f}%</b>  |  bias {r.tv_bias:+.2f}",
        "",
        f"<b>{t('pillar_scores', lang)}</b>",
    ]
    for p in r.pillars:
        lbl = p.label_id if lang == "id" else p.label_en
        lines.append(f"{_esc(lbl)}  {_bar(p.score)} <b>{p.score:.0f}</b>")
    if r.direction != "neutral":
        ps = pip_size(r.symbol)
        def px(v: float) -> str:
            return f"{v:.5f}" if ps < 0.01 else f"{v:.2f}"
        lines += [
            "",
            f"<b>{t('entry', lang)}:</b> <code>{px(r.entry)}</code>",
            f"<b>{t('sl', lang)}:</b> <code>{px(r.stop)}</code>",
            f"<b>{t('tp', lang)}:</b> <code>{px(r.take)}</code>",
            f"ATR: {r.atr:.5f}",
        ]
    if r.risk_flags:
        lines.append("")
        lines.append(f"<b>⚠️ {t('risk_flags', lang)}</b>")
        for f in r.risk_flags[:5]:
            lines.append(f"• {_esc(f)}")
    if r.ai_text:
        lines += ["", f"<b>🤖 {t('ai_verdict', lang)}</b>", _esc(r.ai_text)]
    else:
        lines.append(f"\n<i>{t('no_ai', lang)}</i>")
    lines += ["", f"<i>{t('disclaimer', lang)}</i>"]
    return "\n".join(lines)


def _bar(score: float) -> str:
    filled = int(round(score / 10))
    return "█" * filled + "░" * (10 - filled)
