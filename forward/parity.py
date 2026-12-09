"""The parity check: the forward test's ranking (forward/ranking.py) against the ledger's (TangentAtlas.LedgerService), built
from the same EODHD answers (decision of December 8, 2026: two implementations, proven identical).

    python -m forward.parity <answers folder> <rankings.csv> [--chain]

Both inputs come from the ledger's database, exported by tools/Export-LedgerAnswers.ps1 after a ledger run
(tools/Show-Ranking.ps1 in TangentAtlas.LedgerService): the answers the run used, and the rankings it kept (market.Ranking, its
top 150 of each day). Every kept day is rebuilt here from those answers alone (no request to EODHD) and compared company by
company: rank, code, CIK, the trading day, and the market value to the cent.

Without --chain each day is built on its own, as `Show-Ranking.ps1 -Date` builds it. With --chain each day also examines the
companies of the day before it, as `Show-Ranking.ps1 -Since` builds them.

The result is appended to parity/results.csv (public: counts and codes only, no prices or values). Any difference exits with an
error: it is explained and fixed in one implementation or the other before a ranking is used.
"""
from __future__ import annotations

import csv
import datetime as dt
import sys
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from . import answers, common, ranking

RESULTS = common.ROOT / "parity" / "results.csv"
CENT = Decimal("0.01")


def ledger_rankings(path: Path) -> dict[dt.date, list[dict]]:
    days: dict[dt.date, list[dict]] = defaultdict(list)
    with Path(path).open(encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            days[dt.date.fromisoformat(row["RankingDay"][:10])].append(row)
    return {day: sorted(rows, key=lambda r: int(r["Rank"])) for day, rows in sorted(days.items())}


def compare(ours: ranking.Ranking, theirs: list[dict]) -> list[str]:
    """The differences between one day's two rankings, in words (codes and ranks only)."""
    found = []
    if ours.trading_day.isoformat() != theirs[0]["TradingDay"][:10]:
        found.append(f"trading day {ours.trading_day} here, {theirs[0]['TradingDay'][:10]} in the ledger")
    for row in theirs:
        index = int(row["Rank"]) - 1
        if index >= len(ours.companies):
            found.append(f"rank {row['Rank']}: {row['Code']} in the ledger, nothing here")
            continue
        mine = ours.companies[index]
        if mine.code != row["Code"] or mine.cik != row["Cik"]:
            found.append(f"rank {row['Rank']}: {mine.code} here, {row['Code']} in the ledger")
        elif abs(mine.value.quantize(CENT) - Decimal(row["MarketValue"])) > CENT:
            found.append(f"rank {row['Rank']} ({mine.code}): market values differ")
    return found


def run(folder: Path, rankings: Path, chain: bool) -> int:
    builder = ranking.Builder(ranking.Source(answers.Store(Path(folder))), parallelism=1)
    kept: list[str] = []
    failures = 0
    rows = []
    for day, theirs in ledger_rankings(rankings).items():
        ours = builder.build(day, kept if chain else [])
        kept = [c.code for c in ours.companies]
        found = compare(ours, theirs)
        failures += bool(found)
        print(f"{day}: {len(theirs)} companies compared, {'identical' if not found else f'{len(found)} differences'}")
        for line in found[:20]:
            print(f"    {line}")
        rows.append({"checked": dt.date.today().isoformat(), "ranking_day": day.isoformat(), "mode": "chain" if chain else "alone",
                     "compared": len(theirs), "differences": len(found), "first": found[0] if found else ""})
    RESULTS.parent.mkdir(exist_ok=True)
    new = not RESULTS.exists()
    with RESULTS.open("a", newline="") as f:
        w = csv.DictWriter(f, ["checked", "ranking_day", "mode", "compared", "differences", "first"])
        if new:
            w.writeheader()
        w.writerows(rows)
    return failures


if __name__ == "__main__":
    arguments = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(arguments) != 2:
        sys.exit("Usage: python -m forward.parity <answers folder> <rankings.csv> [--chain]")
    sys.exit(1 if run(Path(arguments[0]), Path(arguments[1]), "--chain" in sys.argv) else 0)
