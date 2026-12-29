"""Explainable 0-100 swing score. Every point can be traced to a rule."""
from __future__ import annotations

from dataclasses import dataclass, field

from .indicators import Bar, atr, pct_change, rsi, sma, volume_ratio


@dataclass
class ScanResult:
    symbol: str
    close: float
    score: float
    breakdown: dict[str, float]
    reasons: list[str] = field(default_factory=list)
    rsi: float | None = None
    momentum_20d: float | None = None
    volume_ratio: float | None = None
    entry_low: float = 0.0
    entry_high: float = 0.0
    stop: float = 0.0
    target: float = 0.0
    closes: list[float] = field(default_factory=list)


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def score_symbol(symbol: str, bars: list[Bar]) -> ScanResult:
    closes = [b.close for b in bars]
    close = closes[-1]
    sma20, sma50, sma200 = sma(closes, 20), sma(closes, 50), sma(closes, 200)
    r = rsi(closes)
    mom = pct_change(closes, 20)
    vr = volume_ratio(bars)
    a = atr(bars) or close * 0.02

    breakdown: dict[str, float] = {}
    reasons: list[str] = []

    # Trend (40 pts): price above rising short/medium averages.
    trend = 0.0
    if sma20 and close > sma20:
        trend += 15; reasons.append("above 20-day average")
    if sma50 and close > sma50:
        trend += 15; reasons.append("above 50-day average")
    if sma20 and sma50 and sma20 > sma50:
        trend += 10; reasons.append("20-day above 50-day (uptrend structure)")
    if sma200 and close < sma200:
        trend -= 10; reasons.append("below 200-day average (long-term caution)")
    breakdown["trend"] = _clamp(trend, 0, 40)

    # Momentum (25 pts): 20-day return, capped so one spike can't max the score.
    breakdown["momentum"] = _clamp(12.5 + (mom or 0) * 1.25, 0, 25)
    if mom is not None and mom > 5:
        reasons.append(f"+{mom:.1f}% over 20 sessions")

    # RSI sweet spot (20 pts): strong but not stretched.
    if r is None:
        breakdown["rsi"] = 10.0
    elif 50 <= r <= 68:
        breakdown["rsi"] = 20.0; reasons.append(f"RSI {r:.0f} (strong, not overbought)")
    elif 40 <= r < 50 or 68 < r <= 75:
        breakdown["rsi"] = 12.0
    elif r > 75:
        breakdown["rsi"] = 4.0; reasons.append(f"RSI {r:.0f} (overbought — chase risk)")
    else:
        breakdown["rsi"] = 6.0

    # Volume confirmation (15 pts).
    breakdown["volume"] = _clamp(7.5 + ((vr or 1.0) - 1.0) * 10, 0, 15)
    if vr and vr >= 1.4:
        reasons.append(f"volume {vr:.1f}x its 20-day average")

    score = round(sum(breakdown.values()), 1)
    return ScanResult(
        symbol=symbol, close=round(close, 2), score=score,
        breakdown={k: round(v, 1) for k, v in breakdown.items()},
        reasons=reasons, rsi=round(r, 1) if r else None,
        momentum_20d=round(mom, 2) if mom is not None else None,
        volume_ratio=round(vr, 2) if vr else None,
        entry_low=round(close - 0.5 * a, 2), entry_high=round(close + 0.25 * a, 2),
        stop=round(close - 1.5 * a, 2), target=round(close + 3.0 * a, 2),
        closes=closes[-60:],
    )
