"""The quality ranking (forward/quality.py) on company facts written by hand, and the Joe 100 by Quality at 18% and the dry run on
the simulated vendor and market of test_joe20.py, with a simulated SEC. No network."""
import csv
import datetime as dt
import json
from dataclasses import dataclass
from decimal import Decimal

import pytest

from forward import answers, dryrun, joe20, joe100q, quality, sec
from tests.test_joe20 import CODES, ledger_export, world  # noqa: F401  (the fixture)

D = dt.date


def fact(end, filed, val, start=None, form="10-K"):
    row = {"end": end, "filed": filed, "val": val, "form": form}
    if start:
        row["start"] = start
    return row


def facts(**tags):
    return {"cik": 1, "facts": {"us-gaap": {tag: {"units": {"USD": rows}} for tag, rows in tags.items()}}}


def test_gross_profit_to_assets_uses_only_what_was_filed_by_the_day():
    f = quality.facts_of(facts(
        GrossProfit=[fact("2025-12-31", "2026-02-10", 40, "2025-01-01"),
                     fact("2025-12-31", "2027-02-10", 99, "2025-01-01"),                # restated a year later: not used
                     fact("2025-09-30", "2025-11-01", 10, "2025-07-01", "10-Q")],      # a quarter: not used
        Assets=[fact("2025-12-31", "2026-02-12", 200)]))
    assert f.kind == "gpa"
    year = quality.latest(f, D(2026, 3, 13))
    assert (year.end, year.known, year.value) == (D(2025, 12, 31), D(2026, 2, 12), 0.2)
    assert quality.latest(f, D(2026, 2, 11)) is None                                     # the assets not yet filed
    assert quality.latest(f, D(2027, 7, 15)) is None                                     # more than 550 days old


def test_revenue_less_cost_when_no_gross_profit_and_return_on_assets_when_no_cost():
    f = quality.facts_of(facts(Revenues=[fact("2025-12-31", "2026-02-10", 100, "2025-01-01")],
                               CostOfRevenue=[fact("2025-12-31", "2026-02-10", 70, "2025-01-01")],
                               Assets=[fact("2025-12-31", "2026-02-10", 300)]))
    assert f.kind == "gpa" and f.years[0].value == pytest.approx(0.1)
    bank = quality.facts_of(facts(Revenues=[fact("2025-12-31", "2026-02-10", 100, "2025-01-01")],
                                  NetIncomeLoss=[fact("2025-12-31", "2026-02-10", 12, "2025-01-01")],
                                  Assets=[fact("2025-12-31", "2026-02-10", 1000)]))
    assert bank.kind == "roa" and bank.years[0].value == pytest.approx(0.012)
    assert quality.facts_of(None) is None and quality.facts_of(facts(Assets=[])) is None


@dataclass(frozen=True)
class Co:
    code: str
    cik: str
    value: Decimal


def test_each_group_is_ranked_by_its_percentile_and_only_the_largest_are_examined():
    day = D(2026, 12, 11)
    year = lambda v: quality.Facts("gpa", [quality.Year(D(2025, 12, 31), D(2026, 2, 1), v)])
    bank = lambda v: quality.Facts("roa", [quality.Year(D(2025, 12, 31), D(2026, 2, 1), v)])
    companies = [Co(f"C{i}", str(i), Decimal(1000 - i)) for i in range(6)]
    f = {"0": year(0.10), "1": year(0.30), "2": year(0.20), "3": bank(0.02), "4": bank(0.01), "5": year(0.90)}
    top = quality.rank(companies, f, day, universe=5, size=3)
    # gpa: C0 1/3, C2 2/3, C1 1; roa: C4 1/2, C3 1. C5 (the most profitable) is not among the 5 largest.
    assert [c.code for c in top] == ["C1", "C3", "C2"]
    assert [c.rank for c in top] == [1, 2, 3] and top[1].kind == "roa"


class FakeSec:
    """Company facts for the fake market's companies (CIK 1000 + i): the smaller a company, the more profitable, so the
    quality ranking differs from the market-value one; every fifth is a bank."""

    def __init__(self):
        self.requests = []

    def fetch(self, path, query=""):
        self.requests.append(path)
        i = int(path.split("CIK")[1]) - 1000
        if i == 7:
            return b"null"                                                   # the SEC has no facts for one of them
        filed = "2026-02-15"
        rows = lambda v: [fact("2025-12-31", filed, v, "2025-01-01")]
        tags = {"Assets": [fact("2025-12-31", filed, 1000)]}
        if i % 5 == 4:
            tags["NetIncomeLoss"] = rows(10 + i)
        else:
            tags["GrossProfit"] = rows(100 + i)
        return json.dumps(facts(**tags)).encode()


@pytest.fixture
def quality_world(world, monkeypatch):  # noqa: F811
    tmp, market, vendor = world
    filings = FakeSec()
    monkeypatch.setattr(sec, "fetch", filings.fetch)
    monkeypatch.setattr(quality, "UNIVERSE", 40)
    monkeypatch.setattr(joe100q, "SIZE", 20)
    monkeypatch.setattr(joe100q, "STATE", tmp / "state" / "joe100q.json")
    monkeypatch.setattr(joe100q, "TRACK", tmp / "data" / "joe100q.csv")
    monkeypatch.setattr(joe100q, "REPORTS", tmp / "reports")
    monkeypatch.setattr(joe100q, "HASHES", tmp / "archive" / "hashes.csv")
    joe20.prepare(ledger_export(tmp / "export", vendor))
    return tmp, market, vendor, filings


