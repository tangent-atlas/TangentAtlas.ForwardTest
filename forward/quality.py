"""The quality ranking of the Joe 100 by Quality at 18% (PREREGISTRATION-JOE100Q.md): the 100 most profitable of the 200 largest
US companies, by the SEC filings each had made by the ranking day.

It is the rule of the December 13, 2026 study (BackTest tag archive/sharpe-products, research/sharpe/profit_vs_cap.py,
the portfolio named PROF100of200), applied to the forward test's own market-value ranking (forward/ranking.py) instead of
the S&P 500's members:

- **The universe:** the 200 largest companies of the market-value ranking on the ranking day (one line per company, as
  ranked there), each with its SEC CIK.
- **Profitability** (Novy-Marx, 2013), from the SEC's XBRL company facts, using only facts FILED on or before the ranking
  day, each fiscal year as first reported:
  - gross profit / total assets, from 10-K filings for a full fiscal year (350 to 380 days); gross profit is the
    GrossProfit fact, or revenue less cost of revenue (the tags in REVENUE and COST);
  - a company that has never reported a gross profit or a cost of revenue (banks, insurers, some service companies) is
    ranked by net income / total assets (return on assets) instead.
  Total assets are those at the same fiscal year end; a year is known on the later of the two facts' filing dates. The
  latest fiscal year known is used, if it ended no more than 550 days before the ranking day.
- **The rank:** each company's percentile within its own group (gross profitability, or return on assets), so the two
  measures need not be comparable; most profitable first; ties by the measure itself, then by market value.
- **Size:** the first 100. They are held cap-weighted, as the Joe 20 by Size at 18% is.

A company with no CIK, no company facts, or no fiscal year known within 550 days is not ranked.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

UNIVERSE = 200                     # the largest companies examined
SIZE = 100                         # the most profitable of them held
FRESH_DAYS = 550                   # the latest fiscal year must have ended within this many days of the ranking day
YEAR_DAYS = (350, 380)             # a fact's period is a full fiscal year

REVENUE = ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet",
           "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueGoodsNet"]
NET_INCOME = ["NetIncomeLoss", "ProfitLoss", "NetIncomeLossAvailableToCommonStockholdersBasic"]
COST = ["CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold",
        "CostOfGoodsAndServiceExcludingDepreciationDepletionAndAmortization"]


@dataclass(frozen=True)
class Year:
    end: dt.date           # the fiscal year's end
    known: dt.date         # the later filing date of the measure's facts
    value: float           # the measure: gross profit / assets, or net income / assets


@dataclass(frozen=True)
class Facts:
    kind: str              # "gpa" (gross profit to assets) or "roa" (net income to assets)
    years: list[Year]


@dataclass(frozen=True)
class Scored:
    rank: int
    code: str
    cik: str
    kind: str
    value: float
    percentile: float
    end: dt.date
    market_value: Decimal


def _date(text) -> dt.date:
    return dt.date.fromisoformat(str(text)[:10])


def annual(gaap: dict, tag: str) -> list[tuple[dt.date, dt.date, float]]:
    """A tag's full-fiscal-year values in USD from 10-K filings: (period end, filed, value)."""
    rows = []
    for unit in ((gaap.get(tag) or {}).get("units") or {}).get("USD", []) or []:
        if not str(unit.get("form", "")).startswith("10-K"):
            continue
        end = _date(unit["end"])
        if "start" in unit and unit["start"]:
            days = (end - _date(unit["start"])).days
            if not YEAR_DAYS[0] <= days <= YEAR_DAYS[1]:
                continue
        rows.append((end, _date(unit["filed"]), float(unit["val"])))
    return rows


def first_filed(*series: list[tuple[dt.date, dt.date, float]]) -> dict[dt.date, tuple[dt.date, float]]:
    """Each fiscal year end as first reported, across the tags in order: {end: (filed, value)}."""
    rows = [r for s in series for r in s]
    out: dict[dt.date, tuple[dt.date, float]] = {}
    for end, filed, value in sorted(rows, key=lambda r: r[1]):      # stable: the first tag wins a tie
        if end not in out:
            out[end] = (filed, value)
    return out


def facts_of(companyfacts) -> Facts | None:
    """A company's profitability by fiscal year, from its SEC company facts (None if it can't be measured)."""
    if not companyfacts:
        return None
    gaap = (companyfacts.get("facts") or {}).get("us-gaap") or {}
    assets = first_filed(annual(gaap, "Assets"))
    if not assets:
        return None
    kind = "gpa"
    numerator = first_filed(annual(gaap, "GrossProfit"))
    if not numerator:
        revenue = first_filed(*[annual(gaap, t) for t in REVENUE])
        cost = first_filed(*[annual(gaap, t) for t in COST])
        if revenue and cost:
            numerator = {end: (max(revenue[end][0], cost[end][0]), revenue[end][1] - cost[end][1])
                         for end in revenue if end in cost}
    if not numerator:
        kind = "roa"
        numerator = first_filed(*[annual(gaap, t) for t in NET_INCOME])
    if not numerator:
        return None
    years = [Year(end, max(filed, assets[end][0]), value / assets[end][1])
             for end, (filed, value) in numerator.items() if end in assets and assets[end][1] > 0]
    return Facts(kind, sorted(years, key=lambda y: y.end)) if years else None


def latest(facts: Facts, day: dt.date) -> Year | None:
    """The latest fiscal year known by the ranking day, if it ended within FRESH_DAYS of it."""
    known = [y for y in facts.years if y.known <= day]
    if not known:
        return None
    year = max(known, key=lambda y: y.end)
    return year if year.end >= day - dt.timedelta(days=FRESH_DAYS) else None


def _percentiles(values: list[float]) -> list[float]:
    """Each value's percentile within the list: its average rank (1 the lowest) / the count, as pandas' rank(pct=True)."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return [r / len(values) for r in ranks]


def rank(companies, facts: dict[str, Facts | None], day: dt.date, universe: int | None = None, size: int | None = None) -> list[Scored]:
    """The most profitable `size` of the `universe` largest `companies` (forward/ranking.py's Ranked, largest first), by
    their facts keyed by CIK."""
    universe, size = universe or UNIVERSE, size or SIZE
    rows = []
    for c in list(companies)[:universe]:
        f = facts.get(c.cik) if c.cik else None
        year = latest(f, day) if f else None
        if year is not None:
            rows.append((c, f.kind, year))
    scored = []
    for kind in ("gpa", "roa"):
        group = [r for r in rows if r[1] == kind]
        for (c, k, year), pct in zip(group, _percentiles([r[2].value for r in group])):
            scored.append((pct, year.value, c.value, c, k, year))
    scored.sort(key=lambda s: (-s[0], -s[1], -s[2], s[3].cik))
    return [Scored(i + 1, c.code, c.cik, k, year.value, pct, year.end, c.value)
            for i, (pct, _, _, c, k, year) in enumerate(scored[:size])]
