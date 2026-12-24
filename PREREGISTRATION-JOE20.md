# Pre-registration §24: the Joe 20 by Size at 18%

*Written December 9, 2026. Frozen when version 1.4 of this repository is released and archived on Zenodo, before the Joe 20 by Size at 18%'s first close (December 31, 2026). A change to these rules is a new model, published as such.*

## 1. What is tested, and why this model

The Joe 20 by Size at 18% is a personal index of the 20 largest US companies, held at an 18% volatility target (the name gives both settings), compared with an S&P 500 fund (SPY) held fully invested. It tests one plain claim: **a higher return than SPY, at about SPY's risk.**

**When and why it was chosen, stated plainly.** On December 8, 2026 Tangent Atlas decided that its public forward test would run one model, chosen for the comparison a customer understands at once: a constant-volatility personal index against the fully invested index fund he would otherwise own. "Less risk" is abstract; "more return for the same risk" is not. The settings come from a backtest run on December 5, 2026, of the five years to the December 4, 2026 close (exploratory; before tax; cash earning nothing): 20 companies at an 18% target returned 13.5% a year at 17.4% volatility with a worst drop of −24.1%, against SPY's 11.5% at 17.5% and −24.5%. That is one five-year window, in which the largest companies did well; backtests of new strategies usually show more than they later earn. It is why these settings were chosen, not evidence that the claim will hold. This test is that evidence, from prices that did not exist when the rules were written.

**What it replaces.** The Joe 10 (PREREGISTRATION-JOE10.md) and the Joe 25, Joe 50 and Joe 100 (PREREGISTRATION-TIERS.md) ran from November 2026 and stop at the close of December 31, 2026, as a beta record, with a final report ([reports/beta-final.md](reports/beta-final.md) once written). They end because the test now runs one model chosen for its comparison, not because of their results: at one to two months old their returns are noise, and nobody can know whether an 18% target will do better or worse than 15% from here. Their one-, three- and five-year evaluations will not be made. Their state, series and reports stay in this repository.

## 2. The rules (frozen)

