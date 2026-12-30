"""The Play Money accounts: what the ledger traded for the record, read back each evening and set beside the models' own track.

    python -m forward.ledger daily DIR      # DIR holds the day's file(s) the ledger wrote, <tenant>/<day>.json

From December 31, 2026 the record is traded at the Play Money Brokerage (PREREGISTRATION-JOE20.md §12): three accounts of
$1,000,000 each in the stats tenant, one per portfolio.  After each close the ledger writes the tenant's accounts to the
forward test's storage container; the daily job reads that file with its own federated identity (no secret) and this module

- appends each account's day (value, flow, return, cash and its share) to data/ledger-<slug>.csv, once per day, and restates
  its latest days when the ledger has since valued them at a corrected close (forward/restate.py; data/revisions.csv); a day
  before the start is the dry run's, not the record's, and goes to data/dry-run/ instead;
- sets each account's return beside its model's (data/joe20.csv, data/joe100q.csv; SPY Fully Invested beside the spy column)
  and reports the gap;
- checks the rules an account can be seen to keep or break from its day: the account is there and valued, holds no negative
  cash, has no breach the ledger raised, and SPY Fully Invested holds no more than 0.5% in cash for two closes running.

The ledger's file also holds prices, which are EODHD's and licensed: it is kept whole only in the private repository
(LEDGER_DIR, private/ledger), never here.  This repository keeps the accounts' values and the checks.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import os
import shutil
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path

from . import restate
from .common import ROOT

PREFIX = "tangent-atlas/test-data/forward-test/"
FIELDS = ["date", "value", "flow", "return", "cash", "cash_share", "model_return", "gap"]
START = "2026-12-31"        # the record's first close; the days before it are the dry run's
CASH_LIMIT = 0.005          # SPY Fully Invested reinvests once its cash is above 0.5%
GAP_LIMIT = 0.0025          # an account's day this far from its model's (0.25 points) is reported for a look


def key_for(name: str) -> uuid.UUID:
    """The ledger's key for a name of the forward test's household (ForwardTestHousehold.KeyFor)."""
    digest = bytearray(hashlib.sha256((PREFIX + name).encode()).digest()[:16])
    digest[6] = (digest[6] & 0x0F) | 0x80
    digest[8] = (digest[8] & 0x3F) | 0x80
    return uuid.UUID(bytes=bytes(digest))


@dataclass(frozen=True)
class Member:
    slug: str
    name: str
    model_file: str          # the model's own series in data/
    model_column: str

    @property
    def account_id(self) -> str:
        return str(key_for(f"account/{self.slug}"))


MEMBERS = [
    Member("joe20-size", "Joe 20 by Size at 18%", "joe20.csv", "joe20"),
    Member("joe100-quality", "Joe 100 by Quality at 18%", "joe100q.csv", "joe100q"),
    Member("spy-fully-invested", "SPY Fully Invested", "joe20.csv", "spy"),
]


def tenant_id() -> str:
    return os.environ.get("FORWARD_TEST_TENANT") or str(key_for("tenant"))


def track(member: Member, day: str) -> Path:
    """The file `day` belongs in: the record's, or before its start the dry run's."""
    folder = ROOT / "data" if day >= START else ROOT / "data" / "dry-run"
    return folder / f"ledger-{member.slug}.csv"


def _num(x) -> float | None:
    return None if x is None else float(x)


def account_day(snapshot: dict, member: Member) -> dict | None:
    """The account's day as the ledger closed it: its last history day, and its cash from its positions."""
    histories = [h for h in snapshot.get("histories") or [] if h.get("accountId") == member.account_id]
    days = [d for h in histories for d in h.get("days") or []]
    if not days:
        return None
    last = max(days, key=lambda d: d["date"])
    positions = [p for p in snapshot.get("positions") or [] if p.get("accountId") == member.account_id]
    cash = sum(float(p["quantity"]) for p in positions if p.get("assetType") == "Cash")
    value = _num(last.get("value"))
    return {
        "date": last["date"],
        "value": value,
        "flow": float(last.get("flow") or 0),
        "return": _num(last.get("return")),
        "cash": cash,
        "cash_share": (cash / value) if value else None,
    }


def model_return(member: Member, day: str) -> float | None:
    """The model's own return on that day, from its series (None before it has two closes)."""
    path = ROOT / "data" / member.model_file
    if not path.exists():
        return None
    with path.open() as f:
        rows = [r for r in csv.DictReader(f) if r.get(member.model_column)]
    for before, row in zip(rows, rows[1:]):
        if row["date"] == day:
            return float(row[member.model_column]) / float(before[member.model_column]) - 1
    return None


def read_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open() as f:
        return list(csv.DictReader(f))


def _text(row: dict) -> dict[str, str]:
    return {k: "" if row[k] is None else str(round(row[k], 8) if isinstance(row[k], float) else row[k]) for k in FIELDS}


