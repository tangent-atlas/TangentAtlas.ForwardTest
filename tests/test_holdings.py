"""A portfolio held as a real broker holds it (forward/holdings.py): whole shares, cash dividends, splits, and §20's bands."""
import pytest

from forward import holdings, rules


def seeded(weights, target=0.15, cash=1_000_000.0, step=0.01):
    p = holdings.Portfolio(dict(weights), target, cash=cash)
    p.sleeve_returns = [step, -step] * 11
    return p


def test_trades_are_whole_shares_the_nearest_and_a_tie_to_the_even():
    assert [holdings.whole(x) for x in (10.4, 10.6, 10.5, 11.5, 0.5)] == [10, 11, 10, 12, 0]
    p = seeded({"A": 0.6, "B": 0.4}, target=1.0)          # fully invested: the measure is 1
    p.start({"A": 300.0, "B": 70.0})
    assert p.shares == {"A": 2000, "B": 5714}              # 600,000 / 300; 400,000 / 70 = 5,714.29
    assert p.cash == pytest.approx(1_000_000 - 2000 * 300 - 5714 * 70)
    assert p.value({"A": 300.0, "B": 70.0}) == pytest.approx(1_000_000)


def test_a_dividend_is_paid_in_cash_and_counts_in_the_sleeves_return():
    p = seeded({"A": 1.0}, target=1.0)
    p.start({"A": 100.0})
    cash = p.cash
    sleeve = p.close({"A": 99.0}, dividends={"A": 1.0})   # ex-date: the price drops by the dividend
    assert sleeve == pytest.approx(0.0)                    # no loss: the dividend is part of the return
    assert p.shares == {"A": 10_000}                       # the measure didn't move past the band: nothing traded
    assert p.cash == pytest.approx(cash + 10_000)


def test_a_split_multiplies_the_shares_and_pays_a_fraction_in_cash():
    p = seeded({"A": 1.0}, target=1.0, cash=1_000.0)
    p.start({"A": 300.0})                                  # 3 shares
    assert p.shares == {"A": 3}
    p.corporate_actions({"A": 200.0}, {}, {"A": 1.5})      # 3-for-2: 4.5 shares, half a share in cash
    assert p.shares == {"A": 4}
    assert p.cash == pytest.approx(1_000 - 900 + 100)


def test_past_the_band_every_holding_trades_and_inside_it_only_a_holding_off_its_weight():
    codes = ["A", "B", "C", "D", "E"]
    flat = {c: 100.0 for c in codes}
    p = seeded({c: 0.2 for c in codes}, target=0.15)
    p.start(flat)
    measured = min(1.0, 0.15 / rules.volatility(p.sleeve_returns[-rules.WINDOW:]))
    assert p.stocks(flat) / 1_000_000 == pytest.approx(measured, abs=5 * 50 / 1_000_000)   # half a share of each, at $100

    # A calm day: the measure stays within two points.  A, up 4%, is more than 0.5% of the portfolio over its weight and is
    # sold back; the others are a little under theirs, within the band, and untouched.
    held = dict(p.shares)
    p.close({**flat, "A": 104.0})
    assert p.shares["A"] < held["A"]
    assert all(p.shares[c] == held[c] for c in codes[1:])

    # A storm: the measure falls far below the share held, and every holding is sold down to it.
    p.sleeve_returns = [0.05, -0.05] * 11
    held = dict(p.shares)
    p.close({**flat, "A": 104.0})
    assert all(p.shares[c] < held[c] for c in codes)


def test_the_fee_is_paid_on_sales():
    p = seeded({"A": 1.0}, target=1.0, cash=10_000.0)
    p.start({"A": 100.0})
    p._trade_to({}, {"A": 100.0})
    assert p.shares == {}
    assert p.cash == pytest.approx(10_000 * (1 - holdings.SALE_FEE))
