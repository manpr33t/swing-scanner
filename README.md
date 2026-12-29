# Swing Scanner

**Clone it, run one command, get a ranked swing-trade dashboard — TSX + US, no API key, no dependencies.**

![CI](https://github.com/manpr33t/swing-scanner/actions/workflows/ci.yml/badge.svg)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![No dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)

Swing Scanner scores liquid stocks 0–100 for 1–4 week swing setups using
explainable rules (trend, momentum, RSI, volume), suggests ATR-based
entry/stop/target levels, renders a self-contained HTML dashboard, and logs
top ideas to a paper-trading CSV so you can test the strategy before risking
real money.

## Quickstart (30 seconds)

```bash
git clone https://github.com/manpr33t/swing-scanner.git
cd swing-scanner
python scan.py serve --demo  # live dashboard, offline demo data with simulated ticks
python scan.py serve         # live TSX dashboard, polling every 60s
```

Then open http://127.0.0.1:8000 — prices, scores and sparklines update in
place as the server polls, no page refresh. That's it — Python 3.10+ standard
library only, nothing to `pip install`.

Prefer a one-shot report instead of a server?

```bash
python scan.py --market tsx  # writes report.html + scan.csv, then exits
```

Scan your own tickers:

```bash
python scan.py --tickers SHOP.TO,RY.TO,AAPL,NVDA --top 5
```

## Live mode

`python scan.py serve` runs a small local server (localhost only by default):

- **Polling:** re-scores the watchlist every `--interval` seconds
  (default 60 live / 5 demo; live minimum 15 to respect the data source)
- **Push updates:** browsers subscribe over Server-Sent Events, so cards,
  prices (with ▲/▼ flashes) and scores update without refreshing
- **Interactive:** add/remove tickers from the page, filter, set a minimum
  score, sort by score/momentum/RSI/volume/price, pause/resume polling,
  or force a refresh
- **API:** `GET /api/scan`, `GET /api/health`, `GET /api/events` (SSE),
  `POST /api/tickers`, `DELETE /api/tickers/<symbol>`, `POST /api/refresh`,
  `POST /api/pause` — handy for your own scripts and notebooks
- Paper trades scoring ≥ `--min-score` are still logged to
  `paper_trades.csv` (deduped by date + symbol; `--no-paper-log` to disable)

```bash
python scan.py serve --market us --interval 30 --port 8000
python scan.py serve --tickers SHOP.TO,RY.TO,AAPL   # your own list
```

## What you get

| Output | What it is |
|---|---|
| `report.html` | Visual dashboard: ranked cards, sparklines, score breakdowns, levels |
| `scan.csv` | The same ranking as data, for spreadsheets/notebooks |
| `paper_trades.csv` | Append-only log of ideas scoring ≥ 70 (deduped by date + symbol) |

## How the score works

Every point is traceable to a rule — no black box:

| Component | Points | Rule |
|---|---|---|
| Trend | 40 | Price above 20/50-day averages, 20-day above 50-day; penalty below the 200-day |
| Momentum | 25 | 20-session return, capped so one spike can't max the score |
| RSI | 20 | Sweet spot 50–68 (strong, not overbought); penalises RSI > 75 chase risk |
| Volume | 15 | Latest volume vs. its 20-day average |

Entry zone, stop (1.5× ATR) and target (3× ATR, a 2:1 reward-to-risk) come
from the Average True Range, so levels scale with each stock's volatility.

## Make it yours

- **Watchlists:** edit `config/watchlist_tsx.txt` / `config/watchlist_us.txt`
  (one Yahoo symbol per line, e.g. `SHOP.TO`, `AAPL`).
- **Paper-trade threshold:** `--min-score 75` to be pickier.
- **Daily automation:** fork the repo and enable GitHub Actions — the included
  `daily-scan` workflow runs every weekday morning and uploads the dashboard
  as an artifact. No server needed.

## Data source

Live prices come from Yahoo Finance's public chart endpoint (no key required).
It's unofficial, so expect occasional rate limits; a failed ticker is skipped,
never fatal. `--demo` mode is fully offline and deterministic, which also
makes it ideal for tests and screenshots.

## Development

```bash
python -m unittest discover -s tests -v   # 7 tests, stdlib only
pip install -e .                          # optional: installs `swing-scanner` command
```

```
scan.py                  zero-install entry point
src/swing_scanner/
  indicators.py          SMA, RSI, ATR, momentum, volume ratio
  scoring.py             explainable 0–100 score + ATR levels
  data.py                live fetch + deterministic demo data
  report.py              self-contained HTML dashboard (one-shot)
  server.py              live polling server, SSE push, JSON API, live UI
  cli.py                 arguments, CSV + paper-log writing
config/                  TSX / US watchlists
tests/                   unit tests
.github/workflows/       CI + scheduled daily scan
```

## Roadmap

- [ ] Backtest mode: replay the score over history, report hit rate vs. index
- [ ] Paper-portfolio tracker: mark open paper trades to market, equity curve
- [ ] More markets (LSE, ASX) via watchlist files
- [ ] Optional alerts (email / Telegram) when a score crosses your threshold

## Disclaimer

Research and education only — **not financial advice**. Rules-based scores
describe the recent past; they don't predict returns. Paper-trade first,
size positions sensibly, and do your own research.

## License

MIT — see [LICENSE](LICENSE). Contributions welcome; see
[CONTRIBUTING.md](CONTRIBUTING.md).
