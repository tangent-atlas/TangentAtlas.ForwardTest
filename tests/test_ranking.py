"""The ranking (forward/ranking.py): the ledger's own test cases (TangentAtlas.LedgerService, tests/AtlasLedger.Tests:
CorporateActionTests, RankingRulesTests, RankingBuilderTests), so the two implementations are held to the same examples.
Counts and closes are made up or rounded; no licensed prices are in this repository."""
from __future__ import annotations

import datetime as dt
import json
import math
import random
from decimal import Decimal as D

import pytest

from forward import answers, ranking
from forward.ranking import Candidate, Company, Split

Q1, Q2, Q3 = dt.date(2026, 3, 31), dt.date(2026, 6, 30), dt.date(2026, 9, 30)
d = dt.date


def company(shares, *splits, current=None) -> Company:
    return Company("SNDK", "2023554", "Sandisk Corp", "Common Stock", "US", "NASDAQ", d(2025, 2, 24),
                   [(day, D(n)) for day, n in shares], list(splits), current)


# ---- corporate actions ----

def test_a_restated_count_is_divided_by_splits_after_the_day_only():
    sandisk = company([(Q2, 1_240_000_000), (Q3, 1_232_000_000)], Split(d(2026, 11, 20), D(8), D("8.1")))
    assert sandisk.shares_on(d(2026, 9, 11)) == 155_000_000
    assert sandisk.shares_on(d(2026, 11, 19)) == 154_000_000
    assert sandisk.shares_on(d(2026, 11, 20)) == 1_232_000_000
    assert sandisk.shares_on(d(2026, 12, 11)) == 1_232_000_000


def test_a_count_the_vendor_didnt_restate_is_multiplied_by_splits_between_the_quarter_and_the_day():
    c = company([(Q2, 100_000_000), (Q3, 400_000_000)], Split(d(2026, 8, 3), D(4), D("3.9")))
    assert c.shares_on(d(2026, 7, 31)) == 100_000_000
    assert c.shares_on(d(2026, 8, 3)) == 400_000_000
    assert c.shares_on(d(2026, 9, 11)) == 400_000_000
    assert c.shares_on(d(2026, 12, 11)) == 400_000_000


def test_a_reverse_split_works_the_same_way():
    ge = company([(d(2021, 6, 30), 1_100_000_000), (d(2021, 9, 30), 1_098_000_000)], Split(d(2021, 8, 2), D("0.125"), D("0.124")))
    assert ge.shares_on(d(2021, 7, 30)) == 8_800_000_000
    assert ge.shares_on(d(2021, 8, 2)) == 1_100_000_000


def test_several_splits_after_the_day_all_divide():
    nvidia = company([(d(2021, 5, 2), 24_960_000_000), (d(2022, 5, 1), 25_000_000_000), (d(2024, 4, 28), 24_600_000_000)],
                     Split(d(2021, 7, 20), D(4), D("4.02")), Split(d(2024, 6, 10), D(10), D("9.97")))
    assert nvidia.shares_on(d(2021, 6, 11)) == 624_000_000
    assert nvidia.shares_on(d(2022, 6, 10)) == 2_500_000_000
    assert nvidia.shares_on(d(2024, 6, 14)) == 24_600_000_000


def test_a_split_the_closes_dont_bear_out_is_not_applied():
    spin_off = Split(d(2026, 4, 1), D("1.05"), D("1.004"))
    parent = company([(Q1, 500_000_000), (Q2, 501_000_000)], spin_off)
    assert not spin_off.confirmed
    assert parent.shares_on(d(2026, 3, 31)) == 500_000_000
    assert Split(d(2026, 4, 1), D(2), D("1.98")).confirmed
    assert Split(d(2026, 4, 1), D("0.1"), D("0.101")).confirmed
    assert not Split(d(2026, 4, 1), D(10), D("0.97")).confirmed
    assert Split(d(2026, 4, 1), D(3)).confirmed


def test_the_vendors_split_records_are_read_once_a_day_in_either_notation():
    rows = answers.parse(json.dumps([
        {"date": "2024-06-10", "split": "10.000000/1.000000"}, {"date": "2024-06-10", "split": "10.000000/1.000000"},
        {"date": "2021-08-02", "split": "1.000000/8.000000"}, {"date": "2020-01-02", "split": "1.000000/1.000000"},
        {"date": "2019-05-01", "split": "3:2"}, {"date": "NA", "split": "2/1"}, {"date": "2018-01-01", "split": "nonsense"}]).encode())
    assert ranking.parse_splits(rows) == [Split(d(2019, 5, 1), D("1.5")), Split(d(2021, 8, 2), D("0.125")), Split(d(2024, 6, 10), D(10))]
    assert ranking.parse_splits({"message": "Split data not found"}) == []


