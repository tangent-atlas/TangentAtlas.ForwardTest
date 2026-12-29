"""Published days kept in step with the vendor's corrections.

EODHD corrects some closes in the days after it first publishes them. A day in a published series is therefore restated while
it is within DAYS calendar days of the latest close (the days Tangent Atlas's ledger asks EODHD for again), and then stays as
it is. Each value and return restated is appended to revisions.csv beside its series, with what it was; the columns computed
from them are computed again without being listed, and a change within the series' tolerance is ignored. Only the prices a day is valued at change: the shares and the cash held that day, and every trade, stay as they were made.
"""
from __future__ import annotations

import csv
import datetime as dt
from pathlib import Path

DAYS = 10
LOG_FIELDS = ["through", "series", "date", "column", "was", "now"]


def is_open(day: str, latest: str) -> bool:
    """Whether `day` is still restated when the latest close is `latest`."""
    return dt.date.fromisoformat(day) >= dt.date.fromisoformat(latest) - dt.timedelta(days=DAYS)


def _differs(was: str, now: str, tolerance: float) -> bool:
    if was == now:
        return False
    if "" in (was, now):
        return True
    return abs(float(was) - float(now)) > tolerance


def update(path: Path, fields: list[str], rows: list[dict[str, str]], logged: list[str], tolerance: float) -> list[dict]:
    """Writes `rows` (their values as they are published) into the series at `path`: a new day is added; a day already there
    is replaced, if it is still open and one of its `logged` columns differs by more than `tolerance`. Returns the changes,
    which are also appended to revisions.csv."""
    kept: list[dict[str, str]] = []
    if path.exists():
        with path.open(newline="") as f:
            kept = list(csv.DictReader(f))
    at = {row["date"]: i for i, row in enumerate(kept)}
    latest = max([*at, *(row["date"] for row in rows)], default="")
    last_kept = max(at, default="")
    added, changes = [], []
    for row in sorted(rows, key=lambda r: r["date"]):
        day = row["date"]
        if day not in at:
            if day > last_kept:                      # a day missed is never filled in afterwards
                added.append(row)
            continue
        if not is_open(day, latest):
            continue
        was = kept[at[day]]
        different = [c for c in logged if _differs(was[c], row[c], tolerance)]
        if different:
            changes += [{"through": latest, "series": path.stem, "date": day, "column": c, "was": was[c], "now": row[c]} for c in different]
            kept[at[day]] = row
    if added or changes:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="") as f:
            w = csv.DictWriter(f, fields)
            w.writeheader()
            w.writerows(kept + added)
    if changes:
        log = path.parent / "revisions.csv"
        fresh = not log.exists()
        with log.open("a", newline="") as f:
            w = csv.DictWriter(f, LOG_FIELDS)
            if fresh:
                w.writeheader()
            w.writerows(changes)
    return changes


def remember(state: dict, day: str, shares: dict[str, int], cash: float) -> None:
    """Keeps what a model held after a close, for as long as that day is restated."""
    state["recent"] = [r for r in state.get("recent", []) if r["date"] != day and is_open(r["date"], day)]
    state["recent"].append({"date": day, "shares": dict(shares), "cash": cash})
