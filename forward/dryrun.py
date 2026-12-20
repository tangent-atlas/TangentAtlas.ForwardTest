"""The dry run: the Joe 20 by Size at 18% and the Joe 100 by Quality at 18% run by their own code from the close of December 16 to the close
of December 30, 2026, to find faults before the record starts. **Not part of the record.**

    python -m forward.dryrun daily      # start both (the first time) and bring them up to the latest close, to December 30

Each model runs exactly as it will from December 31, with four differences, all set here and nowhere else:
- it starts at the close of DRY_START, not of December 31, after the same 45-day warm-up;
- its first weights are the December 11 ranking's market values carried to DRY_REBALANCE (the record's first weights come
  from the December 18 rebalance), and the December 18 rebalance is then carried out as a quarter's rebalance, so the dry run
  also trades one;
- the rankings are read only from the answers kept (EODHD's for December 11), never asked of EODHD, so the dry run cannot
  add to or change a kept store; the Joe 100 by Quality's SEC answers are kept in the dry run's own folder;
- its state, series, hashes and summary are written to DRYRUN_DIR (the private archive repository's dryrun/ folder), never to
  this repository's state/, data/, reports/ or archive/.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import os
import sys
from pathlib import Path

from . import common, joe20, joe100q

DRY_START = dt.date(2026, 12, 16)
DRY_REBALANCE = dt.date(2026, 12, 15)
DRY_END = dt.date(2026, 12, 30)
MODELS = {"joe20": joe20, "joe100q": joe100q}


def root() -> Path:
    return Path(os.environ.get("DRYRUN_DIR") or common.ROOT / "dryrun-private")


def configure(name: str, module) -> None:
    """Points a model at the dry run's folder and dates. Called before each model's run, in this process only."""
    folder = root() / name
    module.STATE = folder / "state.json"
    module.TRACK = folder / "track.csv"
    module.REPORTS = folder / "reports"
    module.HASHES = folder / "hashes.csv"
    module.START = DRY_START
    module.FIRST_REBALANCE = DRY_REBALANCE
    module.LIVE_DAYS = -1                            # never ask EODHD: read the kept answers only
    if hasattr(module, "sec_dir"):
        module.sec_dir = lambda day: root() / "answers" / f"{day.isoformat()}-sec"


def run(name: str, module, today: dt.date) -> dict:
    configure(name, module)
    if not module.STATE.exists():
        module.init(today)
        state = module.load()
        # The record's first weights are the December 18 rebalance's; here that rebalance is carried out as a quarter's,
        # from the December 11 ranking, so the dry run trades it.
        if "rebalance 2026-12" in state["done"] and state["last_date"] < "2026-12-18":
            state["done"].remove("rebalance 2026-12")
            state["pending"] = {k: v for k, v in state["first_ranking"].items() if k != "kept"}
            module.save(state)
    else:
        state = module.load()
        if state["last_date"] >= DRY_END.isoformat():
            return state
        module.advance(state, min(today, DRY_END))
    return module.load()


def summary(states: dict[str, dict]) -> Path:
    lines = ["# Dry run (not part of the record)", "",
             f"From the close of {DRY_START} to the close of {DRY_END}. Each model run by its own code; see forward/dryrun.py.", "",
             "| Model | Last close | Started | Value | SPY | Share in stocks | Holdings | Cash |", "|---|---|---|---|---|---|---|---|"]
    for name, state in states.items():
        key = "joe20" if name == "joe20" else "joe100q"
        track = MODELS[name].TRACK
        share = "n/a"
        if track.exists():
            with track.open() as f:
                rows = list(csv.DictReader(f))
            if rows:
                share = f"{float(rows[-1]['stock_share']):.1%}"
        p = state.get("portfolio", {})
        held = p.get("shares") or p.get("units") or {}
        value = state.get(key)
        fmt = lambda x, f: "n/a" if x is None else format(x, f)
        cash = f"${p['cash']:,.0f}" if "cash" in p else "n/a"
        lines.append(f"| {state.get('model', name)} | {state['last_date']} | {state.get('started') or 'warming up'} | "
                     f"{fmt(value, '.4f')} | {fmt(state.get('spy'), '.4f')} | {share} | {len(held)} | {cash} |")
    path = root() / "summary.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n")
    return path


def daily(today: dt.date | None = None) -> None:
    today = today or dt.date.today()
    states, failed = {}, []
    for name, module in MODELS.items():
        try:
            states[name] = run(name, module, today)
        except Exception as e:                       # one model's fault doesn't stop the other's dry run
            failed.append(f"{name}: {type(e).__name__}: {e}")
    if states:
        print(summary(states).read_text())
    if failed:
        sys.exit("Dry run faults:\n" + "\n".join(failed))


if __name__ == "__main__":
    {"daily": daily}[sys.argv[1]]()
