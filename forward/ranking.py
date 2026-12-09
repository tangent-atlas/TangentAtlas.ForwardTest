"""The ranking (TA500 rules), from EODHD's answers: the method of PREREGISTRATION-JOE20.md, section 2.

An independent implementation of the ledger's ranking (TangentAtlas.LedgerService, src/AtlasLedger.Server/Ranking:
RankingBuilder, RankingRules, CompanyFacts, EodhdRankingSource, RankingCorrections). The two are kept separate and proven to
give the same ranking from the same answers (forward/parity.py; decision of December 8, 2026). A change to either is made to
both, and the parity check run again.

The method:
  * The pool: the day's close for every US listing (EODHD's bulk file, which still lists companies since delisted), the
    1,000 most traded by value that day among listings that may be common stock on the NYSE or Nasdaq, plus every company in
    the previous quarterly ranking.
  * Each listing's company data: name, CIK, type (the vendor's ADR flag marks a depositary receipt), head-office country (from
    its address), exchange, first close on record, quarterly shares outstanding, the vendor's count today, and its splits,
    each split checked against the closes around it.
  * Shares as they stood on the day (the split rule): EODHD restates past counts for later splits, but not always, and never
    past closes. Each reported count is read as restated for none, some or all of the splits after it, whichever makes the
    series smoothest; a split is applied only if the closes around it bear it out; a count that leaves its neighbours by half
    and comes straight back is replaced by the one before.
  * The rules: common stock of a company with its head office in the US, listed on the NYSE or Nasdaq, no partnership or
    depositary receipt, traded twelve months, priced, with shares reported. Share classes are one company (by CIK), valued at
    its largest class's shares x close and held through the class with the most shares traded that day.

Numbers are Decimal, as the ledger's are, so the two agree to the cent.
"""
from __future__ import annotations

import datetime as dt
import math
import re
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from decimal import ROUND_HALF_EVEN, Decimal, localcontext

from .answers import Store

EXAMINE = 1000                      # listings most traded by value that are examined
KEEP = 300                          # companies kept in a ranking (and examined again at the next one)
SEASONING_MONTHS = 12
MAXIMUM_DAYS_BACK = 7               # a ranking day the market was closed ranks at the last close in the week before it
SPLIT_EVIDENCE_FROM = dt.date(2020, 1, 1)
EXCHANGES = {"NYSE", "NASDAQ"}
US_NAMES = {"US", "USA", "UNITED STATES", "UNITED STATES OF AMERICA"}
JUMP = Decimal("1.5")               # a change between two counts treated as a jump (half, either way)
DISTINCT = 0.2                      # a spin-off's ratio must be this far from 1 for a count to be read as restated for it
TIE = 1e-9                          # a tie is read as restated, the vendor's practice
SWITCH = 0.1                        # reading a quarter as restated through a different time must save more than a 10% jump

_PARTNERSHIP = re.compile(r"(\bL\.?\s?P\.?|\bLimited Partnership)\s*$", re.IGNORECASE)
_DEPOSITARY = re.compile(r"\b(ADR|ADS|American Depositary)\b", re.IGNORECASE)


# ---- the vendor's corrections (RankingCorrections.cs), each with its source ----

@dataclass(frozen=True)
class CountryCorrection:
    code: str
    before: dt.date
    country: str
    source: str


@dataclass(frozen=True)
class SplitCorrection:
    code: str
    date: dt.date
    ratio: Decimal
    source: str


COUNTRY_CORRECTIONS = [
    CountryCorrection("BAM", dt.date(2025, 3, 18), "Canada",
                      "Brookfield Asset Management Ltd., Form 10-K for 2024 (CIK 1937926), filed 2025-03-18"),
]
SPLIT_CORRECTIONS = [
    SplitCorrection("HON", dt.date(2026, 6, 29), Decimal("0.5"),
                    "Honeywell press release, June 29, 2026 (spin-off completed; 1-for-2 reverse split effective); "
                    "10-Q for June 30, 2026: 316,940,010 shares"),
]


def country_on(code: str, vendor_country: str, day: dt.date) -> str:
    for c in COUNTRY_CORRECTIONS:
        if c.code.upper() == code.upper() and day < c.before:
            return c.country
    return vendor_country


# ---- splits and share counts (ShareSplit.cs, CompanyFacts.cs) ----

def _round_even(value: Decimal) -> Decimal:
    return value.to_integral_value(rounding=ROUND_HALF_EVEN)


