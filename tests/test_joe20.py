"""The Joe 20 by Size at 18% (PREREGISTRATION-JOE20.md): its first ranking from kept answers, the warm-up, the start at the close of
December 31, 2026, and a quarterly ranking asked of the vendor on its evening. A simulated vendor and market; no network."""
import csv
import datetime as dt
import json

import pytest

from forward import answers, beta, common, joe10, joe20
from tests.test_joe10 import FakeMarket

CODES = [f"C{i:03d}" for i in range(60)]


class FakeVendor:
    """Answers as EODHD gives them, from the fake market: company C000 is the largest, then C001, and so on."""

    def __init__(self, market):
        self.market = market
        self.requests = []

    def fetch(self, path, query):
        self.requests.append(f"{path}?{query}" if query else path)
        q = dict(part.split("=", 1) for part in query.split("&") if "=" in part)
        if path == "eod-bulk-last-day/US":
            day = dt.date.fromisoformat(q["date"])
            rows = [{"code": c, "date": q["date"], "close": s[day]["close"], "volume": 1_000_000}
                    for c, s in self.market.series.items() if day in s]
            return json.dumps(rows).encode()
        if path == "exchange-symbol-list/US":
            if q.get("delisted"):
                return b"[]"
            return json.dumps([{"Code": c, "Type": "Common Stock" if c != "SPY" else "ETF", "Exchange": "NYSE"} for c in self.market.series]).encode()
        code = path.split("/")[1][:-3]
        if path.startswith("fundamentals/"):
            i = CODES.index(code)
            return json.dumps({"General": {"Name": f"{code} Inc", "Type": "Common Stock", "Exchange": "NYSE", "CIK": str(1000 + i),
                                           "AddressData": {"Country": "United States"}},
                               "outstandingShares": {"quarterly": {"0": {"dateFormatted": "2026-09-30", "shares": 10_000_000_000 - i * 100_000_000}}},
                               "SharesStats": {"SharesOutstanding": 10_000_000_000 - i * 100_000_000}}).encode()
        if path.startswith("splits/"):
            return b"[]"
        if path.startswith("eod/"):
            return b'[{"date": "2025-06-02"}]'
        raise AssertionError(path)


@pytest.fixture
def world(tmp_path, monkeypatch):
    market = FakeMarket(CODES + ["SPY"], dt.date(2027, 4, 30), holidays={dt.date(2026, 11, 26), dt.date(2026, 12, 25), dt.date(2027, 1, 1)})
    vendor = FakeVendor(market)
    monkeypatch.setattr(common.eodhd, "daily", market.daily)
    monkeypatch.setattr(common.eodhd, "dividends", lambda code, start, end: {})
    monkeypatch.setattr(common.eodhd, "splits", lambda code, start, end: {})
    monkeypatch.setattr(answers, "fetch", vendor.fetch)
    monkeypatch.setattr(joe20, "STATE", tmp_path / "state" / "joe20.json")
    monkeypatch.setattr(joe20, "TRACK", tmp_path / "data" / "joe20.csv")
    monkeypatch.setattr(joe20, "REPORTS", tmp_path / "reports")
    monkeypatch.setattr(joe20, "HASHES", tmp_path / "archive" / "hashes.csv")
    monkeypatch.setenv("ANSWERS_DIR", str(tmp_path / "private" / "answers"))
    return tmp_path, market, vendor


def ledger_export(folder, vendor):
    """What the ledger's run keeps on the evening of December 11: its answers, here asked of the fake vendor."""
    from forward import ranking
    store = answers.Store(folder, live=True)
    ranking.Builder(ranking.Source(store), parallelism=1).build(joe20.FIRST_RANKING)
    return folder


