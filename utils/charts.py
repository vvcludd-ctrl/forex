from __future__ import annotations

import io
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from analysis.indicators import ema, rsi_series
from services.prices import Series

BG = (13, 17, 23)
PANEL = (20, 25, 33)
GRID = (38, 45, 56)
TEXT = (230, 237, 243)
MUTED = (139, 148, 158)
GREEN = (38, 200, 120)
RED = (240, 72, 82)
BLUE = (88, 166, 255)
AMBER = (240, 180, 60)
PURPLE = (170, 120, 240)

W, H = 1000, 680


def _font(size: int, bold: bool = False):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    for c in candidates:
        try:
            return ImageFont.truetype(c, size)
        except OSError:
            continue
    return ImageFont.load_default()


def render_chart(series: Series, name: str, tf: str) -> bytes:
    candles = series.candles[-140:]
    if len(candles) < 5:
        raise ValueError("not enough candles")

    opens = np.array([c.open for c in candles])
    highs = np.array([c.high for c in candles])
    lows = np.array([c.low for c in candles])
    closes = np.array([c.close for c in candles])
    vols = np.array([c.volume for c in candles])

    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    f_title = _font(24, bold=True)
    f_sub = _font(14)
    f_small = _font(12)
    f_tiny = _font(11)

    # header
    d.text((24, 16), f"{name}  ·  {tf}", font=f_title, fill=TEXT)
    d.text((24, 46), f"Source: {series.source}   Last: {closes[-1]:.5f}   Candles: {len(candles)}",
           font=f_sub, fill=MUTED)

    # layout panes
    left, right = 78, W - 24
    price_top, price_bot = 84, 400
    vol_top, vol_bot = 420, 480
    rsi_top, rsi_bot = 500, 600
    pw = right - left

    def x_of(i: int) -> float:
        return left + i / max(1, len(candles) - 1) * pw

    # ---- price pane ----
    pmin, pmax = lows.min(), highs.max()
    pad = (pmax - pmin) * 0.06 or 1e-6
    pmin -= pad
    pmax += pad
    ph = price_bot - price_top

    def y_price(p: float) -> float:
        return price_top + (pmax - p) / (pmax - pmin) * ph

    for i in range(5):
        yy = price_top + i / 4 * ph
        d.line([(left, yy), (right, yy)], fill=GRID)
        price = pmax - i / 4 * (pmax - pmin)
        d.text((6, yy - 7), f"{price:.5f}", font=f_tiny, fill=MUTED)

    cw = max(2, pw / len(candles) * 0.62)
    for i, c in enumerate(candles):
        x = x_of(i)
        color = GREEN if c.close >= c.open else RED
        d.line([(x, y_price(c.high)), (x, y_price(c.low))], fill=color, width=1)
        y1, y2 = y_price(max(c.open, c.close)), y_price(min(c.open, c.close))
        d.rectangle([x - cw / 2, y1, x + cw / 2, max(y2, y1 + 1)], fill=color)

    # EMA overlays
    for period, color, label in ((20, BLUE, "EMA20"), (50, AMBER, "EMA50")):
        if len(closes) > period:
            e = ema(closes, period)
            pts = [(x_of(i), y_price(e[i])) for i in range(len(candles))]
            d.line(pts, fill=color, width=1)
            d.text((right - 66, price_top + (2 if period == 20 else 16)), label, font=f_tiny, fill=color)

    # last price marker
    lp = y_price(closes[-1])
    d.line([(left, lp), (right, lp)], fill=(90, 98, 110), width=1)
    d.rectangle([right - 68, lp - 8, right + 2, lp + 8], fill=GREEN if closes[-1] >= opens[-1] else RED)
    d.text((right - 64, lp - 7), f"{closes[-1]:.5f}", font=f_tiny, fill=BG)

    # ---- volume pane ----
    d.text((left, vol_top - 14), "Volume", font=f_tiny, fill=MUTED)
    vmax = vols.max() if len(vols) and vols.max() > 0 else 1
    vh = vol_bot - vol_top
    for i, v in enumerate(vols):
        x = x_of(i)
        color = (GREEN if candles[i].close >= candles[i].open else RED)
        bar_h = (v / vmax) * vh if vmax else 0
        d.line([(x, vol_bot), (x, vol_bot - bar_h)], fill=color, width=max(1, int(cw)))

    # ---- RSI pane ----
    d.text((left, rsi_top - 14), "RSI(14)", font=f_tiny, fill=MUTED)
    rh = rsi_bot - rsi_top

    def y_rsi(v: float) -> float:
        return rsi_top + (100 - v) / 100 * rh

    for level, col in ((70, RED), (30, GREEN), (50, GRID)):
        yy = y_rsi(level)
        d.line([(left, yy), (right, yy)], fill=col if level != 50 else GRID, width=1)
        if level != 50:
            d.text((right + 4, yy - 6), str(level), font=f_tiny, fill=col)
    rsi_v = rsi_series(closes, 14)
    pts = [(x_of(i), y_rsi(float(rsi_v[i]))) for i in range(len(candles))]
    d.line(pts, fill=PURPLE, width=2)

    # footer summary
    change = (closes[-1] - closes[0]) / closes[0] * 100 if closes[0] else 0
    col = GREEN if change >= 0 else RED
    d.text((24, H - 60), f"Change over window: {change:+.2f}%", font=f_sub, fill=col)
    rsi_now = float(rsi_v[-1])
    rsi_state = "overbought" if rsi_now >= 70 else "oversold" if rsi_now <= 30 else "neutral"
    d.text((24, H - 40), f"RSI now: {rsi_now:.1f} ({rsi_state})", font=f_sub, fill=MUTED)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def render_sparkline(closes: list[float], width: int = 60) -> str:
    if not closes:
        return ""
    blocks = "▁▂▃▄▅▆▇█"
    lo, hi = min(closes), max(closes)
    if hi == lo:
        return blocks[3] * min(len(closes), width)
    return "".join(blocks[int((v - lo) / (hi - lo) * 7)] for v in closes[-width:])


def render_progress(steps_done: int, total: int, label: str = "") -> str:
    filled = int(steps_done / total * 10) if total else 0
    bar = "█" * filled + "░" * (10 - filled)
    return f"{bar} {steps_done}/{total} {label}"
