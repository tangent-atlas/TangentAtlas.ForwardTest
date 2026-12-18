"""The beta record's end: the Joe 10, Joe 25, Joe 50 and Joe 100 stop at the close of December 31, 2026 (joe10.LAST_CLOSE).

    python -m forward.beta final      # once every beta track has reached its last close: December's reports and the final one

The tracks are not withdrawn: their state, series and reports stay in this repository, and the final report says what they
did from their starts to their last close. Why they end, stated in the README's "History of this record" and in
PREREGISTRATION-JOE20.md: the public test now runs one model, the Joe 20 by Size at 18%, chosen for the comparison it makes
with a fully invested SPY fund; not because of these tracks' results, which at one to two months are noise.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import os
import sys
from pathlib import Path

from . import common, joe10, tiers

TRACKS = {"joe10": "Joe 10 by Size", "joe25": "Joe 25 by Size", "joe50": "Joe 50 by Size", "joe100": "Joe 100 by Size"}
FINAL = common.ROOT / "reports" / "beta-final.md"


def state_path(name: str) -> Path:
    return joe10.STATE if name == "joe10" else tiers.state_path(name)


def track_path(name: str) -> Path:
    return joe10.TRACK if name == "joe10" else tiers.track_path(name)


def last_dates() -> dict[str, str | None]:
    return {name: json.loads(state_path(name).read_text())["last_date"] if state_path(name).exists() else None for name in TRACKS}


def final(force: bool = False) -> Path | None:
    """December's monthly reports and the final report, once, when every beta track has reached its last close."""
    if FINAL.exists() and not force:
        return None
    dates = last_dates()
    end = joe10.LAST_CLOSE.isoformat()
    if any(d is not None and d < end for d in dates.values()):
        return None
    month = end[:7]
    if dates["joe10"] is not None:
        joe10.report(month)
    for name in tiers.TIERS:
        if dates[name] is not None:
            tiers.report(name, month)
    pct = lambda x: "n/a" if x is None else f"{x:.1%}"
    lines = [
        "# The beta record: final report", "",
        f"The Joe 10 by Size (PREREGISTRATION-JOE10.md) and the Joe 25 by Size, Joe 50 by Size and Joe 100 by Size (PREREGISTRATION-TIERS.md),"
        " each ranked by size (full market value), ran from their"
        f" starts to the close of {end}, by their frozen rules, and stopped there. Hypothetical performance computed from closing"
        " prices; not an account, not a recommendation. As in an IRA: no tax; the SEC fee is the only trading cost; cash earns"
        " nothing.", "",
        "| Track | From | To | Total return | SPY, same days | Volatility | SPY's volatility | Worst drop | SPY's worst drop |",
        "|---|---|---|---|---|---|---|---|---|"]
    for name, label in TRACKS.items():
        path = track_path(name)
        if not path.exists():
            continue
        with path.open() as f:
            rows = list(csv.DictReader(f))
        if len(rows) < 3:
            continue
        days = [dt.date.fromisoformat(r["date"]) for r in rows]
        model = common.stats([float(r[name]) for r in rows], days)
        spy = common.stats([float(r["spy"]) for r in rows], days)
        lines.append(f"| {label} | {rows[0]['date']} | {rows[-1]['date']} | {pct(model['total'])} | {pct(spy['total'])} |"
                     f" {pct(model['volatility'])} | {pct(spy['volatility'])} | {pct(model['worst'])} | {pct(spy['worst'])} |")
    lines += ["", "A record of one to two months says nothing about how these rules compare with SPY over the years the"
              " pre-registrations named (one, three and five); those evaluations will not be made. The public forward test"
              " continues with the Joe 20 by Size at 18% (PREREGISTRATION-JOE20.md) and the Joe 100 by Quality at 18% (PREREGISTRATION-JOE100Q.md), from the close of December 31, 2026.", ""]
    FINAL.parent.mkdir(parents=True, exist_ok=True)
    FINAL.write_text("\n".join(lines))
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as f:
            f.write(f"beta_report={os.path.relpath(FINAL, common.ROOT)}\nbeta_month={month}\n")
    return FINAL


if __name__ == "__main__":
    if sys.argv[1:] == ["final"]:
        final()
    else:
        sys.exit("Commands: final")