def expected_top(market, day, universe, size):
    value = lambda c: market.series[c][day]["close"] * (10_000_000_000 - CODES.index(c) * 100_000_000)
    largest = [c for c in sorted(CODES, key=value, reverse=True)[:universe] if CODES.index(c) != 7]
    gpa = [c for c in largest if CODES.index(c) % 5 != 4]
    roa = [c for c in largest if CODES.index(c) % 5 == 4]
    pct = {}
    for group in (gpa, roa):
        for n, c in enumerate(sorted(group, key=CODES.index)):
            pct[c] = (n + 1) / len(group)              # the smallest index is the least profitable
    measure = lambda c: (10 if CODES.index(c) % 5 == 4 else 100) + CODES.index(c)
    return sorted(largest, key=lambda c: (-pct[c], -measure(c)))[:size]


def test_the_joe100q_starts_at_the_close_of_december_31_from_the_quality_ranking(quality_world):
    tmp, market, vendor, filings = quality_world
    asked = len(vendor.requests)
    joe100q.init(today=D(2026, 12, 21))
    assert len(vendor.requests) == asked                                    # EODHD: the kept answers alone
    assert len(filings.requests) == 40                                      # the SEC: the 40 largest, once each
    state = joe100q.load()
    assert sorted(state["portfolio"]["weights"]) == sorted(expected_top(market, joe100q.FIRST_RANKING, 40, 20))
    assert state["model"] == "Joe 100 by Quality at 18%" and state["target"] == 0.18
    with (tmp / "archive" / "hashes.csv").open() as f:
        assert "answers/2026-12-11-sec/manifest.tsv" in [r["file"] for r in csv.DictReader(f)]

    for day in [d for d in market.days if D(2026, 12, 22) <= d <= D(2027, 3, 31)]:
        joe100q.advance(joe100q.load(), today=day + dt.timedelta(days=1))
    state = joe100q.load()
    assert state["started"] == "2026-12-31"
    with joe100q.TRACK.open() as f:
        rows = list(csv.DictReader(f))
    assert rows[0]["date"] == "2026-12-31" and float(rows[0]["joe100q"]) == pytest.approx(1.0)
    assert "rebalance 2027-03" in state["done"]
    assert (tmp / "private" / "answers" / "2027-03-12-sec" / "manifest.tsv").exists()
    assert all(isinstance(n, int) and n > 0 for n in state["portfolio"]["shares"].values())
    report = joe100q.report("2027-02")
    assert report is not None and "Joe 100 by Quality at 18%" in report.read_text() and "$1,000,000 is now" in report.read_text()


def test_a_kept_sec_store_is_never_asked_again(quality_world):
    tmp, market, vendor, filings = quality_world
    joe100q.rank_on(joe100q.FIRST_RANKING, [], today=D(2026, 12, 21))
    asked = len(filings.requests)
    again = joe100q.rank_on(joe100q.FIRST_RANKING, [], today=D(2027, 6, 1))
    assert len(filings.requests) == asked and len(again["values"]) == 20


def test_the_dry_run_trades_the_december_rebalance_and_stays_out_of_the_record(quality_world, monkeypatch):
    tmp, market, vendor, filings = quality_world
    monkeypatch.setenv("DRYRUN_DIR", str(tmp / "private" / "dryrun"))
    for name in ("STATE", "TRACK", "REPORTS", "HASHES", "START", "FIRST_REBALANCE", "LIVE_DAYS"):
        monkeypatch.setattr(joe20, name, getattr(joe20, name))               # restored after the test
        monkeypatch.setattr(joe100q, name, getattr(joe100q, name))
    monkeypatch.setattr(joe100q, "sec_dir", joe100q.sec_dir)
    hashes = (tmp / "archive" / "hashes.csv").read_text()
    asked = len(vendor.requests)
    for day in [d for d in market.days if D(2026, 12, 16) <= d <= D(2027, 1, 8)]:
        dryrun.daily(today=day + dt.timedelta(days=1))
    assert len(vendor.requests) == asked                                     # never asks EODHD for a ranking
    for name in ("joe20", "joe100q"):
        state = json.loads((tmp / "private" / "dryrun" / name / "state.json").read_text())
        assert state["started"] == "2026-12-16" and state["last_date"] == "2026-12-30"
        assert "rebalance 2026-12" in state["done"] and state["pending"] is None
        with (tmp / "private" / "dryrun" / name / "track.csv").open() as f:
            assert [r["date"] for r in csv.DictReader(f)][0] == "2026-12-16"
    assert (tmp / "private" / "dryrun" / "summary.md").exists()
    assert not (tmp / "state" / "joe20.json").exists() and not (tmp / "state" / "joe100q.json").exists()
    assert (tmp / "archive" / "hashes.csv").read_text() == hashes          # the public hashes untouched