def test_the_price_move_is_read_from_the_closes_around_the_split():
    bars = answers.parse(b'[{"date": "2026-11-18", "close": 400.00}, {"date": "2026-11-19", "close": 408.00},'
                         b' {"date": "2026-11-20", "close": 51.00}, {"date": "2026-11-23", "close": 50.00}]')
    assert ranking.price_ratio(bars, d(2026, 11, 20)) == D("408.00") / D("51.00")
    assert ranking.price_ratio(bars, d(2026, 11, 18)) is None
    assert ranking.price_ratio(None, d(2026, 11, 20)) is None


def _factor(splits, after, through) -> D:
    p = D(1)
    for s in splits:
        if after < s.date <= through:
            p *= s.ratio
    return p


def test_every_way_the_vendor_states_the_counts_gives_the_real_count_on_every_day():
    rng = random.Random(20261201)
    ratios = [D(2), D(3), D(4), D(5), D(10), D(20), D(50), D("1.5"), D("0.5"), D("0.125"), D("0.1")]
    spin_ratios = [D("1.253"), D("1.272"), D("1.281"), D("1.324"), D("1.973")]
    import calendar
    quarters = []
    for i in range(24):
        y, m = 2021 + (2 + 3 * i) // 12, (2 + 3 * i) % 12 + 1
        quarters.append(d(y, m, calendar.monthrange(y, m)[1]))
    checked = 0
    for trial in range(300):
        splits = {}
        for _ in range(rng.randint(0, 3)):
            day = d(2021, 4, 1) + dt.timedelta(days=rng.randint(0, 1999))
            splits.setdefault(day, Split(day, rng.choice(ratios)))
        splits = sorted(splits.values(), key=lambda s: s.date)
        if rng.randint(0, 3) == 0 and splits:
            moved = Split(rng.choice(quarters) + dt.timedelta(days=1), splits[0].ratio)
            splits = sorted({s.date: s for s in [moved] + splits[1:]}.values(), key=lambda s: s.date)
        spin = [Split(d(2021, 4, 1) + dt.timedelta(days=rng.randint(0, 1999)), rng.choice(spin_ratios))] if rng.randint(0, 2) == 0 else []
        records = sorted({s.date: s for s in reversed(splits + spin)}.values(), key=lambda s: s.date)
        splits = [s for s in records if s.simple]
        products = [math.prod(float(s.ratio) for s in records[i:i + n]) for i in range(len(records)) for n in range(1, len(records) - i + 1)]
        if any(abs(p - 1) > 1e-12 and abs(math.log(p)) < math.log(1.2) for p in products):
            continue
        raw, count = [], D(1_000_000_000)
        for q in quarters:
            count *= _factor(splits, raw[-1][0] if raw else d.min, q)
            count *= 1 + D(rng.randint(-40, 40)) / 1000
            count = count.quantize(D(1))
            raw.append((q, count))
        queried = d(2021, 4, 1) + dt.timedelta(days=rng.randint(300, 2199))
        evidence = [Split(s.date, s.ratio, s.ratio * (1 + D(rng.randint(-30, 30)) / 1000)) for s in records]

        def restated(until):
            known = [s for s in evidence if s.date <= until]
            counts = [(day, n * _factor(known, day, until)) for day, n in raw if day <= until]
            return Company("X", "1", "X", "Common Stock", "US", "NYSE", None, counts, known,
                           counts[-1][1] / _factor([s for s in known if not s.simple], counts[-1][0], until))

        def mixed():
            state = rng.randint(0, 1) == 0
            counts = []
            for day, n in raw:
                state = (not state) if rng.randint(0, 4) == 0 else state
                counts.append((day, n * _factor(evidence, day, d.max) if state else n))
            return Company("X", "1", "X", "Common Stock", "US", "NYSE", None, counts, evidence,
                           raw[-1][1] * _factor([s for s in evidence if s.simple], raw[-1][0], d.max))

        def through():
            pick = lambda: d(2021, 1, 1) + dt.timedelta(days=rng.randint(0, 2399))
            until, counts = pick(), []
            for day, n in raw:
                until = pick() if rng.randint(0, 5) == 0 else until
                counts.append((day, n * _factor(evidence, day, until)))
            return Company("X", "1", "X", "Common Stock", "US", "NYSE", None, counts, evidence,
                           raw[-1][1] * _factor([s for s in evidence if s.simple], raw[-1][0], d.max))

        twice = restated(d.max)
        twice.splits = evidence + evidence[:1]
        views = [restated(d.max), restated(queried),
                 Company("X", "1", "X", "Common Stock", "US", "NYSE", None, raw, evidence, raw[-1][1] * _factor(splits, raw[-1][0], d.max)),
                 twice, mixed(), through()]
        day = d(2021, 4, 1)
        while day < d(2027, 1, 1):
            latest = [row for row in raw if row[0] <= day]
            if latest:
                real = latest[-1][1] * _factor(splits, latest[-1][0], day)
                for i, view in enumerate(views):
                    if i == 1 and day >= queried:
                        continue
                    assert round(real, 6) == round(view.shares_on(day), 6), f"trial {trial}, view {i}, {day}"
                checked += 1
            day += dt.timedelta(days=rng.randint(1, 24))
    assert checked > 5_000


