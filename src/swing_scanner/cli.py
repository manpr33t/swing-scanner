"""Command-line entry point: scan, rank, report, paper-log."""
from __future__ import annotations

import argparse
import csv
import sys
from datetime import date
from pathlib import Path

from .data import demo_bars, fetch_bars
from .report import render_html
from .scoring import ScanResult, score_symbol

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_WATCHLISTS = {"tsx": ROOT / "config" / "watchlist_tsx.txt",
                      "us": ROOT / "config" / "watchlist_us.txt"}


def load_watchlist(path: Path) -> list[str]:
    return [line.strip().upper() for line in path.read_text().splitlines()
            if line.strip() and not line.strip().startswith("#")]


def write_csv(results: list[ScanResult], path: Path) -> None:
    with path.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["date", "symbol", "close", "score", "rsi", "momentum_20d_pct",
                    "volume_ratio", "entry_low", "entry_high", "stop", "target"])
        for r in results:
            w.writerow([date.today().isoformat(), r.symbol, r.close, r.score, r.rsi,
                        r.momentum_20d, r.volume_ratio, r.entry_low, r.entry_high,
                        r.stop, r.target])


def append_paper_log(results: list[ScanResult], path: Path, min_score: float) -> int:
    """Log top ideas as paper trades; deduped by date+symbol so reruns are safe."""
    seen: set[tuple[str, str]] = set()
    if path.exists():
        with path.open(newline="") as fh:
            seen = {(row["date"], row["symbol"]) for row in csv.DictReader(fh)}
    added = 0
    new_file = not path.exists()
    with path.open("a", newline="") as fh:
        w = csv.writer(fh)
        if new_file:
            w.writerow(["date", "symbol", "entry", "stop", "target", "score", "status"])
        for r in results:
            key = (date.today().isoformat(), r.symbol)
            if r.score >= min_score and key not in seen:
                w.writerow([key[0], r.symbol, r.close, r.stop, r.target, r.score, "open"])
                added += 1
    return added


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "serve":
        from .server import serve
        return serve(argv[1:])
    p = argparse.ArgumentParser(prog="swing-scanner",
                                description="Rank swing-trade candidates and build a dashboard.")
    p.add_argument("--market", choices=["tsx", "us"], default="tsx")
    p.add_argument("--tickers", help="comma-separated symbols, overrides --market watchlist")
    p.add_argument("--demo", action="store_true", help="offline synthetic data (instant first run)")
    p.add_argument("--top", type=int, default=10)
    p.add_argument("--min-score", type=float, default=70,
                   help="minimum score to log as a paper trade (default 70)")
    p.add_argument("--out", default="report.html")
    p.add_argument("--csv", default="scan.csv")
    p.add_argument("--paper-log", default="paper_trades.csv")
    args = p.parse_args(argv)

    symbols = ([s.strip().upper() for s in args.tickers.split(",") if s.strip()]
               if args.tickers else load_watchlist(DEFAULT_WATCHLISTS[args.market]))

    results: list[ScanResult] = []
    for symbol in symbols:
        try:
            bars = demo_bars(symbol) if args.demo else fetch_bars(symbol)
            results.append(score_symbol(symbol, bars))
        except Exception as exc:  # one bad ticker must not kill the scan
            print(f"skip {symbol}: {exc}", file=sys.stderr)
    if not results:
        print("No symbols could be scanned. Try --demo to verify your setup.", file=sys.stderr)
        return 1

    results.sort(key=lambda r: r.score, reverse=True)
    results = results[:args.top]
    Path(args.out).write_text(render_html(results, demo=args.demo))
    write_csv(results, Path(args.csv))
    added = append_paper_log(results, Path(args.paper_log), args.min_score)

    for r in results:
        print(f"{r.symbol:12s} score {r.score:5.1f}  close {r.close:>9,.2f}  "
              f"stop {r.stop:,.2f}  target {r.target:,.2f}")
    print(f"\nDashboard: {args.out}   CSV: {args.csv}   "
          f"New paper trades logged: {added} ({args.paper_log})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
