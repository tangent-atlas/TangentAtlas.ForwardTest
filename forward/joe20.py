"""The Joe 20 by Size at 18%: the 20 largest US companies, Constant Weight, held at an 18% volatility target (PREREGISTRATION-JOE20.md).

    python -m forward.joe20 prepare <export>   # December 11, 2026, evening: the first ranking's answers, from the ledger's
    python -m forward.joe20 init      # once, after the close of December 18, 2026: the first ranking and the warm-up
    python -m forward.joe20 daily     # bring the track up to the latest close (does nothing before init)

The track starts at 1.0 at the close of December 31, 2026, holding the companies of the December 11, 2026 ranking at the
weights of the December 18 rebalance. It is an account of $1,000,000 held as a real broker holds it (forward/holdings.py):
whole shares at the closing price, dividends in cash, splits on the shares held; the track is its value / $1,000,000. It is
compared with SPY fully invested, from 1.0 at the same close.

The ranking is forward/ranking.py, from EODHD's answers kept for each ranking (forward/answers.py) in ANSWERS_DIR/<day>/:
the private archive repository, never this one. The December 11, 2026 ranking is built from the answers the ledger kept on
the evening of December 11 (exported with tools/Export-LedgerAnswers.ps1; the manifest's SHA-256 published in
archive/hashes.csv). Later rankings ask EODHD on the evening of the ranking day and keep what it answers.

The portfolio's rules are §20's, in whole shares (`holdings.Portfolio`), with 20 companies and an 18% target. The warm-up
before the start uses the Joe 10's fractional code (`joe10.Portfolio`) only to give the thermostat its returns.
State in state/joe20.json, the series in data/joe20.csv, monthly reports in reports/joe20-YYYY-MM.md.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import os
import sys
from pathlib import Path

from . import answers, common, holdings, joe10, ranking, restate, rules

# The Joe 20 by Size at 18%'s rules (frozen in PREREGISTRATION-JOE20.md).
SIZE = 20
TARGET = 0.18                       # the volatility target
FIRST_RANKING = dt.date(2026, 12, 11)
FIRST_REBALANCE = dt.date(2026, 12, 18)
START = dt.date(2026, 12, 31)       # the track is 1.0 at this close
START_VALUE = 1_000_000.0           # the account's value at the start: the track is its value / this
WARM_UP_DAYS = 45                   # calendar days before the start held fully invested, to give the thermostat its history
LIVE_DAYS = 7                       # a ranking asks EODHD itself only within this many days of its ranking day

ROOT = common.ROOT
STATE = ROOT / "state" / "joe20.json"
TRACK = ROOT / "data" / "joe20.csv"
REPORTS = ROOT / "reports"
HASHES = ROOT / "archive" / "hashes.csv"
FIELDS = ["date", "stock_share", "joe20", "spy"]


def answers_dir() -> Path:
    return Path(os.environ.get("ANSWERS_DIR") or ROOT / "answers-private")


def rank_on(day: dt.date, also_examine: list[str], today: dt.date | None = None) -> dict:
    """The quarterly ranking at `day`'s close, from its store of answers: asked of EODHD within LIVE_DAYS of the day (and kept,
    with the manifest's hash published), otherwise read from the store alone, so a ranking is never built from what the vendor
    said later."""
    today = today or dt.date.today()
    folder = answers_dir() / day.isoformat()
    live = (today - day).days <= LIVE_DAYS
    store = answers.Store(folder, live=live)
    result = ranking.Builder(ranking.Source(store)).build(day, also_examine)
    if len(result.companies) < SIZE:
        raise RuntimeError(f"The ranking on {day} found {len(result.companies)} eligible companies; the Joe 20 by Size at 18% needs {SIZE}.")
    if live:
        answers.publish(folder, day.isoformat(), f"EODHD answers for the Joe 20 by Size at 18%'s ranking of {day.isoformat()}", HASHES)
        print(f"EODHD: {store.asked} requests, {store.calls} API calls.")
    top = result.companies[:SIZE]
    return {"ranked": day.isoformat(), "traded": result.trading_day.isoformat(),
            "values": {c.code: float(c.value) for c in top},
            "kept": [c.code for c in result.companies]}


def prepare(export: Path) -> None:
    """The evening of December 11, 2026: the first ranking, from the answers the ledger kept that evening (exported with
    tools/Export-LedgerAnswers.ps1), read from them alone; the answers it used are copied to ANSWERS_DIR/2026-12-11 and the
    manifest's SHA-256 is appended to archive/hashes.csv, to publish the same evening."""
    source = answers.Store(Path(export))
    result = ranking.Builder(ranking.Source(source), parallelism=1).build(FIRST_RANKING)
    if len(result.companies) < SIZE:
        raise RuntimeError(f"The ranking on {FIRST_RANKING} found {len(result.companies)} eligible companies; the Joe 20 by Size at 18% needs {SIZE}.")
    folder = answers_dir() / FIRST_RANKING.isoformat()
    copied = source.copy(source.used, folder)
    digest = answers.publish(folder, FIRST_RANKING.isoformat(), "EODHD answers for the Joe 20 by Size at 18%'s first ranking (kept by the ledger's run that evening)", HASHES)
    print(f"Ranking of {FIRST_RANKING} at the close of {result.trading_day}: {result.examined} listings examined, "
          f"{len(result.companies)} companies kept; {copied} answers copied to {folder}; manifest SHA-256 {digest}.")
    for c in result.companies[:SIZE]:
        print(f"{c.rank:4}  {c.code:<7} {c.name[:40]:<40}")
    if result.unknown:
        print(f"No company data for {len(result.unknown)}: {' '.join(result.unknown[:40])}")


