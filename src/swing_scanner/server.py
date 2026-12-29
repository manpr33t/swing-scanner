"""Live server mode: background polling + interactive dashboard + JSON/SSE API.

Standard library only. The poller re-scores the watchlist on an interval,
keeps the latest snapshot in memory, and pushes updates to browsers over
Server-Sent Events. Binds to localhost by default.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import re
import threading
import time
from dataclasses import asdict, replace
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

from .data import demo_bars, fetch_bars
from .indicators import Bar
from .scoring import score_symbol

SYMBOL_RE = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,11}$")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Poller:
    """Owns the watchlist, refreshes scores on a thread, serves snapshots."""

    def __init__(self, symbols: list[str], *, demo: bool = False,
                 interval: float = 60.0, min_score: float = 70.0,
                 paper_log: Path | None = None):
        self.symbols = list(dict.fromkeys(s.upper() for s in symbols))
        self.demo = demo
        self.interval = interval
        self.min_score = min_score
        self.paper_log = paper_log
        self.paused = False
        self._lock = threading.Lock()
        self._cond = threading.Condition()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._version = 0
        self._snapshot: dict = {"updated_at": None, "demo": demo,
                                "interval": interval, "paused": False,
                                "symbols": self.symbols, "results": [],
                                "errors": []}
        self._demo_state: dict[str, list[Bar]] = {}
        self._rng = random.Random()

    # -- data ------------------------------------------------------------
    def _bars_for(self, symbol: str) -> list[Bar]:
        if not self.demo:
            return fetch_bars(symbol)
        if symbol not in self._demo_state:
            self._demo_state[symbol] = demo_bars(symbol)
            return self._demo_state[symbol]
        # Simulate a live tick: nudge the last bar so prices/scores move.
        bars = self._demo_state[symbol]
        last = bars[-1]
        close = max(2.0, last.close * math.exp(self._rng.gauss(0, 0.0035)))
        bars[-1] = replace(last, close=close,
                           high=max(last.high, close), low=min(last.low, close),
                           volume=last.volume * self._rng.uniform(0.9, 1.15))
        return bars

    def refresh(self) -> dict:
        """Fetch + score every symbol now; publish a new snapshot."""
        with self._lock:
            symbols = list(self.symbols)
            results, errors = [], []
            for symbol in symbols:
                try:
                    results.append(score_symbol(symbol, self._bars_for(symbol)))
                except Exception as exc:  # one bad ticker must not kill polling
                    errors.append({"symbol": symbol, "error": str(exc)})
            results.sort(key=lambda r: r.score, reverse=True)
            if self.paper_log is not None and results and not self.demo:
                from .cli import append_paper_log
                append_paper_log(results, self.paper_log, self.min_score)
            snapshot = {"updated_at": _now(), "demo": self.demo,
                        "interval": self.interval, "paused": self.paused,
                        "symbols": symbols,
                        "results": [asdict(r) for r in results],
                        "errors": errors}
            with self._cond:
                self._snapshot = snapshot
                self._version += 1
                self._cond.notify_all()
            return snapshot

    def snapshot(self) -> dict:
        with self._cond:
            return {**self._snapshot, "paused": self.paused,
                    "symbols": list(self.symbols)}

    def wait_for_update(self, since_version: int, timeout: float = 15.0) -> int:
        with self._cond:
            self._cond.wait_for(lambda: self._version != since_version
                                or self._stop.is_set(), timeout=timeout)
            return self._version

    @property
    def version(self) -> int:
        return self._version

    # -- watchlist -------------------------------------------------------
    def add_symbol(self, symbol: str) -> str:
        symbol = symbol.strip().upper()
        if not SYMBOL_RE.match(symbol):
            raise ValueError(f"invalid symbol: {symbol!r}")
        with self._lock:
            if symbol not in self.symbols:
                self.symbols.append(symbol)
        return symbol

    def remove_symbol(self, symbol: str) -> bool:
        symbol = symbol.strip().upper()
        with self._lock:
            if symbol in self.symbols:
                self.symbols.remove(symbol)
                self._demo_state.pop(symbol, None)
                return True
            return False

    def set_paused(self, paused: bool) -> None:
        self.paused = paused
        if not paused:
            self._wake.set()

    # -- thread ----------------------------------------------------------
    def start(self) -> None:
        self._thread = threading.Thread(target=self._loop, daemon=True,
                                        name="swing-poller")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        with self._cond:
            self._cond.notify_all()

    def _loop(self) -> None:
        while not self._stop.is_set():
            self._wake.wait(timeout=self.interval)
            self._wake.clear()
            if self._stop.is_set():
                break
            if not self.paused:
                self.refresh()

    def wake(self) -> None:
        self._wake.set()


def make_server(host: str, port: int, poller: Poller) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        server_version = "SwingScanner/0.2"

        def log_message(self, fmt, *args):  # keep the terminal readable
            pass

        def _json(self, obj, status: int = 200) -> None:
            body = json.dumps(obj).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _body(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            if length > 65536:
                raise ValueError("request body too large")
            raw = self.rfile.read(length) if length else b"{}"
            return json.loads(raw or b"{}")

        def do_GET(self):  # noqa: N802 (http.server API)
            path = urlparse(self.path).path
            if path == "/":
                body = LIVE_HTML.encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif path == "/api/scan":
                self._json(poller.snapshot())
            elif path == "/api/health":
                snap = poller.snapshot()
                self._json({"ok": True, "demo": poller.demo,
                            "symbols": len(poller.symbols),
                            "updated_at": snap["updated_at"]})
            elif path == "/api/events":
                self._events()
            else:
                self._json({"error": "not found"}, 404)

        def _events(self) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            version = -1
            try:
                while True:
                    version = poller.wait_for_update(version, timeout=15)
                    payload = json.dumps(poller.snapshot())
                    self.wfile.write(f"data: {payload}\n\n".encode())
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass  # browser tab closed; nothing to do

        def do_POST(self):  # noqa: N802
            path = urlparse(self.path).path
            try:
                if path == "/api/refresh":
                    self._json(poller.refresh())
                elif path == "/api/tickers":
                    symbol = poller.add_symbol(str(self._body().get("symbol", "")))
                    snap = poller.refresh()
                    self._json({"added": symbol, **snap}, 201)
                elif path == "/api/pause":
                    poller.set_paused(bool(self._body().get("paused", True)))
                    self._json(poller.snapshot())
                else:
                    self._json({"error": "not found"}, 404)
            except (ValueError, json.JSONDecodeError) as exc:
                self._json({"error": str(exc)}, 400)

        def do_DELETE(self):  # noqa: N802
            path = urlparse(self.path).path
            prefix = "/api/tickers/"
            if path.startswith(prefix):
                symbol = unquote(path[len(prefix):])
                if poller.remove_symbol(symbol):
                    self._json(poller.refresh())
                else:
                    self._json({"error": f"{symbol} not in watchlist"}, 404)
            else:
                self._json({"error": "not found"}, 404)

    return ThreadingHTTPServer((host, port), Handler)


def serve(argv: list[str] | None = None) -> int:
    from .cli import DEFAULT_WATCHLISTS, load_watchlist

    p = argparse.ArgumentParser(prog="swing-scanner serve",
                                description="Run the live polling dashboard server.")
    p.add_argument("--market", choices=["tsx", "us"], default="tsx")
    p.add_argument("--tickers", help="comma-separated symbols, overrides --market")
    p.add_argument("--demo", action="store_true",
                   help="offline synthetic data with simulated live ticks")
    p.add_argument("--host", default="127.0.0.1",
                   help="bind address (default localhost only)")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--interval", type=float, default=None,
                   help="seconds between polls (default 5 demo / 60 live)")
    p.add_argument("--min-score", type=float, default=70)
    p.add_argument("--paper-log", default="paper_trades.csv")
    p.add_argument("--no-paper-log", action="store_true")
    args = p.parse_args(argv)

    interval = args.interval if args.interval is not None else (5.0 if args.demo else 60.0)
    floor = 2.0 if args.demo else 15.0  # be polite to the data source
    if interval < floor:
        print(f"Interval clamped to {floor:g}s minimum for "
              f"{'demo' if args.demo else 'live'} mode.")
        interval = floor

    symbols = ([s.strip().upper() for s in args.tickers.split(",") if s.strip()]
               if args.tickers else load_watchlist(DEFAULT_WATCHLISTS[args.market]))
    poller = Poller(symbols, demo=args.demo, interval=interval,
                    min_score=args.min_score,
                    paper_log=None if args.no_paper_log else Path(args.paper_log))
    print(f"Scanning {len(symbols)} symbols ({'demo' if args.demo else 'live'})...")
    poller.refresh()
    poller.start()
    server = make_server(args.host, args.port, poller)
    print(f"Live dashboard: http://{args.host}:{args.port}  "
          f"(polling every {interval:g}s, Ctrl+C to stop)")
    if args.host not in ("127.0.0.1", "localhost"):
        print("Warning: bound beyond localhost — anyone who can reach this "
              "port can change the watchlist.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping.")
    finally:
        poller.stop()
        server.server_close()
    return 0


LIVE_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Swing Scanner — Live</title>
<style>
 body{font-family:system-ui,sans-serif;background:#0d1117;color:#e6edf3;margin:0;padding:24px}
 h1{margin:0} .sub{color:#8b949e;margin:4px 0 16px}
 .dot{display:inline-block;width:9px;height:9px;border-radius:50%;background:#2ea043;margin-right:6px}
 .dot.stale{background:#d29922} .dot.paused{background:#8b949e}
 .controls{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:18px}
 .controls input,.controls select,.controls button{background:#161b22;color:#e6edf3;
   border:1px solid #30363d;border-radius:8px;padding:8px 10px;font-size:14px}
 .controls button{cursor:pointer} .controls button:hover{border-color:#2ea043}
 .controls label{color:#8b949e;font-size:13px}
 .grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:16px}
 .card{background:#161b22;border:1px solid #30363d;border-radius:12px;padding:16px;position:relative}
 .card header{display:flex;justify-content:space-between;align-items:center}
 .card h2{margin:0;font-size:20px} .score{font-size:28px;font-weight:700;color:#2ea043}
 .score small{font-size:13px;color:#8b949e} .price{color:#8b949e}
 .price b{color:#e6edf3;font-size:17px}
 .up{color:#2ea043!important} .down{color:#d64545!important}
 .bar{display:flex;align-items:center;gap:8px;font-size:12px;margin:3px 0}
 .bar span{width:64px;color:#8b949e;text-transform:capitalize}
 .track{flex:1;height:8px;background:#21262d;border-radius:4px;overflow:hidden}
 .fill{height:100%;background:#2ea043;transition:width .5s}
 ul{padding-left:18px;color:#c9d1d9;font-size:14px}
 .levels{font-size:14px} .levels span{color:#8b949e}
 .remove{position:absolute;top:10px;right:10px;background:none;border:none;
   color:#8b949e;cursor:pointer;font-size:16px} .remove:hover{color:#d64545}
 .err{color:#d29922;font-size:13px} footer{color:#8b949e;font-size:13px;margin-top:24px}
</style></head><body>
<h1>Swing Scanner <span style="color:#2ea043">Live</span></h1>
<p class="sub"><span class="dot" id="dot"></span><span id="status">Connecting…</span></p>
<div class="controls">
  <form id="addForm"><input id="addInput" placeholder="Add ticker e.g. SHOP.TO"
    size="18" autocomplete="off"><button type="submit">Add</button></form>
  <input id="filter" placeholder="Filter symbols…" size="16">
  <label>Min score <input id="minScore" type="range" min="0" max="100" value="0">
    <b id="minScoreVal">0</b></label>
  <label>Sort <select id="sort">
    <option value="score">Score</option><option value="momentum_20d">Momentum</option>
    <option value="rsi">RSI</option><option value="volume_ratio">Volume</option>
    <option value="close">Price</option></select></label>
  <button id="refreshBtn">Refresh now</button>
  <button id="pauseBtn">Pause polling</button>
</div>
<div class="grid" id="grid"></div>
<p class="err" id="errors"></p>
<footer>Research tool only — not financial advice. Paper-trade before risking real money.</footer>
<script>
let snap = null, prevClose = {}, paused = false;
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"']/g, c =>
  ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

function spark(closes){
  if(!closes || closes.length < 2) return '';
  const w=220,h=56,lo=Math.min(...closes),hi=Math.max(...closes),span=(hi-lo)||1;
  const pts = closes.map((c,i)=>
    `${(i/(closes.length-1)*w).toFixed(1)},${(h-(c-lo)/span*(h-6)-3).toFixed(1)}`).join(' ');
  const col = closes[closes.length-1] >= closes[0] ? '#2ea043' : '#d64545';
  return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}">
    <polyline fill="none" stroke="${col}" stroke-width="2" points="${pts}"/></svg>`;
}
function card(r, rank){
  const prev = prevClose[r.symbol];
  const cls = prev == null || prev === r.close ? '' : (r.close > prev ? 'up' : 'down');
  const arrow = cls === 'up' ? ' ▲' : cls === 'down' ? ' ▼' : '';
  const caps = {trend:40, momentum:25, rsi:20, volume:15};
  const bars = Object.entries(r.breakdown).map(([k,v]) =>
    `<div class="bar"><span>${k}</span><div class="track">
     <div class="fill" style="width:${v/caps[k]*100}%"></div></div><b>${v}</b></div>`).join('');
  const reasons = (r.reasons.length ? r.reasons : ['No strong signals'])
    .map(x => `<li>${esc(x)}</li>`).join('');
  return `<article class="card">
    <button class="remove" title="Remove" onclick="removeTicker('${esc(r.symbol)}')">✕</button>
    <header><h2>#${rank} ${esc(r.symbol)}</h2>
      <div class="score">${r.score}<small>/100</small></div></header>
    <p class="price"><b class="${cls}">${r.close.toFixed(2)}${arrow}</b>
      · RSI ${r.rsi ?? '—'} · 20d ${r.momentum_20d ?? '—'}% · vol ${r.volume_ratio ?? '—'}x</p>
    ${spark(r.closes)}${bars}<ul>${reasons}</ul>
    <p class="levels">Entry ${r.entry_low.toFixed(2)}–${r.entry_high.toFixed(2)} ·
      Stop ${r.stop.toFixed(2)} · Target ${r.target.toFixed(2)} <span>(ATR-based, 2:1)</span></p>
  </article>`;
}
function render(){
  if(!snap) return;
  paused = snap.paused;
  $('pauseBtn').textContent = paused ? 'Resume polling' : 'Pause polling';
  const age = snap.updated_at ? (Date.now() - Date.parse(snap.updated_at))/1000 : 9999;
  $('dot').className = 'dot' + (paused ? ' paused' : age > snap.interval*2.5 ? ' stale' : '');
  $('status').textContent =
    `${snap.demo ? 'Demo data · ' : ''}${snap.symbols.length} symbols · ` +
    `polling every ${snap.interval}s · updated ` +
    (snap.updated_at ? new Date(snap.updated_at).toLocaleTimeString() : '…') +
    (paused ? ' · paused' : '');
  const q = $('filter').value.toUpperCase(), min = +$('minScore').value;
  $('minScoreVal').textContent = min;
  const key = $('sort').value;
  const rows = snap.results
    .filter(r => r.symbol.includes(q) && r.score >= min)
    .sort((a,b) => (b[key] ?? -1e9) - (a[key] ?? -1e9));
  $('grid').innerHTML = rows.map((r,i) => card(r, i+1)).join('')
    || '<p style="color:#8b949e">No symbols match. Add a ticker above.</p>';
  rows.forEach(r => prevClose[r.symbol] = r.close);
  $('errors').textContent = snap.errors.length
    ? 'Skipped: ' + snap.errors.map(e => e.symbol).join(', ') : '';
}
async function removeTicker(sym){
  const res = await fetch('/api/tickers/' + encodeURIComponent(sym), {method:'DELETE'});
  if(res.ok){ snap = await res.json(); render(); }
}
$('addForm').onsubmit = async e => {
  e.preventDefault();
  const symbol = $('addInput').value.trim();
  if(!symbol) return;
  const res = await fetch('/api/tickers', {method:'POST',
    headers:{'Content-Type':'application/json'}, body: JSON.stringify({symbol})});
  if(res.ok){ snap = await res.json(); $('addInput').value=''; render(); }
  else alert((await res.json()).error || 'Could not add ticker');
};
$('refreshBtn').onclick = async () => {
  $('refreshBtn').textContent = 'Refreshing…';
  snap = await (await fetch('/api/refresh', {method:'POST'})).json();
  $('refreshBtn').textContent = 'Refresh now'; render();
};
$('pauseBtn').onclick = async () => {
  snap = await (await fetch('/api/pause', {method:'POST',
    headers:{'Content-Type':'application/json'},
    body: JSON.stringify({paused: !paused})})).json();
  render();
};
['filter','minScore','sort'].forEach(id => $(id).oninput = render);

const events = new EventSource('/api/events');
events.onmessage = e => { snap = JSON.parse(e.data); render(); };
events.onerror = () => {  // fallback: plain polling if SSE drops
  setInterval(async () => {
    try { snap = await (await fetch('/api/scan')).json(); render(); } catch(_){}
  }, 10000);
};
setInterval(render, 5000);  // keep the freshness dot honest
</script></body></html>
"""
