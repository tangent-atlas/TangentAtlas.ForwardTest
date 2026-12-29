# Pre-registration §25: the Joe 100 by Quality at 18%

*Written December 16, 2026. Frozen when version 1.4 of this repository is released and archived on Zenodo, before the Joe 100 by Quality at 18%'s first close (December 31, 2026). A change to these rules is a new model, published as such.*

## 1. What is tested, and why this model

The Joe 100 by Quality at 18% is a personal index of the **100 most profitable of the 200 largest US companies**, weighted by market value, held at an **18% volatility target**, the Joe 20 by Size at 18%'s, compared with an S&P 500 fund (SPY) held fully invested. It runs beside the Joe 20 by Size at 18% (PREREGISTRATION-JOE20.md), on the same days, by the same portfolio arithmetic; only the ranking and the size differ. Together the two test whether a constant-volatility personal index beats the index fund a customer would otherwise own, ranked two ways: by size, and by quality.

**When and why it was chosen, stated plainly.** On December 13, 2026 the founder asked whether a ranking other than market value would give a better risk-adjusted result. A backtest that day (exploratory; before tax; cash earning nothing; the S&P 500's members as the pool) compared the Joe 100 ranked by market value with the Joe 100 ranked by gross profitability (Novy-Marx, 2013), both at 18%. The most profitable 100 of the 200 largest, with financials ranked by return on assets, returned about 15.0% a year from March 2012 to November 2026 at a Sharpe ratio of about 0.95, against 14.1% and 0.89 for market value and 14.6% and 0.81 for SPY; it beat market value in about 60% of one-year periods, 95% of five-year periods and every ten-year period. The same study found two data faults (34 market holidays in the price file from May 2022, and a June 2026 rebalance on a holiday that held nothing for a quarter); a corrected rerun is recorded in section 10. On December 16 the founder chose the model for the public test. A 20% target was considered, to bring its risk nearer SPY's, and set aside the same day: on corrected data it added about 0.3 points a year, left the portfolio 95% in stocks on average, and did not raise the Sharpe ratio (section 10). The thermostat never borrows, so no target brings this portfolio to SPY's volatility; it is expected to stay below it, and the claim below is written for that.

**On corrected data** (section 10), the Joe 100 by Quality at 18% returned 17.4% a year from November 7, 2016 to October 23, 2026 at 14.4% volatility (Sharpe ratio 1.01, worst drop −21.7%), against SPY's 15.7% at 18.0% (0.77, −33.7%), and was 93% in stocks on average; from March 19, 2012 to November 4, 2026, 15.4% at 13.7% (0.99), against SPY's 14.3% at 16.6% (0.79).

These are backtests of a model chosen for its result, over one period, and backtests of new strategies usually show more than they later earn. They are why this model was chosen, not evidence that the claim will hold. This test is that evidence.

## 2. The rules (frozen)

**The pool and the 200 largest.** The ranking of PREREGISTRATION-JOE20.md section 2 (TA500 rules, the ledger's method, [forward/ranking.py](forward/ranking.py)), built from the same EODHD answers on the same days: its 200 largest companies by full market value, one line per company, each with its SEC CIK and held through the same share class.

**Profitability** ([forward/quality.py](forward/quality.py)), from the SEC's XBRL company facts (data.sec.gov), using only facts **filed on or before the ranking day**, each fiscal year as first reported:
- **Gross profitability:** gross profit ÷ total assets, from 10-K filings for a full fiscal year (350 to 380 days). Gross profit is the `GrossProfit` fact or, if the company has never reported one, revenue less cost of revenue (the tags listed in the code).
- **Return on assets:** a company that has never reported a gross profit or a cost of revenue (banks, insurers, some service companies) is measured by net income ÷ total assets instead.
- Total assets are those at the same fiscal year end; a year is known on the later of the two facts' filing dates. The latest fiscal year known on the ranking day is used, if it ended no more than 550 days before it.
- A company with no CIK, no company facts, or no fiscal year known within 550 days is not ranked.

**The rank.** Each company's percentile within its own group (gross profitability, or return on assets), so the two measures need not be comparable; most profitable first; ties by the measure itself, then by market value. **Size:** the first 100. No buffer. No exclusions.

**Weights.** Market value, as the Joe 20 by Size at 18%: at each rebalance the target weights are each company's market value at the ranking close carried to the rebalance close by its total return; Constant Weight between rebalances, subject to the bands.

**Schedule, the thermostat, costs, execution.** Exactly those of PREREGISTRATION-JOE20.md section 2, with the target at **18%**: each close the target share in stocks is min(1, 18% ÷ the stock holdings' volatility over the last 21 trading days, annualized with 252 days); the 2-point and 0.5% bands; the SEC fee on sales, no commission, no tax, cash earning nothing; $1,000,000 at the start in whole shares at the closing price, dividends in cash, splits on the shares held. The code is [forward/joe100q.py](forward/joe100q.py) and [forward/holdings.py](forward/holdings.py).

**Where it is traded.** As the Joe 20 by Size at 18%, by PREREGISTRATION-JOE20.md section 12: an account of its own in the stats tenant at Tangent Atlas's Play Money Brokerage, traded by Tangent Atlas's ledger with market-on-close orders sized from EODHD's delayed prices and filled at EODHD's official close; the record is that account's value at each official close; a missed day is not traded and is listed; this repository checks every day's trades against the rules.

## 3. The start

- **The first ranking:** December 11, 2026, at its close: the market-value ranking from the EODHD answers kept for the Joe 20 by Size at 18% (PREREGISTRATION-JOE20.md section 10), and the SEC's company facts asked when the model is initialized (after the close of December 18) and kept. Only facts filed by December 11 are used, so when they were asked does not change the ranking.
- **The first weights:** the rebalance of December 18, 2026, at its close. **The warm-up:** as the Joe 20 by Size at 18%'s, 45 calendar days, not part of the record.
- **The record starts at 1.0 at the close of December 31, 2026**, beside SPY at 1.0. January 4, 2027 is the first day counted.

## 4. The answers kept

EODHD's answers are those of PREREGISTRATION-JOE20.md section 4. The SEC's answers for each ranking (one company-facts file per company examined) are kept in the same private repository, in their own folder (`answers/<day>-sec/`), never rewritten; the SHA-256 of the folder's manifest is published in [archive/hashes.csv](archive/hashes.csv) the day it is made. Once a folder's manifest is published, the ranking is read from it alone. The SEC's facts are public, so anyone can also check them at the source.

## 5. Parity

The ledger keeps an index code for a quality ranking (TA500Q) but does not yet compute one. Until it does, this ranking has one implementation, this repository's, and no parity check; when the ledger computes it, the check of PREREGISTRATION-JOE20.md section 5 is run on every ranking kept to that day, and any difference is explained and noted in the README.

## 6. Benchmark and the claim

**SPY Fully Invested**: the Play Money account of PREREGISTRATION-JOE20.md section 12, which buys SPY in whole shares at the close of December 31, 2026 and is never traded again except to reinvest its dividends once its cash passes 0.5% of the account; from 1.0 at that close, reported beside the Joe 100 by Quality at 18% every month: total and annual return, volatility, worst drop.

**The claim: a better return for its risk than SPY, at no more than SPY's risk.** Evaluated at one, three and five years after the start, before tax. It **holds** at an evaluation when both:
1. the Joe 100 by Quality at 18%'s Sharpe ratio (with the 13-week Treasury bill rate) exceeds SPY's, and
2. its volatility over the period is no more than SPY's.

It **fails** if either does not. SPY's total return from adjusted closes (dividends reinvested) is reported beside SPY Fully Invested as a check. Also reported at each evaluation: the annual return of each and their difference, the worst drop and worst 12 months of each, and the return difference's tracking error. One year is reported, but is too short to judge the claim.

## 7. What is never done

As PREREGISTRATION-JOE20.md section 7: no exclusions added, no setting changed, the track never restarted or withdrawn because of its results; every month reported; a change of rules is a new model, run beside this one and published as such.

## 8. Predictions

**The founder (F25), recorded December 29, 2026:**
- **F25.1.** In the short term, the Joe 100 by Quality at 18% underperforms the Joe 20 by Size at 18%.
- **F25.2.** Over the long term, 10 to 20 years, it probably catches up with the Joe 20 by Size at 18% and passes it.

In the founder's words: "The Joe 100 will underperform the Joe 20 in the short term. Will probably catch up and pass the Joe 20 over the long term 10 to 20 years."

**Claude:**
- **Q1.** At three years, the Joe 100 by Quality at 18%'s volatility is between 12% and 16.5%, and below SPY's (condition 2 holds).
- **Q2.** At three years, its worst drop is no deeper than SPY's.
- **Q3.** At three years, the difference in annual return (Joe 100 by Quality at 18% minus SPY) is between −3 and +3 points; Claude's central estimate is about +0.5 point a year, well under the backtests' +1 to +1.5, because a backtest chosen for its result usually overstates what follows. Condition 1 (a higher Sharpe ratio) is more likely than not to hold at three years, mostly through the lower volatility.
- **Q4.** In some single years it trails SPY by more than 3 points; in the years it trails, the cause is mostly a rally led by companies with low gross profitability or by the largest companies it leaves out.

## 9. What this is not

Hypothetical performance of published rules, before tax, traded in a simulated account that holds no real money and filled at official closing prices. It is not a real account, not an offer to buy or sell anything, not investment advice, and not a promise or prediction of any customer's result. Any figure from it shown in marketing is labelled as hypothetical forward performance, with its dates.

## 10. The corrected backtest and the first ranking

**The corrected backtest** (December 16, 2026; BackTest branch claude/project-thread-8xxljb, commit ad9e8e9: prices kept only on days SPY closed, which removes 34 market holidays and moves the June 2026 rebalance to June 18), run afresh from the SEC's filings; no trading costs or fees; cash earning nothing:

| Nov 7, 2016 to Oct 23, 2026 | Joe 20 by Size at 18% | Quality at 18% | Quality at 20% | SPY |
|---|---|---|---|---|
| Annual return | 19.0% | 17.4% | 17.7% | 15.7% |
| Volatility | 15.9% | 14.4% | 15.1% | 18.0% |
| Sharpe ratio | 1.02 | 1.01 | 1.00 | 0.77 |
| Worst drop | −23.7% | −21.7% | −22.7% | −33.7% |
| Average share in stocks | 89% | 93% | 95% | 100% |

From March 19, 2012 to November 4, 2026, the quality portfolio at 20% returned 15.7% a year at 14.2% volatility (Sharpe 0.98, worst drop −22.7%), against SPY's 14.3% at 16.6% (0.79, −33.7%); at 18%, 15.4% at 13.7% (0.99). In block-bootstrap resamples (5,000, in three-month blocks) the 18% target's Sharpe ratio was ahead of 20%'s in 80 to 83%, and ahead of SPY's in 98%. The 50 most profitable of the 100 largest at 18% had a Sharpe ratio of 0.99 (2016) and 0.96 (2012); of the 200 largest, 0.93 and 0.87.

**The first ranking** (December 11, 2026): 72 of the 100 companies are ranked by gross profitability, and 28 by return on assets because they have never reported a gross profit or a cost of revenue.
- By gross profitability: AAPL, ABBV, ABNB, ABT, ADBE, AMAT, AMGN, ANET, APP, BSX, CI, CL, COP, CRM, CRWD, CSCO, CTAS, CVNA, DASH, DDOG, ECL, ELV, EW, FAST, FTNT, GILD, GOOGL, GWW, HD, IBM, ISRG, ITW, JNJ, KLAC, KO, LLY, LNG, LOW, LRCX, MCO, META, MMM, MNST, MO, MPWR, MRK, MSFT, MSI, MU, NET, NOW, NVDA, ORLY, PEP, PG, PLTR, PM, QCOM, ROST, RSG, SHW, SNDK, SNOW, SYK, TJX, TXN, UBER, UNH, VRT, VRTX, WDC, WMT.
- By return on assets: AFL, ALL, AXP, BLK, BRK-B, BX, CEG, CMCSA, CSX, DIS, EOG, HCA, HLT, HOOD, MA, MAR, MCD, MRSH, NEE, NSC, PGR, PLD, SO, SPG, TRV, UNP, UPS, V.
