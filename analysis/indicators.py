from __future__ import annotations

import numpy as np


def ema(values: np.ndarray, period: int) -> np.ndarray:
    if len(values) == 0:
        return values
    alpha = 2.0 / (period + 1)
    out = np.empty_like(values, dtype=float)
    out[0] = values[0]
    for i in range(1, len(values)):
        out[i] = alpha * values[i] + (1 - alpha) * out[i - 1]
    return out


def rsi(values: np.ndarray, period: int = 14) -> float:
    if len(values) < period + 1:
        return 50.0
    diffs = np.diff(values)
    gains = np.where(diffs > 0, diffs, 0.0)[-period:]
    losses = np.where(diffs < 0, -diffs, 0.0)[-period:]
    avg_gain = gains.mean()
    avg_loss = losses.mean()
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return float(100 - (100 / (1 + rs)))


def rsi_series(values: np.ndarray, period: int = 14) -> np.ndarray:
    if len(values) < period + 1:
        return np.full(len(values), 50.0)
    out = np.full(len(values), 50.0)
    for i in range(period, len(values)):
        out[i] = rsi(values[: i + 1], period)
    return out


def macd(values: np.ndarray, fast: int = 12, slow: int = 26, signal: int = 9) -> tuple[float, float, float]:
    if len(values) < slow + signal:
        return 0.0, 0.0, 0.0
    macd_line = ema(values, fast) - ema(values, slow)
    signal_line = ema(macd_line, signal)
    hist = macd_line - signal_line
    return float(macd_line[-1]), float(signal_line[-1]), float(hist[-1])


def atr(high: np.ndarray, low: np.ndarray, close: np.ndarray, period: int = 14) -> float:
    if len(close) < 2:
        return 0.0
    tr = np.maximum(high[1:] - low[1:], np.maximum(abs(high[1:] - close[:-1]), abs(low[1:] - close[:-1])))
    if len(tr) == 0:
        return 0.0
    return float(tr[-period:].mean())


def bollinger(values: np.ndarray, period: int = 20, mult: float = 2.0) -> tuple[float, float, float]:
    if len(values) < period:
        last = float(values[-1]) if len(values) else 0.0
        return last, last, last
    window = values[-period:]
    mid = float(window.mean())
    std = float(window.std())
    return mid, mid + mult * std, mid - mult * std


def sma(values: np.ndarray, period: int) -> float:
    if len(values) < period:
        return float(values.mean()) if len(values) else 0.0
    return float(values[-period:].mean())


def slope(values: np.ndarray, period: int = 20) -> float:
    if len(values) < 2:
        return 0.0
    window = values[-period:]
    x = np.arange(len(window))
    if len(window) < 2:
        return 0.0
    a = np.polyfit(x, window, 1)[0]
    norm = abs(window).mean() or 1.0
    return float(a / norm * 100)


def support_resistance(high: np.ndarray, low: np.ndarray, close: np.ndarray, lookback: int = 30) -> tuple[float, float]:
    highs = high[-lookback:]
    lows = low[-lookback:]
    res = float(highs.max())
    sup = float(lows.min())
    return sup, res


def candle_pattern(open_: np.ndarray, high: np.ndarray, low: np.ndarray, close: np.ndarray) -> str:
    if len(close) < 2:
        return "none"
    o, c = open_[-1], close[-1]
    po, pc = open_[-2], close[-2]
    body = abs(c - o)
    rng = high[-1] - low[-1] or 1e-9
    upper = high[-1] - max(c, o)
    lower = min(c, o) - low[-1]
    if body / rng < 0.1:
        return "doji_noise"
    if c > o and pc < po and c > po and o < pc:
        return "bullish_engulfing"
    if c < o and pc > po and c < po and o > pc:
        return "bearish_engulfing"
    if lower > body * 2 and upper < body:
        return "hammer"
    if upper > body * 2 and lower < body:
        return "shooting_star"
    return "none"