def published(snapshot: dict, member: Member, kept: list[dict], day: dict, ours: float | None, gap: float | None) -> list[dict]:
    """The account's rows as the ledger has them now: its latest day, and the days already published. A day's cash is the one
    published with it (the file has only today's), and a day the ledger can't value at the moment is left as it was."""
    now = {d["date"]: d for h in snapshot.get("histories") or [] if h.get("accountId") == member.account_id for d in h.get("days") or []}
    rows = []
    for row in kept:
        again = now.get(row["date"])
        if again is None or row["date"] == day["date"] or again.get("value") is None:
            continue
        value, change, cash = float(again["value"]), _num(again.get("return")), _num(row["cash"] or None)
        model = model_return(member, row["date"])
        rows.append(_text({"date": row["date"], "value": value, "flow": float(again.get("flow") or 0), "return": change, "cash": cash,
                           "cash_share": cash / value if value and cash is not None else None, "model_return": model,
                           "gap": None if model is None or change is None else change - model}))
    if day["value"] is not None or all(row["date"] != day["date"] for row in kept):
        rows.append(_text({**day, "model_return": ours, "gap": gap}))
    return rows


def check(snapshot: dict, days: dict[str, dict | None], previous: dict[str, dict]) -> list[str]:
    """What the day breaks, as one line each (empty: the day keeps the rules that can be seen from it)."""
    problems = []
    for member in MEMBERS:
        day = days[member.slug]
        if day is None:
            problems.append(f"{member.name}: the ledger's file has no account history.")
            continue
        if day["value"] is None:
            problems.append(f"{member.name}: not valued on {day['date']} (a price is missing).")
        if day["cash"] < -0.005:
            problems.append(f"{member.name}: negative cash ({day['cash']:,.2f}) on {day['date']}.")
    nodes = {str(key_for(f"{kind}/{m.slug}")): m.name for m in MEMBERS for kind in ("account", "portfolio")}
    for breach in snapshot.get("breaches") or []:
        if breach.get("nodeId") in nodes:
            problems.append(f"{nodes[breach['nodeId']]}: {breach.get('rule')}: {breach.get('message')}")
    spy = MEMBERS[2]
    today, before = days[spy.slug], previous.get(spy.slug)
    if today and today["cash_share"] is not None and today["cash_share"] > CASH_LIMIT and before \
            and before.get("cash_share") not in (None, "") and float(before["cash_share"]) > CASH_LIMIT:
        problems.append(f"{spy.name}: cash above 0.5% for two closes ({float(before['cash_share']):.2%}, {today['cash_share']:.2%}); "
                        "its dividends were not reinvested.")
    return problems


def daily(folder: Path) -> int:
    """Records the latest of the ledger's files in FOLDER; returns 1 when a rule is broken, else 0."""
    files = sorted(Path(folder).rglob("*.json"))
    files = [f for f in files if f.name != "latest.json"] or files
    if not files:
        print(f"No ledger file in {folder}: nothing recorded (the accounts start on December 31, 2026).")
        return 0
    path = files[-1]
    snapshot = json.loads(path.read_text())
    if snapshot.get("tenantId") not in (None, tenant_id()):
        print(f"::error::{path} is tenant {snapshot.get('tenantId')}, not the forward test's ({tenant_id()}).")
        return 1

    keep = os.environ.get("LEDGER_DIR")
    if keep:
        target = Path(keep) / f"{snapshot.get('day') or path.stem}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():                      # a kept day is never overwritten
            shutil.copyfile(path, target)

    days = {m.slug: account_day(snapshot, m) for m in MEMBERS}
    previous = {}
    lines = [f"### The Play Money accounts, close of {snapshot.get('day')}", "",
             "| Account | Value | Day | Model's day | Gap | Cash |", "|---|---:|---:|---:|---:|---:|"]
    for member in MEMBERS:
        day = days[member.slug]
        path = track(member, day["date"] if day else START)
        rows = read_rows(path)
        previous[member.slug] = rows[-1] if rows else {}
        if day is None:
            lines.append(f"| {member.name} | (none) | | | | |")
            continue
        ours = model_return(member, day["date"])
        gap = None if ours is None or day["return"] is None else day["return"] - ours
        changes = restate.update(path, FIELDS, published(snapshot, member, rows, day, ours, gap), ["value", "return"], tolerance=5e-9)
        fmt = lambda x: "" if x is None else f"{x:+.3%}"
        lines.append(f"| {member.name} | {day['value'] or 0:,.2f} | {fmt(day['return'])} | {fmt(ours)} | {fmt(gap)} | "
                     f"{'' if day['cash_share'] is None else format(day['cash_share'], '.2%')} |")
        for c in changes:
            if c["column"] == "value":
                lines.append(f"| ↳ {c['date']} restated at the corrected closes: {float(c['was']):,.2f} is now {float(c['now']):,.2f} | | | | | |")
        if gap is not None and abs(gap) > GAP_LIMIT:
            lines.append(f"| ↳ the account's day is {gap:+.2%} from its model's: worth a look | | | | | |")

    problems = check(snapshot, days, previous)
    lines += [""] + ([f"- {p}" for p in problems] if problems else ["Every rule that can be seen from the day was kept."])
    print("\n".join(lines))
    for p in problems:
        print(f"::error::{p}")
    return 1 if problems else 0


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "daily":
        print(__doc__)
        sys.exit(2)
    sys.exit(daily(Path(sys.argv[2])))