def test_two_splits_in_one_quarter_are_judged_together():
    c = company([(Q2, 1_000_000_000), (Q3, 500_000_000)], Split(d(2026, 7, 1), D("0.125"), D("0.127")), Split(d(2026, 8, 2), D(4), D("3.95")))
    assert c.shares_on(d(2026, 7, 15)) == 125_000_000
    assert c.shares_on(d(2026, 9, 11)) == 500_000_000


def test_a_split_after_the_last_count_is_decided_by_the_count_today():
    split = Split(d(2026, 11, 20), D(8), D(8))
    unrestated = company([(Q2, 100_000_000), (Q3, 101_000_000)], split, current=D(808_000_000))
    restated = company([(Q2, 800_000_000), (Q3, 808_000_000)], split, current=D(808_000_000))
    for c in (unrestated, restated):
        assert c.shares_on(d(2026, 11, 19)) == 101_000_000
        assert c.shares_on(d(2026, 11, 20)) == 808_000_000


def test_a_spin_off_recorded_as_a_split_is_not_applied():
    spin = Split(d(2022, 4, 11), D("1.324"), D("1.2298"))
    att = company([(d(2021, 12, 31), 7_140_000_000), (d(2022, 3, 31), 7_160_000_000), (d(2022, 6, 30), 7_150_000_000)], spin)
    assert not spin.simple and not spin.confirmed
    assert att.shares_on(d(2022, 4, 8)) == 7_160_000_000
    assert not Split(d(2026, 6, 29), D("0.9535"), D("1.0194")).confirmed
    for r in ["2", "3", "4", "5", "10", "15", "20", "25", "50", "1.5", "0.5", "0.125", "0.1", "1.25"]:
        assert Split(d(2024, 1, 2), D(r)).simple, r
    for r in ["1.324", "1.046", "1.048", "1.281", "1.253", "1.196", "1.128", "1.973", "1.323", "1.025", "1.272", "1.067", "1.241",
              "1.061", "1.057", "1.028", "0.9535"]:
        assert not Split(d(2024, 1, 2), D(r)).simple, r


def test_counts_the_vendor_restated_for_a_spin_off_are_divided_back_out():
    spin = Split(d(2022, 4, 11), D("1.324"), D("1.2298"))
    real = [(d(2020, 12, 31), 7_130_000_000), (d(2021, 3, 31), 7_140_000_000), (d(2021, 6, 30), 7_140_000_000),
            (d(2021, 9, 30), 7_140_000_000), (d(2021, 12, 31), 7_140_000_000), (d(2022, 3, 31), 7_160_000_000),
            (d(2022, 6, 30), 7_150_000_000), (d(2022, 9, 30), 7_130_000_000), (d(2022, 12, 31), 7_130_000_000)]
    att = company([(day, D(n) * spin.ratio if day < spin.date else n) for day, n in real], spin)
    assert att.shares_on(d(2021, 6, 11)) == 7_140_000_000
    assert att.shares_on(d(2022, 6, 10)) == 7_160_000_000
    assert att.shares_on(d(2022, 9, 9)) == 7_150_000_000
    assert att.outliers() == []
    assert company(real, spin).shares_on(d(2021, 6, 11)) == 7_140_000_000