@dataclass(frozen=True)
class Split:
    date: dt.date
    ratio: Decimal                      # new shares for each old one
    price_ratio: Decimal | None = None  # the close before ÷ the close on (or first after) the day
    source: str | None = None

    @property
    def simple(self) -> bool:
        """A real split is a ratio of small whole numbers (2, 3:2, 1-for-8); a spin-off recorded as a split isn't (1.324)."""
        for denominator in range(1, 11):
            numerator = self.ratio * denominator
            whole = _round_even(numerator)
            if whole >= 1 and abs(numerator - whole) < Decimal("0.0001"):
                return True
        return False

    @property
    def confirmed(self) -> bool:
        """Applied only if simple and the closes bear it out (or there are no closes to say)."""
        if not self.simple:
            return False
        moved = self.price_ratio
        if moved is None or moved <= 0:
            return True
        return abs(math.log(float(moved)) - math.log(float(self.ratio))) < abs(math.log(float(moved)))


def _distinct_by_date(splits) -> list[Split]:
    seen, out = set(), []
    for s in splits:
        if s.date not in seen:
            seen.add(s.date)
            out.append(s)
    return out


def _product(splits) -> Decimal:
    p = Decimal(1)
    for s in splits:
        p *= s.ratio
    return p


def _is_far(a: Decimal, b: Decimal) -> bool:
    return a > b * JUMP or b > a * JUMP


def _distance(a: Decimal, b: Decimal) -> float:
    return abs(math.log(float(a / b)))


@dataclass
class Company:
    code: str
    cik: str
    name: str
    security_type: str
    country: str
    exchange: str
    first_close: dt.date | None
    shares: list[tuple[dt.date, Decimal]]       # reported quarterly counts, oldest first, as the vendor states them today
    splits: list[Split]
    current_shares: Decimal | None = None       # the vendor's count today, in today's units
    _counts: list[tuple[dt.date, Decimal]] | None = field(default=None, repr=False, compare=False)
    _outliers: list[tuple[dt.date, Decimal]] | None = field(default=None, repr=False, compare=False)

    def counts(self) -> list[tuple[dt.date, Decimal]]:
        if self._counts is None:
            self._read()
        return self._counts

    def outliers(self) -> list[tuple[dt.date, Decimal]]:
        if self._counts is None:
            self._read()
        return self._outliers

    def shares_on(self, day: dt.date) -> Decimal:
        """Shares outstanding as they stood on `day`: the latest count reported by then, in that day's units."""
        with localcontext() as ctx:
            ctx.prec = 28
            reported = [row for row in self.counts() if row[0] <= day]
            if not reported:
                return Decimal(0)
            after = _product(s for s in _distinct_by_date(self.splits) if s.confirmed and s.date > day)
            return reported[-1][1] / after

    def _read(self) -> None:
        with localcontext() as ctx:
            ctx.prec = 28
            raw, seen = [], set()
            for row in sorted((r for r in self.shares if r[1] > 0), key=lambda r: r[0]):   # stable: the first of a day
                if row[0] not in seen:
                    seen.add(row[0])
                    raw.append(row)
            if not raw:
                self._counts, self._outliers = [], []
                return
            records = sorted((s for s in _distinct_by_date(self.splits)
                              if s.confirmed or abs(math.log(float(s.ratio))) > math.log(1 + DISTINCT)), key=lambda s: s.date)
            later = [[s for s in records if s.date > row[0]] for row in raw]
            options = []
            for i, row in enumerate(raw):
                opts = []
                for applied in range(len(later[i]) + 1):
                    up = _product(s for s in later[i][applied:] if s.confirmed)
                    down = _product(s for s in later[i][:applied] if not s.confirmed)
                    opts.append(row[1] * up / down)
                options.append(opts)

            def through(i, applied):
                after = dt.date.min if applied == 0 else later[i][applied - 1].date
                before = dt.date.max if applied == len(later[i]) else later[i][applied].date
                return after, before

            def consistent(i, a, j, b):
                (a_after, a_before), (b_after, b_before) = through(i, a), through(j, b)
                return a_after < b_before and b_after < a_before

            cost = [[0.0] * len(o) for o in options]
            came = [[0] * len(o) for o in options]
            for s in range(len(options[0])):
                cost[0][s] = TIE * (len(options[0]) - 1 - s)
            for i in range(1, len(raw)):
                for s in range(len(options[i])):
                    best = math.inf
                    for b in range(len(options[i - 1])):
                        total = cost[i - 1][b] + _distance(options[i][s], options[i - 1][b]) + (0 if consistent(i - 1, b, i, s) else SWITCH)
                        if total < best:
                            best, came[i][s] = total, b
                    cost[i][s] = best + TIE * (len(options[i]) - 1 - s)
            last = len(raw) - 1
            today = self.current_shares if self.current_shares is not None and self.current_shares > 0 else None
            end, end_cost = 0, math.inf
            for s in range(len(options[last])):
                c = cost[last][s] + (_distance(options[last][s], today) if today is not None else 0)
                if c < end_cost:
                    end, end_cost = s, c
            states = [0] * len(raw)
            states[last] = end
            for i in range(last, 0, -1):
                states[i - 1] = came[i][states[i]]
            counts, outliers = [], []
            for i, row in enumerate(raw):
                shares = options[i][states[i]]
                following = options[i + 1][states[i + 1]] if i + 1 < len(raw) else today
                if counts and following is not None and _is_far(shares, counts[-1][1]) and _is_far(shares, following) \
                        and not _is_far(counts[-1][1], following):
                    outliers.append(row)
                    counts.append((row[0], counts[-1][1]))
                    continue
                counts.append((row[0], shares))
            self._counts, self._outliers = counts, outliers