def carried(pending: dict, data: dict, rebalanced: dt.date) -> dict[str, float]:
    """Each company's market value at the ranking close carried to the rebalance close by its total return (so a split or
    dividend between the two days changes nothing): the rebalance's Constant Weights."""
    traded = dt.date.fromisoformat(pending["traded"])
    at = lambda code, day: data[code][max(d for d in data[code] if d <= day)]["adjusted"]
    return {c: v * at(c, rebalanced) / at(c, traded) for c, v in pending["values"].items()}


def load() -> dict:
    return json.loads(STATE.read_text())


def save(state: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n")


def portfolio_of(state: dict) -> joe10.Portfolio | holdings.Portfolio:
    """The warm-up's fractional holdings before the start; the account's whole shares from it."""
    p = state["portfolio"]
    if "shares" in p:
        return holdings.Portfolio(p["weights"], TARGET, p["shares"], p["cash"], p["sleeve_returns"], p["stocks_after"])
    return joe10.Portfolio(p["weights"], p["units"], p["cash"], p["sleeve_returns"], p["stocks_after"], TARGET)


def init(today: dt.date | None = None) -> None:
    today = today or dt.date.today()
    if STATE.exists():
        sys.exit("The Joe 20 by Size at 18% is already initialized.")
    if today <= FIRST_REBALANCE:
        sys.exit(f"The Joe 20 by Size at 18% is initialized after the close of {FIRST_REBALANCE}.")
    first = rank_on(FIRST_RANKING, [], today)
    warm_up = START - dt.timedelta(days=WARM_UP_DAYS)
    data = common.bars(sorted(first["values"]), dt.date.fromisoformat(first["traded"]) - dt.timedelta(days=10), FIRST_REBALANCE)
    values = carried(first, data, FIRST_REBALANCE)
    total = sum(values.values())
    p = joe10.Portfolio({c: v / total for c, v in values.items()}, target=TARGET)
    spy = common.bars(["SPY"], warm_up, today)["SPY"]
    begin = min(d for d in spy if d >= warm_up)
    prices = common.bars(sorted(p.weights), begin - dt.timedelta(days=10), begin)
    p._trade_to(dict(p.weights), common.adjusted_on(prices, begin))          # fully invested at the start of the warm-up
    p.cash, p.stocks_after = 0.0, 1.0
    state = {"model": "Joe 20 by Size at 18%", "size": SIZE, "target": TARGET, "start": START.isoformat(), "started": None,
             "first_ranking": first, "last_date": begin.isoformat(), "pending": None, "kept": first["kept"],
             "done": ["rank 2026-12", "rebalance 2026-12"], "joe20": None, "spy": None, "spy_adjusted": None}
    store_portfolio(state, p)
    save(state)
    advance(state, today)


def store_portfolio(state: dict, p: joe10.Portfolio | holdings.Portfolio) -> None:
    held = {"shares": p.shares} if isinstance(p, holdings.Portfolio) else {"units": p.units}
    state["portfolio"] = {"weights": p.weights, **held, "cash": p.cash, "sleeve_returns": p.sleeve_returns, "stocks_after": p.stocks_after}


def held_codes(p: joe10.Portfolio | holdings.Portfolio) -> set[str]:
    return set(p.weights) | set(p.shares if isinstance(p, holdings.Portfolio) else p.units)


def advance(state: dict, today: dt.date | None = None) -> None:
    today = today or dt.date.today()
    p = portfolio_of(state)
    last = dt.date.fromisoformat(state["last_date"])
    since = last - dt.timedelta(days=restate.DAYS + 10)      # the days still restated, and a close before each
    data = common.bars(sorted(held_codes(p) | {"SPY"}), since, today)
    known = common.actions(sorted(held_codes(p)), last - dt.timedelta(days=10), today)

    def events(after: dt.date, until: dt.date, priced: dt.date) -> None:
        """The quarter's events dated in [after, until), carried out at `priced`'s close: the ranking at its own day's close
        (or the last before it), the rebalance at the close of its day (or the last trading day before it)."""
        for kind, day, quarter in common.quarter_events(after, until):
            key = f"{kind} {quarter}"
            if key in state["done"]:
                continue
            if kind == "rank":
                state["pending"] = rank_on(day, state["kept"], today)
                state["kept"] = state["pending"].pop("kept")
            elif state["pending"]:
                new = set(state["pending"]["values"]) - set(data)
                if new:
                    data.update(common.bars(new, dt.date.fromisoformat(state["pending"]["traded"]) - dt.timedelta(days=10), today))
                    known.update(common.actions(sorted(new), priced, today))
                members = {c: data[c] for c in set(state["pending"]["values"]) | set(p.shares)}
                p.rebalance(carried(state["pending"], data, priced), common.closes_on(members, priced))
                state["pending"] = None
            state["done"].append(key)

    closed = False
    for day in sorted(d for d in data["SPY"] if d > last):
        previous = dt.date.fromisoformat(state["last_date"])
        if state["started"] is not None:
            events(previous + dt.timedelta(days=1), day, previous)          # dated on a day with no close: the close before it
        held = {c: s for c, s in data.items() if c in held_codes(p) or c == "SPY"}
        adjusted = common.adjusted_on(held, day)
        spy = data["SPY"][day]["adjusted"]
        if state["started"] is None:
            # The warm-up: held fully invested at the weights of the December 18 rebalance, to give the thermostat its history.
            stocks = sum(u * adjusted[c] for c, u in p.units.items())
            p.sleeve_returns = (p.sleeve_returns + [stocks / p.stocks_after - 1])[-(rules.WINDOW + 5):]
            p._trade_to({c: stocks * w for c, w in p.weights.items()}, adjusted)
            p.cash, p.stocks_after = 0.0, stocks
            if day >= START:
                if day > START:
                    raise RuntimeError(f"No close on {START}: the Joe 20 by Size at 18%'s start day must be a trading day.")
                # The account: $1,000,000 in cash, invested in whole shares at the thermostat's first reading, which the
                # warm-up's returns give it.
                p = holdings.Portfolio(dict(p.weights), TARGET, cash=START_VALUE, sleeve_returns=list(p.sleeve_returns))
                closes = common.closes_on({c: data[c] for c in p.weights}, day)
                p.start(closes)
                state["started"], state["joe20"], state["spy"], state["spy_adjusted"] = day.isoformat(), p.value(closes) / START_VALUE, 1.0, spy
        else:
            closes = common.closes_on({c: data[c] for c in held_codes(p)}, day)
            dividends, splits = common.actions_on(known, p.shares, day)
            p.close(closes, dividends, splits)
            events(day, day + dt.timedelta(days=1), day)                       # dated today: at today's close
            closes = common.closes_on({c: data[c] for c in held_codes(p)}, day)
            state["joe20"] = p.value(closes) / START_VALUE
            state["spy_adjusted"] = spy
        state["last_date"] = day.isoformat()
        if state["started"] is not None:
            restate.remember(state, day.isoformat(), p.shares, p.cash)
            closed = True
    if closed:
        publish(state, data, today)
    store_portfolio(state, p)
    save(state)


def publish(state: dict, data: dict, today: dt.date) -> None:
    """The series' new days, and its latest days again at the closes as the vendor has them now (forward/restate.py)."""
    # SPY's total return is one adjusted series' ratio to its own start: the vendor rescales the past at every dividend, so an
    # adjusted close kept from an earlier day can't be compared with today's (the dividend would be lost).
    start = dt.date.fromisoformat(state["started"])
    spy = common.bars(["SPY"], start, today)["SPY"]
    sold = {c for held in state["recent"] for c in held["shares"]} - set(data)
    if sold:
        first = dt.date.fromisoformat(state["recent"][0]["date"])
        data = {**data, **common.bars(sorted(sold), first - dt.timedelta(days=10), today)}
    rows = []
    for held in state["recent"]:
        day = dt.date.fromisoformat(held["date"])
        closes = common.closes_on({c: data[c] for c in held["shares"]}, day)
        stocks = sum(n * closes[c] for c, n in held["shares"].items())
        value = held["cash"] + stocks
        state["joe20"], state["spy"] = value / START_VALUE, common.adjusted_on({"SPY": spy}, day)["SPY"] / spy[start]["adjusted"]
        rows.append({"date": held["date"], "stock_share": f"{stocks / value:.6f}", "joe20": f"{state['joe20']:.8f}",
                     "spy": f"{state['spy']:.8f}"})
    restate.update(TRACK, FIELDS, rows, ["joe20", "spy"], tolerance=1e-6)


def report(month: str) -> Path | None:
    with TRACK.open() as f:
        rows = [r for r in csv.DictReader(f) if r["date"][:7] <= month]
    if len(rows) < 3:
        return None
    dates = [dt.date.fromisoformat(r["date"]) for r in rows]
    joe = [float(r["joe20"]) for r in rows]
    spy = [float(r["spy"]) for r in rows]
    j, s = common.stats(joe, dates), common.stats(spy, dates)
    pct = lambda x: "n/a" if x is None else f"{x:.1%}"
    line = lambda name, x, v: f"| {name} | {pct(x['total'])} | {pct(x['annual'])} | {pct(x['volatility'])} | {pct(x['worst'])} | ${1_000_000 * v:,.0f} |"
    text = "\n".join([
        f"# The Joe 20 by Size at 18% forward test: {month}", "",
        f"From the close of {rows[0]['date']} to the close of {rows[-1]['date']}. Hypothetical performance of frozen, published rules"
        " (PREREGISTRATION-JOE20.md), computed from closing prices; not an account, not a recommendation, and no promise of any"
        " future result. As in an IRA: no tax; the SEC fee is the only trading cost; cash earns nothing.", "",
        "| | Total return | Annual return | Volatility | Worst drop | $1,000,000 is now |", "|---|---|---|---|---|---|",
        line("Joe 20 by Size at 18%", j, joe[-1]), line("SPY, fully invested", s, spy[-1]), "",
        f"Stock share today: {float(rows[-1]['stock_share']):.0%}. Annual return is shown once the track is a year old; the"
        " comparison the pre-registration tests is made at one, three and five years.", ""])
    REPORTS.mkdir(exist_ok=True)
    path = REPORTS / f"joe20-{month}.md"
    path.write_text(text)
    return path


def daily() -> None:
    if not STATE.exists():
        return
    state = load()
    before = state["last_date"]
    advance(state)
    if state["started"] and state["started"] < before and before[:7] != state["last_date"][:7]:
        path = report(before[:7])
        out = os.environ.get("GITHUB_OUTPUT")
        if path and out:
            with open(out, "a") as f:
                f.write(f"report={os.path.relpath(path, ROOT)}\nmonth={before[:7]}\n")


if __name__ == "__main__":
    if sys.argv[1] == "prepare":
        prepare(Path(sys.argv[2]))
    else:
        {"init": init, "daily": daily}[sys.argv[1]]()