def test_a_small_spin_off_ratio_is_not_taken_for_a_quarters_ordinary_move():
    spin = Split(d(2021, 11, 4), D("1.046"), D("1.04"))
    c = company([(d(2021, 6, 30), 896_000_000), (d(2021, 9, 30), 897_000_000), (d(2021, 12, 31), 924_000_000), (d(2022, 3, 31), 925_000_000)], spin)
    assert c.shares_on(d(2021, 12, 10)) == 897_000_000


def test_a_count_that_leaves_its_neighbours_and_comes_back_is_replaced():
    brookfield = company([(d(2021, 6, 30), 1_550_000_000), (d(2021, 9, 30), 402_725_500), (d(2021, 12, 31), 1_612_400_000), (d(2022, 3, 31), 1_615_000_000)])
    assert brookfield.shares_on(d(2021, 12, 10)) == 1_550_000_000
    assert brookfield.outliers() == [(d(2021, 9, 30), D(402_725_500))]
    honeywell = company([(d(2024, 12, 31), 650_000_000), (d(2025, 3, 31), 325_850_000), (d(2025, 6, 30), 640_900_000)])
    assert honeywell.shares_on(d(2025, 6, 13)) == 650_000_000
    latest = company([(Q2, 640_000_000), (Q3, 320_000_000)], current=D(638_000_000))
    assert latest.shares_on(d(2026, 11, 2)) == 640_000_000
    apollo = company([(d(2021, 12, 31), 245_554_000), (d(2022, 3, 31), 586_495_900), (d(2022, 6, 30), 590_000_000)])
    assert apollo.shares_on(d(2022, 6, 10)) == 586_495_900 and apollo.outliers() == []
    back = company([(Q1, 100_000_000), (Q2, 400_000_000), (Q3, 100_000_000)], Split(d(2026, 5, 1), D(4), D(4)), Split(d(2026, 8, 3), D("0.25"), D("0.25")))
    assert back.outliers() == []


def test_counts_restated_for_some_quarters_and_not_others_are_read_quarter_by_quarter():
    vendor = Company("HON", "773840", "Honeywell International Inc", "Common Stock", "United States", "NASDAQ", d(1985, 1, 2),
                     [(d(2024, 9, 30), D(325_200_000)), (d(2024, 12, 31), D(325_000_000)), (d(2025, 3, 31), D(325_850_000)),
                      (d(2025, 6, 30), D(640_900_000)), (d(2025, 12, 31), D(636_000_000)), (d(2026, 3, 31), D(638_400_000)),
                      (d(2026, 6, 30), D(319_000_000))],
                     [Split(d(2026, 6, 29), D("0.9535"), D("1.0194"))], D(316_940_010))
    hon = ranking.corrected(vendor)
    assert [(s.date, s.ratio) for s in hon.splits] == [(d(2026, 6, 29), D("0.5"))] and hon.splits[0].source
    assert hon.shares_on(d(2024, 12, 13)) == 650_400_000
    assert hon.shares_on(d(2025, 6, 13)) == 651_700_000
    assert hon.shares_on(d(2026, 6, 12)) == 638_400_000
    assert hon.shares_on(d(2026, 6, 29)) == 319_200_000
    assert hon.shares_on(d(2026, 9, 11)) == 319_000_000
    dupont = company([(d(2021, 3, 31), 202_100_000), (d(2021, 6, 30), 531_200_000), (d(2021, 9, 30), 523_100_000), (d(2021, 12, 31), 172_600_000)],
                     Split(d(2026, 6, 24), D(1) / D(3), D("0.3386")))
    assert dupont.splits[0].confirmed
    assert round(dupont.shares_on(d(2021, 9, 10)), 6) == 531_200_000     # a third: equal to 19 places (C#'s decimal keeps one more digit)
    assert round(dupont.shares_on(d(2021, 12, 31))) == 172_600_000 * 3
    assert round(dupont.shares_on(d(2021, 4, 1))) == 202_100_000 * 3


