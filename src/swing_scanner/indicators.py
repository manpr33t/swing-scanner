"""Pure technical-indicator helpers. No third-party dependencies."""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Bar:
    date: str
    open: float
    high: float
    low: float
    close: float
    volume: float


def sma(values: list[float], period: int) -> float | None:
    if period <= 0 or len(values) < period:
        return None
    return sum(values[-period:]) / period


def rsi(closes: list[float], period: int = 14) -> float | None:
    """Wilder-style RSI using a simple average of the last `period` moves."""
    if len(closes) <= period:
        return None
    gains, losses = [], []
    for prev, cur in zip(closes[-period - 1:-1], closes[-period:]):
        change = cur - prev
        gains.append(max(change, 0.0))
        losses.append(max(-change, 0.0))
    avg_gain, avg_loss = sum(gains) / period, sum(losses) / period
    if avg_loss == 0:
        return 100.0 if avg_gain > 0 else 50.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def atr(bars: list[Bar], period: int = 14) -> float | None:
    if len(bars) <= period:
        return None
    ranges = []
    for prev, cur in zip(bars[-period - 1:-1], bars[-period:]):
        ranges.append(max(cur.high - cur.low,
                          abs(cur.high - prev.close),
                          abs(cur.low - prev.close)))
    return sum(ranges) / period


def pct_change(values: list[float], lookback: int) -> float | None:
    if len(values) <= lookback or values[-lookback - 1] == 0:
        return None
    return (values[-1] / values[-lookback - 1] - 1.0) * 100.0


def volume_ratio(bars: list[Bar], period: int = 20) -> float | None:
    if len(bars) <= period:
        return None
    baseline = sum(b.volume for b in bars[-period - 1:-1]) / period
    if baseline <= 0 or not math.isfinite(baseline):
        return None
    return bars[-1].volume / baseline
