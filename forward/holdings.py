"""A portfolio held as a real broker holds it (PREREGISTRATION-JOE20.md, section 2): whole shares bought and sold at the
closing price, dividends paid in cash, splits applied to the shares held, and the rest in cash.

The rules are §20's: at each close the thermostat measures the stock holdings' volatility over the last 21 daily returns; if
its share differs from the share in stocks by more than 2 points, every holding is traded to the new share x its weight;
otherwise the share is left where it drifted, and a holding is traded back only when it is more than 0.5% of the portfolio
off its weight. Each trade is a whole number of shares: the nearest to the target, a tie to the even number (the rule
Tangent Atlas's ledger trades by). The SEC fee is paid on sales.

Tangent Atlas's ledger and its five-year history run the same arithmetic in C# (`ThermostatPortfolio`), proven against this
file by a parity test on synthetic prices.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from . import rules

SHARE_BAND = 0.02        # the thermostat trades only when its target differs from the stock share by more than 2 points
WEIGHT_BAND = 0.005      # otherwise a holding is traded back when it is more than 0.5% of the portfolio off its target
SALE_FEE = 0.000021      # the SEC fee, 0.21 bp on sales


def whole(shares: float) -> int:
    """The nearest whole number of shares, a tie to the even number."""
    return int(round(shares))


@dataclass
class Portfolio:
    """Whole shares of each listing, plus cash earning nothing."""
    weights: dict[str, float]                       # Constant Weight targets, set at each rebalance
    target: float                                   # the volatility target
    shares: dict[str, int] = field(default_factory=dict)
    cash: float = 0.0
    sleeve_returns: list[float] = field(default_factory=list)
    stocks_after: float = 0.0                       # the stock holdings' value after the last close's trades

    def stocks(self, closes: dict[str, float]) -> float:
        return sum(n * closes[c] for c, n in self.shares.items())

    def value(self, closes: dict[str, float]) -> float:
        return self.cash + self.stocks(closes)

    def _trade_to(self, targets: dict[str, float], closes: dict[str, float]) -> None:
        """Each listing to the whole number of shares nearest its target value."""
        for code in sorted(set(self.shares) | set(targets)):
            have = self.shares.get(code, 0)
            want = whole(targets.get(code, 0.0) / closes[code])
            if want < have:
                self.cash += (have - want) * closes[code] * (1 - SALE_FEE)
            else:
                self.cash -= (want - have) * closes[code]
            if want > 0:
                self.shares[code] = want
            else:
                self.shares.pop(code, None)

    def _measured(self) -> float:
        volatility = rules.volatility(self.sleeve_returns[-rules.WINDOW:])
        return 1.0 if volatility <= 0 else min(1.0, self.target / volatility)

    def start(self, closes: dict[str, float]) -> None:
        """Invest at the thermostat's first reading (the sleeve's returns so far set it)."""
        value = self.value(closes)
        share = self._measured()
        self._trade_to({c: value * share * w for c, w in self.weights.items()}, closes)
        self.stocks_after = self.stocks(closes)

    def corporate_actions(self, closes: dict[str, float], dividends: dict[str, float], splits: dict[str, float]) -> float:
        """A day's splits and dividends, before its close is traded: a split multiplies the shares held (a fraction left
        over is paid in cash at the close); a dividend is paid in cash on the shares held, on its ex-date. Returns the
        dividends paid."""
        for code, ratio in splits.items():
            if code in self.shares:
                after = self.shares[code] * ratio
                kept = math.floor(after + 1e-9)
                self.cash += (after - kept) * closes[code]
                self.shares[code] = kept
                if kept == 0:
                    del self.shares[code]
        paid = sum(self.shares.get(code, 0) * amount for code, amount in dividends.items())
        self.cash += paid
        return paid

    def close(self, closes: dict[str, float], dividends: dict[str, float] | None = None, splits: dict[str, float] | None = None) -> float:
        """One close: returns the stock sleeve's return (dividends included). Then the thermostat and the weights are
        checked, and traded."""
        paid = self.corporate_actions(closes, dividends or {}, splits or {})
        stocks = self.stocks(closes)
        sleeve = (stocks + paid) / self.stocks_after - 1 if self.stocks_after else 0.0
        self.sleeve_returns = (self.sleeve_returns + [sleeve])[-(rules.WINDOW + 5):]
        value = self.cash + stocks
        current = stocks / value
        target = self._measured()
        if abs(target - current) > SHARE_BAND:
            self._trade_to({c: value * target * w for c, w in self.weights.items()}, closes)     # every holding
        else:
            targets = {c: value * current * w for c, w in self.weights.items()}
            off = {c: t for c, t in targets.items() if abs(self.shares.get(c, 0) * closes[c] - t) > WEIGHT_BAND * value}
            if off:
                keep = {c: n * closes[c] for c, n in self.shares.items() if c not in off}
                self._trade_to({**keep, **off}, closes)
        self.stocks_after = self.stocks(closes)
        return sleeve

    def rebalance(self, values: dict[str, float], closes: dict[str, float]) -> None:
        """New members and weights (market value at the rebalance close); every holding traded to its target at the share now
        in stocks."""
        total = sum(values.values())
        self.weights = {c: v / total for c, v in values.items()}
        value = self.value(closes)
        share = self.stocks(closes) / value if value else 0.0
        self._trade_to({c: value * share * w for c, w in self.weights.items()}, closes)
        self.stocks_after = self.stocks(closes)