def test_a_count_restated_for_an_older_split_but_not_a_newer_one_is_read_through_that_day():
    amphenol = Company("APH", "820313", "Amphenol Corp", "Common Stock", "United States", "NYSE", d(1991, 11, 8),
                       [(d(2023, 12, 31), D(1_200_000_000)), (d(2024, 3, 31), D(1_204_000_000)), (d(2024, 6, 30), D(1_206_000_000)),
                        (d(2025, 6, 30), D(1_210_000_000)), (d(2026, 6, 30), D(1_215_000_000)), (d(2026, 9, 30), D(2_430_000_000))],
                       [Split(d(2024, 6, 12), D(2), D("1.96")), Split(d(2026, 9, 3), D(2), D("1.95"))], D(2_432_000_000))
    assert amphenol.shares_on(d(2024, 3, 15)) == 600_000_000
    assert amphenol.shares_on(d(2024, 4, 15)) == 602_000_000
    assert amphenol.shares_on(d(2024, 6, 28)) == 1_204_000_000
    assert amphenol.shares_on(d(2024, 7, 1)) == 1_206_000_000
    assert amphenol.shares_on(d(2026, 9, 2)) == 1_215_000_000
    assert amphenol.shares_on(d(2026, 10, 1)) == 2_430_000_000


# ---- the rules ----

def test_the_ranking_is_the_second_friday_and_the_rebalance_the_third():
    assert ranking.quarter_dates(2026, 12) == (d(2026, 12, 11), d(2026, 12, 18))
    assert ranking.quarter_dates(2021, 3) == (d(2021, 3, 12), d(2021, 3, 19))


def test_a_listing_is_seasoned_after_twelve_months_and_the_last_day_of_a_shorter_month_counts():
    assert ranking.seasoning_date(d(2026, 12, 11)) == d(2025, 12, 11)
    assert ranking.seasoning_date(d(2024, 2, 29)) == d(2023, 2, 28)
    assert ranking.seasoning_date(d(2026, 9, 30)) == d(2025, 9, 30)


def test_berkshires_shares_are_in_the_units_of_each_classes_price():
    assert ranking.in_class_units("BRK-B", D(1_440_000)) == 2_160_000_000
    assert ranking.in_class_units("BRK-B", D(2_160_000_000)) == 2_160_000_000
    assert ranking.in_class_units("BRK-A", D(2_160_000_000)) == 1_440_000
    assert ranking.in_class_units("AAPL", D(15_000_000_000)) == 15_000_000_000


@pytest.mark.parametrize("code,name,kind,country,exchange,seasoned,ok", [
    ("AAPL", "Apple Inc", "Common Stock", "US", "NASDAQ", True, True),
    ("AAPL", "Apple Inc", "Common Stock", "", "NASDAQ", True, True),
    ("TSM", "Taiwan Semiconductor", "Common Stock", "Taiwan", "NYSE", True, False),
    ("TSM", "Taiwan Semiconductor", "Depositary Receipt", "US", "NYSE", True, False),
    ("SPCX", "SpaceX", "Common Stock", "US", "NASDAQ", False, False),
    ("ET", "Energy Transfer LP", "Common Stock", "US", "NYSE", True, False),
    ("XYZ", "Something ADR", "Common Stock", "US", "NYSE", True, False),
    ("SPY", "SPDR S&P 500", "ETF", "US", "NYSE ARCA", True, False),
    ("OTCX", "Over The Counter Co", "Common Stock", "US", "OTC", True, False),
])
def test_only_us_common_stock_on_the_nyse_or_nasdaq_traded_twelve_months_is_ranked(code, name, kind, country, exchange, seasoned, ok):
    assert ranking.eligible(Candidate(code, "1", name, kind, country, exchange, D(100), D(1_000), D(1_000_000), seasoned)) == ok


def test_share_classes_are_one_company_valued_at_its_largest_class_and_held_through_its_most_traded():
    candidates = [
        Candidate("GOOGL", "1652044", "Alphabet Inc Class A", "Common Stock", "US", "NASDAQ", D(300), D(30_000_000), D(5_800_000_000), True),
        Candidate("GOOG", "1652044", "Alphabet Inc Class C", "Common Stock", "US", "NASDAQ", D(301), D(20_000_000), D(5_500_000_000), True),
        Candidate("MSFT", "789019", "Microsoft Corporation", "Common Stock", "US", "NASDAQ", D(400), D(20_000_000), D(7_400_000_000), True),
        Candidate("TSM", "1046179", "Taiwan Semiconductor", "Depositary Receipt", "Taiwan", "NYSE", D(300), D(10_000_000), D(26_000_000_000), True),
    ]
    ranked = ranking.rank(candidates, 10)
    assert [c.code for c in ranked] == ["MSFT", "GOOGL"]
    assert ranked[1].value == D(300) * D(5_800_000_000)
    assert [c.rank for c in ranked] == [1, 2]
    assert len(ranking.rank(candidates, 1)) == 1