def corrected(company: Company) -> Company:
    corrections = [c for c in SPLIT_CORRECTIONS if c.code.upper() == company.code.upper()]
    if not corrections:
        return company
    days = {c.date for c in corrections}
    splits = [s for s in company.splits if s.date not in days] + [Split(c.date, c.ratio, source=c.source) for c in corrections]
    return replace(company, splits=sorted(splits, key=lambda s: s.date), _counts=None, _outliers=None)


# ---- reading the vendor's answers (EodhdRankingSource.cs) ----

def _prop(element, name):
    return element.get(name) if isinstance(element, dict) else None


def _text(value) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, Decimal):
        return str(value)
    return ""


def _number(value) -> Decimal | None:
    if isinstance(value, Decimal):
        return value if value.is_finite() else None
    if isinstance(value, str):
        try:
            d = Decimal(value.strip())
        except Exception:
            return None
        return d if d.is_finite() else None
    return None


def _date(text: str) -> dt.date | None:
    try:
        return dt.date.fromisoformat(text) if len(text) == 10 else None
    except ValueError:
        return None


def code_of(text: str) -> str:
    return text.strip().replace(".", "-").upper()


def head_office(general) -> str:
    country = _text(_prop(_prop(general, "AddressData"), "Country")).strip()
    return "US" if country.upper() in US_NAMES else country


def parse_splits(rows) -> list[Split]:
    if not isinstance(rows, list):
        return []
    result = []
    for row in rows:
        parts = re.split(r"[/:]", _text(_prop(row, "split")))
        day = _date(_text(_prop(row, "date")))
        if day is None or len(parts) != 2:
            continue
        new, old = _number(parts[0]), _number(parts[1])
        if new is not None and old is not None and new > 0 and old > 0 and new != old:
            with localcontext() as ctx:
                ctx.prec = 28
                result.append(Split(day, new / old))
    return sorted(_distinct_by_date(result), key=lambda s: s.date)


def price_ratio(bars, day: dt.date) -> Decimal | None:
    if not isinstance(bars, list):
        return None
    closes = []
    for row in bars:
        d = _date(_text(_prop(row, "date")))
        close = _number(_prop(row, "close")) or Decimal(0)
        if d is not None and close > 0:
            closes.append((d, close))
    closes.sort(key=lambda r: r[0])
    before = [r for r in closes if r[0] < day]
    after = [r for r in closes if r[0] >= day]
    if not before or not after:
        return None
    with localcontext() as ctx:
        ctx.prec = 28
        return before[-1][1] / after[0][1]


def parse_company(code: str, general, shares, first_close, splits, shares_stats=None) -> Company:
    home = _text(_prop(general, "HomeCategory"))
    security_type = "Depositary Receipt" if home.upper().startswith("ADR") else _text(_prop(general, "Type"))
    quarterly = _prop(shares, "quarterly") if isinstance(shares, dict) and "quarterly" in shares else _prop(shares, "quarters")
    rows = list(quarterly.values()) if isinstance(quarterly, dict) else quarterly if isinstance(quarterly, list) else []
    reported = []
    for row in rows:
        d = _date(_text(_prop(row, "dateFormatted")))
        count = _number(_prop(row, "shares"))
        if d is not None and count is not None and count > 0:
            reported.append((d, count))
    today = _number(_prop(shares_stats, "SharesOutstanding"))
    return Company(code, _text(_prop(general, "CIK")).lstrip("0"), _text(_prop(general, "Name")), security_type,
                   head_office(general), _text(_prop(general, "Exchange")), first_close,
                   sorted(reported, key=lambda r: r[0]), splits, today if today is not None and today > 0 else None)


