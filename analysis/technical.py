from __future__ import annotations

from dataclasses import dataclass, field

from analysis import indicators as ind
from services.prices import Series


@dataclass
class TFAnalysis:
    tf: str
    bias: float  # -1..1
    detail: list[str] = field(default_factory=list)
    rsi: float = 50.0
    macd_hist: float = 0.0
    atr: float = 0.0
    close: float = 0.0
    ema_fast: float = 0.0
    ema_slow: float = 0.0
    ema_trend: float = 0.0
    bucketed: float = 0.0
    bucket_high: float = 0.0
    bucket_low: float = 0.0
    support: float = 0.0
    resistance: float = 0.0
    pattern: str = "none"


def analyze_series(s: Series) -> TFAnalysis:
    o, h, l, c, v = s.arrays()
    if len(c) < 30:
        return TFAnalysis(tf=s.tf, bias=0.0, close=float(c[-1]) if len(c) else 0.0)

    e20 = ind.ema(c, 20)
    e50 = ind.ema(c, 50)
    e200 = ind.ema(c, min(200, len(c) - 1)) if len(c) > 60 else ind.ema(c, 50)
    rsi_v = ind.rsi(c, 14)
    macd_l, macd_s, macd_h = ind.macd(c)
    atr_v = ind.atr(h, l, c)
    mid, high_b, low_b = ind.bollinger(c)
    sup, res = ind.support_resistance(h, l, c)
    pat = ind.candle_pattern(o, h, l, c)

    close = float(c[-1])
    score = 0.0
    detail: list[str] = []

    # Trend structure
    if e20[-1] > e50[-1]:
        score += 0.25
        detail.append("EMA20 > EMA50 (uptrend)")
    else:
        score -= 0.25
        detail.append("EMA20 < EMA50 (downtrend)")

    if close > e200[-1]:
        score += 0.15
        detail.append("Price > EMA200")
    else:
        score -= 0.15
        detail.append("Price < EMA200")

    # Trend slope of EMA50
    sl = ind.slope(e50, 20)
    score += max(-0.2, min(0.2, sl * 4))

    # RSI
    if rsi_v >= 70:
        score -= 0.15
        detail.append(f"RSI {rsi_v:.1f} overbought (risk pullback)")
    elif rsi_v <= 30:
        score += 0.15
        detail.append(f"RSI {rsi_v:.1f} oversold (risk rebound)")
    elif rsi_v > 55:
        score += 0.1
        detail.append(f"RSI {rsi_v:.1f} bullish momentum")
    elif rsi_v < 45:
        score -= 0.1
        detail.append(f"RSI {rsi_v:.1f} bearish momentum")

    # MACD histogram
    if macd_h > 0:
        score += 0.12
        detail.append("MACD histogram positif")
    else:
        score -= 0.12
        detail.append("MACD histogram negatif")

    # Price vs middle band
    if close < low_b:
        score += 0.08
        detail.append("Harga di bawah lower Bollinger (oversold ekstrem)")
    elif close > high_b:
        score -= 0.08
        detail.append("Harga di atas upper Bollinger (overbought ekstrem)")

    # Candle pattern
    if pat in ("bullish_engulfing", "hammer"):
        score += 0.08
        detail.append(f"Pola candle: {pat}")
    elif pat in ("bearish_engulfing", "shooting_star"):
        score -= 0.08
        detail.append(f"Pola candle: {pat}")

    score = max(-1.0, min(1.0, score))
    return TFAnalysis(
        tf=s.tf,
        bias=score,
        detail=detail,
        rsi=rsi_v,
        macd_hist=macd_h,
        atr=atr_v,
        close=close,
        ema_fast=float(e20[-1]),
        ema_slow=float(e50[-1]),
        ema_trend=float(e200[-1]),
        bucketed=mid,
        bucket_high=high_b,
        bucket_low=low_b,
        support=sup,
        resistance=res,
        pattern=pat,
    )


# Weight by timeframe: higher TF = more weight
TF_WEIGHTS = {"W1": 0.28, "D1": 0.30, "H4": 0.22, "H1": 0.14, "M15": 0.06}


def aggregate(analyses: dict[str, TFAnalysis]) -> tuple[float, float, list[str]]:
    """Return (bias -1..1, agreement 0..1, notes)."""
    total_w = 0.0
    score = 0.0
    signed: list[float] = []
    for tf, a in analyses.items():
        w = TF_WEIGHTS.get(tf, 0.1)
        score += a.bias * w
        total_w += w
        signed.append(a.bias)
    if total_w == 0:
        return 0.0, 0.0, []
    bias = score / total_w
    # Agreement = how consistently TFs point the same direction
    if not signed:
        agreement = 0.0
    else:
        same_dir = sum(1 for s in signed if (s >= 0) == (bias >= 0) and abs(s) > 0.05)
        agreement = same_dir / len(signed)
    return max(-1.0, min(1.0, bias)), agreement, []
