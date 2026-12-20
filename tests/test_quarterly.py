"""The Joe 10's and the tiers' quarterly ranking, read from the answers kept for the day (amendment of December 15, 2026):
the same ranking as the Joe 20 by Size at 18%'s, never the vendor's screener. A simulated vendor; no network."""
import datetime as dt

import pytest

from forward import answers, joe10, joe20, quarterly, tiers
from tests.test_joe20 import CODES, FakeVendor, ledger_export, world   # noqa: F401  (world is a fixture)


def kept(world):
    tmp, market, vendor = world
    joe20.prepare(ledger_export(tmp / "export", vendor))        # the Joe 20's first ranking keeps and publishes the answers
    return vendor, len(vendor.requests)


def test_the_joe10_and_the_tiers_take_the_largest_companies_of_the_kept_ranking(world):
    vendor, asked = kept(world)
    ten = joe10.rank_as_of(dt.date(2026, 12, 11))
    assert ten["ranked"] == "2026-12-11" and len(ten["shares"]) == 10 and set(ten["shares"]) <= set(CODES)
    fifty = tiers.quarterly.shares(dt.date(2026, 12, 11), 50)
    assert len(fifty["shares"]) == 50 and set(ten["shares"]) <= set(fifty["shares"])      # the 10 largest are among the 50
    assert all(ten["shares"][c] == fifty["shares"][c] == 10_000_000_000 - CODES.index(c) * 100_000_000 for c in ten["shares"])
    assert len(vendor.requests) == asked                         # read from the kept answers alone: nothing asked of the vendor


def test_it_is_the_joe_20s_own_ranking(world):
    vendor, _ = kept(world)
    twenty = joe20.rank_on(joe20.FIRST_RANKING, [], dt.date(2026, 12, 15))
    assert list(joe10.rank_as_of(dt.date(2026, 12, 11))["shares"]) == list(twenty["values"])[:10]


def test_a_ranking_day_with_no_kept_answers_stops_the_run_instead_of_asking_the_vendor(world):
    tmp, market, vendor = world
    with pytest.raises(answers.MissingAnswer, match="2026-09-11"):
        quarterly.shares(dt.date(2026, 9, 11), 10)
    assert vendor.requests == []


def test_a_ranking_that_cannot_fill_the_size_stops_the_run(world):
    kept(world)
    with pytest.raises(RuntimeError, match="are needed"):
        quarterly.shares(dt.date(2026, 12, 11), 1000)