def _symbol(code: str) -> str:
    return urllib.parse.quote(code + ".US", safe="")


class Source:
    """The ranking's inputs, every one from a store of answers (EodhdRankingSource.cs)."""

    def __init__(self, store: Store):
        self.store = store

    def day(self, day: dt.date) -> list[tuple[str, Decimal, Decimal]]:
        """Every listing's close and volume that day, as (code, close, volume); empty if the market was closed."""
        date = day.isoformat()
        rows = self.store.get("eod-bulk-last-day/US", f"date={date}")
        if not isinstance(rows, list):
            return []
        out, seen = [], set()
        for row in rows:
            if _text(_prop(row, "date")) != date:
                continue
            code = code_of(_text(_prop(row, "code")))
            if not code or code in seen:
                continue
            seen.add(code)
            out.append((code, _number(_prop(row, "close")) or Decimal(0), _number(_prop(row, "volume")) or Decimal(0)))
        return out

    def symbols(self) -> dict[str, tuple[str, str, bool]]:
        """Every listing the vendor knows, current first, then delisted: code -> (type, exchange, delisted)."""
        out: dict[str, tuple[str, str, bool]] = {}
        for delisted in (False, True):
            rows = self.store.get("exchange-symbol-list/US", "delisted=1" if delisted else "")
            if not isinstance(rows, list):
                continue
            for row in rows:
                code = code_of(_text(_prop(row, "Code")))
                if code and code not in out:
                    out[code] = (_text(_prop(row, "Type")), _text(_prop(row, "Exchange")), delisted)
        return out

    def company(self, code: str) -> Company | None:
        symbol = _symbol(code)
        both = self.store.get(f"fundamentals/{symbol}", "filter=General,outstandingShares,SharesStats")
        if not isinstance(both, dict):
            return None
        first = self.first_close(symbol)
        splits = []
        for split in parse_splits(self.store.get(f"splits/{symbol}", "from=1900-01-01")):
            if split.date < SPLIT_EVIDENCE_FROM:
                splits.append(split)
                continue
            frm = (split.date - dt.timedelta(days=10)).isoformat()
            to = (split.date + dt.timedelta(days=6)).isoformat()
            bars = self.store.get(f"eod/{symbol}", f"from={frm}&to={to}")
            splits.append(replace(split, price_ratio=price_ratio(bars, split.date)))
        if "General" in both:
            return parse_company(code, both["General"], _prop(both, "outstandingShares"), first, splits, _prop(both, "SharesStats"))
        shares = self.store.get(f"fundamentals/{symbol}", "filter=outstandingShares")
        return parse_company(code, both, shares, first, splits)

    def first_close(self, symbol: str) -> dt.date | None:
        months = self.store.get(f"eod/{symbol}", "period=m&from=1900-01-01")
        month = next((t for t in (_text(_prop(r, "date")) for r in months) if t), None) if isinstance(months, list) else None
        near = _date(month or "")
        if near is None:
            return None
        frm, to = (near - dt.timedelta(days=40)).isoformat(), (near + dt.timedelta(days=40)).isoformat()
        days = self.store.get(f"eod/{symbol}", f"from={frm}&to={to}")
        first = next((t for t in (_text(_prop(r, "date")) for r in days) if t), None) if isinstance(days, list) else None
        return _date(first or "") or near


# ---- the rules (RankingRules.cs) ----

def seasoning_date(day: dt.date) -> dt.date:
    month = day.month - 1 - SEASONING_MONTHS
    year, month = day.year + month // 12, month % 12 + 1
    import calendar
    return dt.date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def in_class_units(code: str, shares: Decimal) -> Decimal:
    if code == "BRK-B" and shares < 100_000_000:
        return shares * 1500
    if code == "BRK-A" and shares >= 100_000_000:
        with localcontext() as ctx:
            ctx.prec = 28
            return shares / 1500
    return shares


@dataclass(frozen=True)
class Candidate:
    code: str
    cik: str
    name: str
    security_type: str
    country: str
    exchange: str
    close: Decimal
    volume: Decimal
    shares: Decimal
    seasoned: bool

    @property
    def value(self) -> Decimal:
        return self.close * self.shares


def eligible(c: Candidate, excluded_codes=frozenset(), excluded_ciks=frozenset()) -> bool:
    if c.close <= 0 or c.shares <= 0 or not c.seasoned:
        return False
    if c.security_type.lower() != "common stock" or c.exchange.upper() not in EXCHANGES:
        return False
    if c.country and c.country.upper() != "US":
        return False
    if _PARTNERSHIP.search(c.name) or _DEPOSITARY.search(c.name):
        return False
    return c.code not in excluded_codes and c.cik not in excluded_ciks


