# Contributing

Thanks for helping improve Swing Scanner!

1. Fork the repo and create a branch: `git checkout -b my-change`
2. Keep it dependency-free (Python standard library only) — that's the
   project's core promise: clone and run.
3. Add or update tests in `tests/`, then run:
   `python -m unittest discover -s tests -v`
4. Verify the offline path still works: `python scan.py --demo`
5. Open a pull request describing what changed and why.

Good first contributions: new watchlists for other exchanges, extra
indicators with tests, dashboard polish, backtest mode (see Roadmap).