**The ranking (TA500 rules, the ledger's method).** Run by [forward/ranking.py](forward/ranking.py), an independent implementation of the ranking in Tangent Atlas's ledger, proven to give the same ranking from the same data (section 5).
- **The pool:** the closing price and volume of every US listing on the ranking day (EODHD's daily bulk file, which still lists companies since delisted); the 1,000 most traded by value that day among listings that may be common stock on the NYSE or Nasdaq; plus every company in the previous quarterly ranking's 300.
- **Eligible:** common stock of a company with its head office in the United States (from the address in the vendor's company data; none on record is kept), listed on the NYSE or Nasdaq; no limited partnerships; no depositary receipts (the vendor's ADR flag, or the name); traded for at least 12 months by the ranking day, from its first close on record. No exclusions.
- **One company, one line:** share classes of one company (same SEC CIK) are ranked once, at the largest shares outstanding × close among its classes, and held through the class with the most shares traded that day. (The Joe 10 held the class with the most dollars traded; the change keeps Berkshire Hathaway in its Class B shares on the days Class A trades more dollars at about $700,000 a share.)
- **Shares outstanding, as they stood on the day:** the latest quarterly count reported for a quarter ending on or before the ranking day, for the listed classes (units exchangeable for shares, as in an "Up-C" structure, are not counted), in the units of that day's close (Berkshire Hathaway converted between its classes). EODHD restates past counts for later splits, but not always, and never past closes, so each count is read as restated for none, some or all of the splits after it, whichever makes the series smoothest; a split is applied only if the closes around it bear it out (a spin-off recorded as a split is not); a count that leaves its neighbours by half or more and comes straight back is replaced by the one before. Two corrections of the vendor's records, each with its source, are listed in the code (`COUNTRY_CORRECTIONS`, `SPLIT_CORRECTIONS`); a new one is added only with a public source, before the ranking it affects, and is noted in the README.
- **Ranked by full market value** (shares × close). **Size:** the 20 largest. No buffer.
- **Schedule:** ranked at the close of the second Friday of March, June, September and December; rebalanced at the close of the third Friday. If either Friday is not a trading day, the last trading day before it.

**Constant Weight.** At each rebalance the target weights are each company's market value at the ranking close carried to the rebalance close by its total return (so a split or dividend in the week between changes nothing). Between rebalances the holdings are traded back to those weights, subject to the band below.

**The thermostat (18%).**
- Each close, the target share in stocks is min(1, 18% ÷ the stock holdings' volatility over the last 21 trading days, annualized with 252 days). The rest is cash, earning nothing.
- If the target differs from the current share in stocks by more than 2 points, every holding is traded to its target (the new share × its weight).
- Otherwise the share is left where it drifted, and a holding is traded back to its weight only when it is more than 0.5% of the portfolio away from it.
- 18% is about SPY's own volatility over long periods (17.5% over the five years to December 4, 2026; about 18.5% over 1993–2026). In calm markets the Joe 20 by Size at 18% is fully invested; in storms it holds cash.

**Costs and taxes.** The SEC fee on sales (0.21 bp); no commission. As in an IRA: no tax. Cash earns nothing (a customer's reserve could earn a rate; the test leaves it out).

**Execution, as a real broker trades.** An account of $1,000,000 at the start, held in whole shares: every trade is a whole number of shares at the closing price, the nearest to its target (a tie to the even number), the rule Tangent Atlas's ledger trades customers' accounts by. Brokers that sell fractions of a share charge heavily for them, so the test holds none. Dividends are paid in cash on their ex-date, on the shares held at the close before, and stay in cash until the bands trade them; a split multiplies the shares held, and a fraction left over is paid in cash at the close. The thermostat measures the stock holdings' daily returns, dividends included. The track is the account's value ÷ $1,000,000.

The portfolio arithmetic is [forward/holdings.py](forward/holdings.py), with 20 companies and an 18% target. Tangent Atlas's ledger and its five-year history run the same arithmetic in C#, proven against this file by a parity test.

## 3. The start

- **The first ranking:** December 11, 2026, at its close. It is built from EODHD's answers kept by Tangent Atlas's ledger on the evening of December 11 (every answer the ledger's ranking run received), read from those answers alone. The manifest of the answers the Joe 20 by Size at 18%'s ranking used is hashed (SHA-256) and the hash published in [archive/hashes.csv](archive/hashes.csv) that evening.
- **The first weights:** the rebalance of December 18, 2026, at its close.
- **The warm-up:** to give the thermostat its 21 days of history, the December 18 weights are held fully invested for the 45 calendar days to December 31, traded back to their weights at each close, in fractions, from adjusted closes. The warm-up only gives the thermostat its returns; it is not part of the record.
- **The record starts at 1.0 at the close of December 31, 2026**: $1,000,000 in cash, invested in whole shares at the thermostat's first reading, taken at that close. SPY starts at 1.0 at the same close. January 4, 2027 is the first day counted.
- **From then on:** daily, after each close; each quarterly ranking asks EODHD on the evening of its ranking day, keeps every answer it receives, and publishes the manifest's hash the same day (section 4).

## 4. The answers kept

Every quarterly ranking's EODHD answers (the bulk file, the symbol lists, each company's data, splits and the closes around them) are kept in a private repository, one folder per ranking, never rewritten. They hold the vendor's licensed prices, so they are not published; the SHA-256 of each folder's manifest (each request and the SHA-256 of its answer) is published the day it is made. Anyone later shown a folder can check it against that hash and rebuild the ranking exactly. A ranking is built from the vendor only within 7 days of its ranking day; otherwise only from answers kept, so a ranking is never built from what the vendor said later.

## 5. Parity with the ledger

The ranking that customers' personal indexes use is computed by Tangent Atlas's ledger (C#); the Joe 20 by Size at 18%'s by this repository (Python). The two are kept separate and proven to give the same ranking from the same answers: `python -m forward.parity` rebuilds every ranking the ledger kept, from the answers the ledger used, and compares rank, company, CIK, trading day and market value to the cent. The results are published in [parity/results.csv](parity/results.csv) (counts and tickers; no prices). The check is run on the December 11, 2026 ranking before this version is released, and again on each quarterly ranking. A difference is explained, fixed in one implementation or the other, and noted in the README before the ranking is used.

## 6. Benchmark and the claim

**SPY, fully invested**, total return from adjusted closes, from 1.0 at the close of December 31, 2026. Reported beside the Joe 20 by Size at 18% every month: total and annual return, volatility, worst drop.

**The claim** ("a higher return than SPY, at about SPY's risk") is evaluated at one, three and five years after the start, before tax. It **holds** at an evaluation when both:
1. the Joe 20 by Size at 18%'s annual return exceeds SPY's, and
2. the Joe 20 by Size at 18%'s volatility over the period is no more than 2 points above SPY's.

It **fails** if either does not. Also reported at each evaluation, whether or not the claim holds: the worst drop and the worst 12 months of each, the Sharpe ratio of each (with the 13-week Treasury bill rate), and the return difference's tracking error, so the reader can judge how much of the result is chance. One year is reported, but is too short to judge the claim: a lead of 2 points a year with about 8 to 10 points of tracking error is within chance for many years.

## 7. What is never done

No exclusions are added, no setting is changed and the track is never restarted or withdrawn because of its results. Every month is reported, good or bad, for as long as the test runs; if it is ever ended, the reason is stated and a final report published. A change of rules is a new model, run beside this one and published as such.

## 8. Predictions

**The founder (F24), recorded December 9, 2026:**
- **F24.1.** Over five-year periods the Joe 20 by Size at 18% outperforms SPY fully invested by **1 to 3 points a year**, before tax. The longer the period, the more confident the prediction.
- **F24.2.** At the three-year evaluation, the lead is also **1 to 3 points a year**.
- **F24.3.** With the target at 18%, the Joe 20 by Size at 18%'s volatility stays in a tight band around **17%**: between 16% and 18% over the three-year and five-year periods.
- **F24.4.** Years in which the Joe 20 by Size at 18% trails SPY are a minority, about **2 in 10**: at the five-year evaluation, no more than 2 of the calendar years 2027–2031.
- **F24.5.** The backtests carry into the future: volatile years favour the Joe 20 by Size at 18%; long, calm rising markets favour SPY. Over several business cycles, time removes the noise and shows the strategy outperforming an index ETF.

In the founder's words: "We predict that there will be a bad year here and there where we underperform, but on the scale of five year periods, we will outperform the SPY by 1% to 3%."

**Claude:**
- **Z1.** At three years, the Joe 20 by Size at 18%'s volatility is within 3 points of 18% and no more than 2 points above SPY's (condition 2 holds).
- **Z2.** At three years, the Joe 20 by Size at 18%'s worst drop is no deeper than SPY's.
- **Z3.** At three years, the difference in annual return (Joe 20 by Size at 18% minus SPY) is between −3 and +4 points. Claude's central estimate is about +1 point a year, half the five-year backtest's +2.0, because a backtest chosen for its result usually overstates what follows. Whether condition 1 holds at three years is close to a coin toss weighted somewhat in the Joe 20 by Size at 18%'s favour; at five years, somewhat more so.
- **Z4.** In some single years the Joe 20 by Size at 18% trails SPY by more than 5 points (concentration in 20 companies); its worst 12 months may at times be deeper than SPY's even when its volatility is lower.

## 9. What this is not

Hypothetical performance of published rules, before tax, computed from closing prices. It is not an account, not an offer to buy or sell anything, not investment advice, and not a promise or prediction of any customer's result. Any figure from it shown in marketing is labelled as hypothetical forward performance, with its dates.

## 10. Amendment of December 15, 2026: when the first ranking's answers were kept

Section 3 says the first ranking is built from answers "kept by Tangent Atlas's ledger on the evening of December 11". They were not. The ledger's run on December 8 priced the ranking at December 8's closes (a fault found on December 11 and fixed), and the answers of that run were not used. The ledger ran the ranking again on the evening of December 15, 2026 (New York), asking EODHD for every answer afresh, priced at the close of December 11, within the 7 days of the ranking day that section 4 allows; each answer's fetch time is in its store's `index.tsv`. The first ranking is built from those answers alone, and the manifest's SHA-256 is published in [archive/hashes.csv](archive/hashes.csv) on the day `prepare` is run (not on December 11). The first weights (the rebalance of December 18) and the start (the close of December 31) are unchanged. Because the ranking is read from EODHD's answers as they stood on December 15, a later revision by the vendor of a share count or a close cannot change it.

## 11. Amendments of December 16, 2026: a second model beside this one, and names that carry the ranking

Section 1 says the public test runs one model. On December 16, 2026, before this version was frozen, Tangent Atlas added a second, the Joe 100 by Quality at 18% (PREREGISTRATION-JOE100Q.md): the 100 most profitable of the 200 largest US companies, at the same 18% volatility target, from the same rankings and on the same days. It is run beside the Joe 20 by Size at 18% and reported beside it; nothing in the Joe 20 by Size at 18%'s rules, start or claim changes. The Joe 10 by Size, Joe 25 by Size, Joe 50 by Size and Joe 100 by Size still end at the close of December 31, 2026, as a beta record.

Also on December 16, every model is named with its ranking: **Size** (full market value) or **Quality** (profitability), in the form fixed on December 17: the count, then the ranking, then the target, "Joe 20 by Size at 18%". This model, written "the Joe 20 @ 18%" until December 16 and "Joe 20 @ 18% by Size" until December 17, is the Joe 20 by Size at 18%; the beta tracks are the Joe 10 by Size, Joe 25 by Size, Joe 50 by Size and Joe 100 by Size. Only the names change. Files, state and commands keep their earlier names (joe20, joe10, joe25, joe50, joe100), and records already published keep the names they were published with.

## 12. Amendment of December 16, 2026: the record is traded at the Play Money Brokerage

Section 2 says each trade is made at the closing price, the nearest whole number of shares to its target. That is a trade nobody can make: a real order is sized before the close, from a price seen before it. On December 16, 2026, before this version was frozen, Tangent Atlas decided that the record is the account of a broker that works as a real one does, traded by its ledger under the rules its customers' accounts follow. The ranking, the weights, the thermostat, the bands, the costs, the start and the claim do not change; only who places the orders, and the price they are sized from.

- **The broker.** Tangent Atlas's Play Money Brokerage: a simulated broker, holding no real money, used by the ledger's test environment and by this test under the same rules. Its prices on a trading day are EODHD's delayed US prices (about 15 minutes behind the market), all US stocks asked for in one request each minute from 9:45 AM to 4:15 PM New York; it makes up no price. Before 9:45 a security's last price is its previous official close.
- **The accounts.** Three Play Money accounts in the stats tenant (stats@tangentatlas.com), each holding $1,000,000 in cash before the close of December 31, 2026: the Joe 20 by Size at 18% and the Joe 100 by Quality at 18%, each a personal index portfolio traded by Tangent Atlas's ledger and by nothing else; and **SPY Fully Invested**, the benchmark (below).
- **The orders.** On each trading day the ledger reads the thermostat and the bands, with the delayed price of each holding standing in for that day's close, and sends the day's trades as market-on-close orders in whole shares, the nearest to each target (a tie to the even number). A real broker refuses a buy the account cannot pay for at the closing price, so two rules keep the orders within the cash (decision of December 17, 2026). First, the model's weight band (0.5%) is also the room left for the close: buys are sized as if prices close one band higher and rounded down to whole shares, and sales as if they close one band lower, on every day, rebalance days included. Second, the orders are sent sales first, then purchases from the largest to the smallest; should the cash still fall short at the close, only the smallest purchases are refused, and the bands trade them on a later day. An account at 100% stocks, such as SPY Fully Invested, therefore holds about one band of its first purchase in cash, within its band, until dividends take its cash past it. The broker accepts market-on-close orders until 4:05 PM New York, the exchanges' 3:50 PM cutoff moved by the feed's delay, and rejects any later. An order is sized from the latest price the ledger has, whatever its time (decision of December 24, 2026, before this version was frozen; until then this section said that an order is not sized from a price more than 30 minutes old, and that such a holding is not traded that day). A price more than 30 minutes behind the market raises a warning to the people who run the test, and changes no order; the same price stands in for that day's close in the thermostat's reading. If a holding or a target has no price at all, no order is sized until it has one. Every day an order was sized from a price more than 30 minutes behind the market is listed in the month's report.
- **The fills.** Every order fills at EODHD's official closing price of that day, with the SEC fee on sales, never at a delayed price. The broker neither uses nor shows the official close until its order window has closed.
- **Early closes.** On a day the exchanges close at 1:00 PM, every time above moves with the close: the cutoff is 1:05 PM and the prices stop at 1:15 PM.
- **The record** is the account's value at each official close, from the broker's fills, dividends and splits, ÷ $1,000,000. The delayed prices are never used in the record or its statistics.
- **SPY Fully Invested, the benchmark.** A manual portfolio, 100% SPY. At the close of December 31, 2026 it buys the whole number of SPY shares $1,000,000 pays for (the nearest below, so cash is never negative), with a market-on-close order sent by the ledger. Its one automatic action is reinvesting its dividends: on any trading day its cash is more than 0.5% of the account, the ledger buys the whole number of SPY shares that cash pays for, in the same way and at the same time as the models' orders. It is never otherwise traded or rebalanced. Section 6's benchmark is this account: the claim compares the Joe 20 by Size at 18% with SPY Fully Invested, both at their official closes, with the same costs and the same order rules. SPY's total return from adjusted closes (every dividend reinvested on its ex-date) is reported beside it every month, as a check; the account trails it only by the cash waiting under the band, a few hundredths of a point a year.
- **A missed day.** If no order of the day is accepted before the cutoff (the ledger or the broker not running, or a holding or a target with no price at all), nothing is traded that day: the holdings stand, the day is counted at its official close, and the next trading day trades as the rules then say. A missed trade is never made afterwards at a past close. Every missed day is listed in the month's report.
- **The daily check.** After each close this repository reads the account's orders and fills from the broker, recomputes the day's trades from the rules, the official closes and the delayed prices the ledger sized them from (kept with each order), and publishes the count of differences in [parity/](parity/). A difference is explained in the month's report. The record stays the account's; the check shows how far it is from the rules.

Section 2's execution at the closing price is what the daily check computes, and what the warm-up (section 3) uses. Section 9's "computed from closing prices" now reads "traded in a simulated account that holds no real money and filled at official closing prices". Before December 31, 2026, both models are traded at the broker in a dry run, kept out of the record, to prove the daily check agrees.