def test_berkshire_is_held_through_the_class_with_the_most_shares_traded_never_the_dear_one():
    candidates = [
        Candidate("BRK-A", "1067983", "Berkshire Hathaway Inc", "Common Stock", "US", "NYSE", D(700_000), D(9_000), D(1_440_000), True),
        Candidate("BRK-B", "1067983", "Berkshire Hathaway Inc", "Common Stock", "US", "NYSE", D(466), D(4_000_000), D(2_160_000_000), True),
    ]
    assert [c.code for c in ranking.rank(candidates, 10)] == ["BRK-B"]


def test_a_head_office_is_corrected_for_the_days_before_it_moved():
    assert ranking.country_on("BAM", "United States", d(2024, 9, 13)) == "Canada"
    assert ranking.country_on("BAM", "United States", d(2025, 3, 18)) == "United States"
    assert all(c.source for c in ranking.COUNTRY_CORRECTIONS + ranking.SPLIT_CORRECTIONS)


def test_the_vendors_company_data_is_read_as_the_ledger_reads_it():
    general = answers.parse(b'{"Name": "Taiwan Semiconductor", "Type": "Common Stock", "HomeCategory": "ADR", "Exchange": "NYSE",'
                            b' "CIK": "0001046179", "CountryISO": "US", "AddressData": {"Country": "Taiwan"}}')
    shares = answers.parse(b'{"annual": {}, "quarterly": {"0": {"dateFormatted": "2026-09-30", "shares": 5186000000},'
                           b' "1": {"dateFormatted": "2026-06-30", "shares": "5180000000"}, "2": {"dateFormatted": "NA", "shares": 1}}}')
    c = ranking.parse_company("TSM", general, shares, d(1997, 10, 9), [])
    assert (c.cik, c.security_type, c.country, c.exchange) == ("1046179", "Depositary Receipt", "Taiwan", "NYSE")
    assert c.shares_on(d(2026, 9, 11)) == 5_180_000_000
    assert c.shares_on(d(2026, 12, 11)) == 5_186_000_000
    assert c.shares_on(d(2026, 6, 1)) == 0
    assert ranking.head_office({"AddressData": {"Country": "United States"}}) == "US"
    assert ranking.head_office({"AddressData": "NA"}) == ""


# ---- the builder, from a store of answers ----

class FakeStore:
    def __init__(self):
        self.answers = {}
        self.asked = []

    def put(self, request, value):
        self.answers[request] = answers.parse(json.dumps(value).encode())

    def get(self, path, query=""):
        request = f"{path}?{query}" if query else path
        if path.startswith("fundamentals/"):
            self.asked.append(path)
        return self.answers.get(request)

    def company(self, code, cik, first_close, *shares, exchange="NASDAQ"):
        symbol = f"fundamentals/{code}.US"
        self.put(f"{symbol}?filter=General,outstandingShares,SharesStats", {
            "General": {"Name": code + " Inc", "Type": "Common Stock", "Exchange": exchange, "CIK": cik,
                        "AddressData": {"Country": "United States"}},
            "outstandingShares": {"quarterly": {str(i): {"dateFormatted": day.isoformat(), "shares": n} for i, (day, n) in enumerate(shares)}}})
        self.put(f"eod/{code}.US?period=m&from=1900-01-01", [{"date": first_close.isoformat()}])
        frm, to = (first_close - dt.timedelta(days=40)).isoformat(), (first_close + dt.timedelta(days=40)).isoformat()
        self.put(f"eod/{code}.US?from={frm}&to={to}", [{"date": first_close.isoformat()}])
        self.put(f"splits/{code}.US?from=1900-01-01", [])


FRIDAY = d(2022, 6, 10)


