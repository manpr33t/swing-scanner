"""Self-contained HTML dashboard (inline CSS/SVG, works offline, no JS deps)."""
from __future__ import annotations

import html
from datetime import date

from .scoring import ScanResult


def _sparkline(closes: list[float], width: int = 220, height: int = 56) -> str:
    if len(closes) < 2:
        return ""
    lo, hi = min(closes), max(closes)
    span = (hi - lo) or 1.0
    pts = " ".join(
        f"{i / (len(closes) - 1) * width:.1f},{height - (c - lo) / span * (height - 6) - 3:.1f}"
        for i, c in enumerate(closes))
    colour = "#2ea043" if closes[-1] >= closes[0] else "#d64545"
    return (f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}">'
            f'<polyline fill="none" stroke="{colour}" stroke-width="2" points="{pts}"/></svg>')


def _card(r: ScanResult, rank: int) -> str:
    reasons = "".join(f"<li>{html.escape(x)}</li>" for x in r.reasons) or "<li>No strong signals</li>"
    bars = "".join(
        f'<div class="bar"><span>{k}</span><div class="track">'
        f'<div class="fill" style="width:{v / cap * 100:.0f}%"></div></div><b>{v:g}</b></div>'
        for (k, v), cap in zip(r.breakdown.items(), (40, 25, 20, 15)))
    return f"""<article class="card">
  <header><h2>#{rank} {html.escape(r.symbol)}</h2><div class="score">{r.score:g}<small>/100</small></div></header>
  <p class="price">{r.close:,.2f} &middot; RSI {r.rsi if r.rsi is not None else '—'}
     &middot; 20d {r.momentum_20d if r.momentum_20d is not None else '—'}%
     &middot; vol {r.volume_ratio if r.volume_ratio is not None else '—'}x</p>
  {_sparkline(r.closes)}
  {bars}
  <ul>{reasons}</ul>
  <p class="levels">Entry {r.entry_low:,.2f}–{r.entry_high:,.2f} &middot;
     Stop {r.stop:,.2f} &middot; Target {r.target:,.2f} <span>(ATR-based, 2:1)</span></p>
</article>"""


def render_html(results: list[ScanResult], *, demo: bool = False) -> str:
    cards = "\n".join(_card(r, i + 1) for i, r in enumerate(results))
    banner = '<p class="demo">Demo mode — synthetic data, not real prices.</p>' if demo else ""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Swing Scanner — {date.today().isoformat()}</title>
<style>
 body{{font-family:system-ui,sans-serif;background:#0d1117;color:#e6edf3;margin:0;padding:24px}}
 h1{{margin:0 0 4px}} .sub{{color:#8b949e;margin:0 0 20px}} .demo{{color:#d29922}}
 .grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:16px}}
 .card{{background:#161b22;border:1px solid #30363d;border-radius:12px;padding:16px}}
 .card header{{display:flex;justify-content:space-between;align-items:center}}
 .card h2{{margin:0;font-size:20px}} .score{{font-size:28px;font-weight:700;color:#2ea043}}
 .score small{{font-size:13px;color:#8b949e}} .price{{color:#8b949e}}
 .bar{{display:flex;align-items:center;gap:8px;font-size:12px;margin:3px 0}}
 .bar span{{width:64px;color:#8b949e;text-transform:capitalize}}
 .track{{flex:1;height:8px;background:#21262d;border-radius:4px;overflow:hidden}}
 .fill{{height:100%;background:#2ea043}} ul{{padding-left:18px;color:#c9d1d9;font-size:14px}}
 .levels{{font-size:14px}} .levels span{{color:#8b949e}}
 footer{{color:#8b949e;font-size:13px;margin-top:24px}}
</style></head><body>
<h1>Swing Scanner</h1>
<p class="sub">Ranked 1–4 week swing candidates &middot; {date.today().isoformat()}</p>
{banner}
<div class="grid">{cards}</div>
<footer>Research tool only — not financial advice. Scores are rules-based and
explainable; paper-trade before risking real money.</footer>
</body></html>
"""