def test_the_joe20_starts_at_the_close_of_december_31_and_ranks_live_in_march(world):
    tmp, market, vendor = world
    export = ledger_export(tmp / "export", vendor)
    joe20.prepare(export)
    kept = tmp / "private" / "answers" / "2026-12-11"
    assert (kept / "index.tsv").exists() and (kept / "manifest.tsv").exists()
    with (tmp / "archive" / "hashes.csv").open() as f:
        assert [r["file"] for r in csv.DictReader(f)] == ["answers/2026-12-11/manifest.tsv"]

    with pytest.raises(SystemExit):
        joe20.init(today=dt.date(2026, 12, 18))               # not before the rebalance's close
    asked = len(vendor.requests)
    joe20.init(today=dt.date(2026, 12, 21))
    assert len(vendor.requests) == asked                       # the first ranking from the kept answers alone
    state = joe20.load()
    assert state["started"] is None
    day = joe20.FIRST_RANKING
    value = lambda c: market.series[c][day]["close"] * (10_000_000_000 - CODES.index(c) * 100_000_000)
    assert sorted(state["portfolio"]["weights"]) == sorted(sorted(CODES, key=value, reverse=True)[:20])
    assert abs(sum(state["portfolio"]["weights"].values()) - 1) < 1e-12

    for day in [d for d in market.days if dt.date(2026, 12, 22) <= d <= dt.date(2027, 3, 31)]:
        state = joe20.load()
        joe20.advance(state, today=day + dt.timedelta(days=1))  # the run after each close (00:30 UTC the next day)
    state = joe20.load()
    assert state["started"] == "2026-12-31"
    with joe20.TRACK.open() as f:
        rows = list(csv.DictReader(f))
    assert rows[0]["date"] == "2026-12-31" and float(rows[0]["joe20"]) == pytest.approx(1.0) and rows[0]["spy"] == "1.00000000"
    assert "rank 2027-03" in state["done"] and "rebalance 2027-03" in state["done"]
    assert (tmp / "private" / "answers" / "2027-03-12" / "manifest.tsv").exists()      # March asked of the vendor and kept
    assert len(state["portfolio"]["weights"]) == 20
    assert all(isinstance(n, int) and n > 0 for n in state["portfolio"]["shares"].values())   # whole shares
    assert "units" not in state["portfolio"]
    assert len(state["kept"]) <= 300
    assert joe20.report("2027-02") is not None


def test_a_ranking_found_too_late_is_never_asked_of_the_vendor(world):
    tmp, market, vendor = world
    with pytest.raises(answers.MissingAnswer):
        joe20.rank_on(dt.date(2027, 3, 12), [], today=dt.date(2027, 3, 25))


def test_the_portfolio_uses_its_own_target(world):
    p = joe10.Portfolio({"A": 1.0}, target=0.18)
    p.sleeve_returns = [0.02, -0.02] * 11
    p.units, p.cash, p.stocks_after = {}, 1.0, 0.0
    p.start({"A": 1.0})
    expected = min(1.0, 0.18 / common.rules.volatility(p.sleeve_returns[-21:]))
    assert p.stocks_after == pytest.approx(expected)


def rows_of(path):
    with path.open() as f:
        return {r["date"]: r for r in csv.DictReader(f)}


def run_through(market, first, last):
    for day in [d for d in market.days if first <= d <= last]:
        joe20.advance(joe20.load(), today=day)


def started(world):
    tmp, market, vendor = world
    joe20.prepare(ledger_export(tmp / "export", vendor))
    joe20.init(today=dt.date(2026, 12, 21))
    run_through(market, dt.date(2026, 12, 22), dt.date(2027, 1, 8))
    return tmp, market


def test_a_corrected_close_restates_the_day_and_says_so(world):
    tmp, market = started(world)
    before = rows_of(joe20.TRACK)
    held = next(r for r in joe20.load()["recent"] if r["date"] == "2027-01-08")
    code = max(held["shares"], key=held["shares"].get)
    corrected = dt.date(2027, 1, 8)
    market.series[code][corrected]["close"] += 1.0
    run_through(market, dt.date(2027, 1, 11), dt.date(2027, 1, 11))
    after = rows_of(joe20.TRACK)
    assert float(after["2027-01-08"]["joe20"]) - float(before["2027-01-08"]["joe20"]) == pytest.approx(held["shares"][code] / 1e6, abs=2e-8)
    assert {d for d in before if after[d] != before[d]} == {"2027-01-08"}
    log = list(csv.DictReader((joe20.TRACK.parent / "revisions.csv").open()))
    assert [(r["through"], r["series"], r["date"], r["column"], r["was"]) for r in log] == [
        ("2027-01-11", "joe20", "2027-01-08", "joe20", before["2027-01-08"]["joe20"])]

    # Ten days on, the day is settled: a later correction changes nothing published.
    settled = rows_of(joe20.TRACK)["2027-01-08"]
    run_through(market, dt.date(2027, 1, 12), dt.date(2027, 1, 19))
    market.series[code][corrected]["close"] += 1.0
    run_through(market, dt.date(2027, 1, 20), dt.date(2027, 1, 20))
    assert rows_of(joe20.TRACK)["2027-01-08"] == settled


def test_spys_total_return_counts_its_dividend(world):
    tmp, market = started(world)
    # A 1% dividend on January 11: the vendor scales every adjusted close before it down, and leaves the closes alone.
    ex = dt.date(2027, 1, 11)
    before = rows_of(joe20.TRACK)
    for day, bar in market.series["SPY"].items():
        if day < ex:
            bar["adjusted"] *= 0.99
    run_through(market, ex, ex)
    after = rows_of(joe20.TRACK)
    close = lambda day: market.series["SPY"][dt.date.fromisoformat(day)]["close"]
    assert float(after["2027-01-11"]["spy"]) / float(after["2027-01-08"]["spy"]) == pytest.approx(close("2027-01-11") / close("2027-01-08") / 0.99, abs=1e-7)
    assert all(after[d] == before[d] for d in before)