def test_a_ranking_uses_that_days_close_and_the_shares_reported_by_then_with_no_survivors():
    s = FakeStore()
    s.put(f"eod-bulk-last-day/US?date={FRIDAY}", [
        {"code": "AAPL", "date": FRIDAY.isoformat(), "close": 140, "volume": 90_000_000},
        {"code": "FB", "date": FRIDAY.isoformat(), "close": 175, "volume": 25_000_000},
        {"code": "TWTR", "date": FRIDAY.isoformat(), "close": 40, "volume": 20_000_000},
        {"code": "SPY", "date": FRIDAY.isoformat(), "close": 390, "volume": 100_000_000},
        {"code": "NEWCO", "date": FRIDAY.isoformat(), "close": 50, "volume": 50_000_000}])
    s.company("AAPL", "320193", d(1980, 12, 12), (d(2022, 3, 26), 16_200_000_000), (d(2022, 6, 25), 16_000_000_000))
    s.company("FB", "1326801", d(2012, 5, 18), (d(2022, 3, 31), 2_700_000_000))
    s.company("TWTR", "1418091", d(2013, 11, 7), (d(2022, 3, 31), 765_000_000))
    s.company("NEWCO", "9", d(2022, 1, 3), (d(2022, 3, 31), 9_000_000_000))
    s.put("exchange-symbol-list/US", [{"Code": "SPY", "Type": "ETF", "Exchange": "NYSE ARCA"}])
    s.put("exchange-symbol-list/US?delisted=1", [{"Code": "TWTR", "Type": "Common Stock", "Exchange": "NYSE"}])
    result = ranking.Builder(ranking.Source(s), parallelism=1).build(FRIDAY)
    assert [c.code for c in result.companies] == ["AAPL", "FB", "TWTR"]
    assert result.companies[0].value == D(140) * D(16_200_000_000)
    assert "fundamentals/SPY.US" not in s.asked
    assert result.examined == 4


def test_a_holiday_ranks_at_the_last_close_before_it_and_company_data_is_asked_once():
    s = FakeStore()
    good_friday = d(2023, 4, 7)
    for day, close in ((good_friday - dt.timedelta(days=1), 290), (good_friday + dt.timedelta(days=6), 285)):
        s.put(f"eod-bulk-last-day/US?date={day}", [{"code": "MSFT", "date": day.isoformat(), "close": close, "volume": 30_000_000}])
    s.put(f"eod-bulk-last-day/US?date={good_friday}", [{"code": "MSFT", "date": (good_friday - dt.timedelta(days=1)).isoformat(), "close": 290, "volume": 1}])
    s.company("MSFT", "789019", d(1986, 3, 13), (d(2022, 12, 31), 7_440_000_000))
    builder = ranking.Builder(ranking.Source(s), parallelism=1)
    assert builder.build(good_friday).trading_day == good_friday - dt.timedelta(days=1)
    assert builder.build(good_friday + dt.timedelta(days=6)).trading_day == good_friday + dt.timedelta(days=6)
    assert s.asked.count("fundamentals/MSFT.US") == 1


def test_a_listing_the_vendor_knows_nothing_about_is_named():
    s = FakeStore()
    s.put(f"eod-bulk-last-day/US?date={FRIDAY}", [{"code": "GHOST", "date": FRIDAY.isoformat(), "close": 10, "volume": 1_000_000}])
    result = ranking.Builder(ranking.Source(s), parallelism=1).build(FRIDAY)
    assert result.companies == [] and result.unknown == ["GHOST"]


def test_a_store_keeps_what_it_was_told_and_never_asks_the_vendor_when_not_live(tmp_path):
    folder = tmp_path / "2026-12-11"
    folder.mkdir()
    body = b'[{"code": "AAPL"}]'
    import gzip
    (folder / answers.file_name("eod-bulk-last-day/US?date=2026-12-11")).write_bytes(gzip.compress(body))
    (folder / "index.tsv").write_text(f"eod-bulk-last-day/US?date=2026-12-11\t2026-12-12T00:40:00.000\t{answers.file_name('eod-bulk-last-day/US?date=2026-12-11')}\n")
    store = answers.Store(folder)
    assert store.get("eod-bulk-last-day/US", "date=2026-12-11") == [{"code": "AAPL"}]
    with pytest.raises(answers.MissingAnswer):
        store.get("exchange-symbol-list/US")
    copy = tmp_path / "copy"
    assert store.copy(store.used, copy) == 1
    assert answers.Store(copy).requests() == ["eod-bulk-last-day/US?date=2026-12-11"]
    assert answers.manifest(copy) == answers.manifest(folder)
    with pytest.raises(RuntimeError):
        store.copy(store.used, copy)