@dataclass(frozen=True)
class Ranked:
    rank: int
    code: str
    cik: str
    name: str
    exchange: str
    close: Decimal
    shares: Decimal
    value: Decimal


def rank(candidates, size: int, excluded_codes=frozenset(), excluded_ciks=frozenset()) -> list[Ranked]:
    companies: dict[str, list[Candidate]] = {}
    for c in candidates:
        if eligible(c, excluded_codes, excluded_ciks):
            companies.setdefault(c.cik if c.cik else c.code, []).append(c)
    rows = []
    for key, classes in companies.items():
        held = sorted(classes, key=lambda c: c.code, reverse=True)
        held = sorted(held, key=lambda c: c.volume, reverse=True)[0]        # most shares traded; ties to the larger code
        rows.append((key, held, max(c.value for c in classes)))
    rows.sort(key=lambda r: r[0])
    rows.sort(key=lambda r: r[2], reverse=True)
    return [Ranked(i + 1, h.code, h.cik, h.name, h.exchange, h.close, h.shares, v) for i, (_, h, v) in enumerate(rows[:size])]


@dataclass
class Ranking:
    ranking_day: dt.date
    trading_day: dt.date
    companies: list[Ranked]
    examined: int
    unknown: list[str]


class Builder:
    """Builds rankings from a source (RankingBuilder.cs); company data is read once per builder."""

    def __init__(self, source: Source, examine: int = EXAMINE, keep: int = KEEP, parallelism: int = 8):
        self.source = source
        self.examine = examine
        self.keep = keep
        self.parallelism = parallelism
        self._companies: dict[str, Company | None] = {}
        self._symbols = None

    def _company(self, code: str) -> Company | None:
        if code not in self._companies:
            company = self.source.company(code)
            self._companies[code] = corrected(company) if company is not None else None
        return self._companies[code]

    def _may_be_ranked(self, code: str) -> bool:
        symbol = self._symbols.get(code)
        if symbol is None:
            return True
        kind, exchange, delisted = symbol
        return kind.lower() == "common stock" and (delisted or exchange.upper() in EXCHANGES)

    def last_close(self, ranking_day: dt.date):
        for back in range(MAXIMUM_DAYS_BACK + 1):
            day = ranking_day - dt.timedelta(days=back)
            bars = self.source.day(day)
            if bars:
                return day, bars
        raise RuntimeError(f"No close in the {MAXIMUM_DAYS_BACK} days to {ranking_day}.")

    def build(self, ranking_day: dt.date, also_examine=()) -> Ranking:
        trading_day, bars = self.last_close(ranking_day)
        if self._symbols is None:
            self._symbols = self.source.symbols()
        pool = [b for b in bars if b[1] > 0 and b[2] > 0 and self._may_be_ranked(b[0])]
        pool.sort(key=lambda b: b[0])
        pool.sort(key=lambda b: b[1] * b[2], reverse=True)
        pool = pool[:self.examine]
        examined = {b[0] for b in pool}
        also = set(also_examine)
        pool += [b for b in bars if b[1] > 0 and b[0] in also and b[0] not in examined]

        todo = [b[0] for b in pool if b[0] not in self._companies]
        if self.parallelism > 1 and todo:
            with ThreadPoolExecutor(self.parallelism) as executor:
                list(executor.map(self._company, todo))
        facts = [self._company(b[0]) for b in pool]

        seasoning = seasoning_date(trading_day)
        candidates, unknown = [], []
        for (code, close, volume), company in zip(pool, facts):
            if company is None:
                unknown.append(code)
                continue
            exchange = company.exchange or (self._symbols.get(code) or ("", "", False))[1]
            candidates.append(Candidate(code, company.cik, company.name, company.security_type,
                                        country_on(code, company.country, trading_day), exchange, close, volume,
                                        in_class_units(code, company.shares_on(trading_day)),
                                        company.first_close is not None and company.first_close <= seasoning))
        return Ranking(ranking_day, trading_day, rank(candidates, self.keep), len(pool), unknown)


def quarter_dates(year: int, month: int) -> tuple[dt.date, dt.date]:
    """The second Friday of the month (the ranking, at its close) and the third (the rebalance)."""
    first = dt.date(year, month, 1)
    first_friday = first + dt.timedelta(days=(4 - first.weekday()) % 7)
    return first_friday + dt.timedelta(days=7), first_friday + dt.timedelta(days=14)
