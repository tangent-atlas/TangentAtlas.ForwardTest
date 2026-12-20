"""The Joe 10's and the tiers' quarterly ranking, taken from the same ranking as the Joe 20 by Size at 18% (amendment of December 15, 2026).

The ranking is forward/ranking.py (the TA500 rules, the ledger's method), read from the answers EODHD gave for that ranking
day, kept in ANSWERS_DIR/<day>/ (the private archive repository; the manifest's hash is published by the Joe 20's `prepare`).
This module never asks the vendor and never publishes: the answers are made and archived once, by the Joe 20, and the
Joe 10 and the tiers read them. A ranking day with no kept answers stops the run, naming the folder, rather than being built
from what the vendor says later.

It replaces the vendor's market-capitalization screener (EODHD's `screener` endpoint), which the plan does not include and
which the rules were never meant to depend on: the pool is every US listing's close and volume (the bulk file), examined by
value traded, and each company's size is the rules' own full market value, not the vendor's.
"""
from __future__ import annotations

import datetime as dt

from . import answers, ranking


def top(day: dt.date, size: int) -> list[ranking.Ranked]:
    """The `size` largest companies at `day`'s close, largest first."""
    from . import joe20          # the Joe 20 owns the answers' folder; imported here because it imports the Joe 10
    store = answers.Store(joe20.answers_dir() / day.isoformat())
    result = ranking.Builder(ranking.Source(store), parallelism=1).build(day)
    if len(result.companies) < size:
        raise RuntimeError(f"The ranking on {day} found {len(result.companies)} eligible companies; {size} are needed.")
    return result.companies[:size]


def shares(day: dt.date, size: int) -> dict:
    """The ranking as the Joe 10 and the tiers hold it: the day and each company's shares outstanding (class units)."""
    return {"ranked": day.isoformat(), "shares": {c.code: float(c.shares) for c in top(day, size)}}
