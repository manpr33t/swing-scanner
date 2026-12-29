"""Price data: live (Yahoo Finance chart endpoint, no API key) or offline demo."""
from __future__ import annotations

import hashlib
import json
import math
import random
import urllib.request
from datetime import date, timedelta

from .indicators import Bar

CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=1y&interval=1d"


def fetch_bars(symbol: str, timeout: int = 20) -> list[Bar]:
    """Fetch ~1 year of daily bars. Raises on network/parse failure.

    Uses Yahoo Finance's public chart endpoint. It needs no key, but it is
    unofficial: respect its terms, cache politely, and expect occasional
    rate limits. `--demo` mode never touches the network.
    """
    url = CHART_URL.format(symbol=urllib.request.quote(symbol))
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 swing-scanner"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.load(resp)
    result = payload["chart"]["result"][0]
    stamps = result["timestamp"]
    quote = result["indicators"]["quote"][0]
    bars: list[Bar] = []
    for i, ts in enumerate(stamps):
        o, h, l, c, v = (quote[k][i] for k in ("open", "high", "low", "close", "volume"))
        if None in (o, h, l, c):
            continue
        bars.append(Bar(date.fromtimestamp(ts).isoformat(), float(o), float(h),
                        float(l), float(c), float(v or 0)))
    if len(bars) < 60:
        raise ValueError(f"only {len(bars)} bars returned for {symbol}")
    return bars


def demo_bars(symbol: str, days: int = 260) -> list[Bar]:
    """Deterministic synthetic series so a fresh clone runs offline in seconds."""
    seed = int(hashlib.sha256(symbol.encode()).hexdigest()[:8], 16)
    rng = random.Random(seed)
    drift = rng.uniform(-0.0006, 0.0016)          # some names trend, some don't
    price = rng.uniform(25, 220)
    start = date.today() - timedelta(days=days)
    bars: list[Bar] = []
    for i in range(days):
        shock = rng.gauss(drift, 0.016)
        open_ = price
        price = max(2.0, price * math.exp(shock))
        high = max(open_, price) * (1 + abs(rng.gauss(0, 0.004)))
        low = min(open_, price) * (1 - abs(rng.gauss(0, 0.004)))
        volume = rng.uniform(4e5, 2.5e6) * (1.6 if abs(shock) > 0.025 else 1.0)
        bars.append(Bar((start + timedelta(days=i)).isoformat(),
                        open_, high, low, price, volume))
    return bars
