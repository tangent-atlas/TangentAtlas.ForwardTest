# The Joe 20 by Size at 18% forward test

A public, dated record of how the **Joe 20 by Size at 18%** performs from December 31, 2026 on: Tangent Atlas's personal index of the 20 largest US companies, held at an 18% volatility target, run by rules frozen before its first close. It is compared with an S&P 500 fund (SPY) held fully invested, and tests one claim: **a higher return than SPY, at about SPY's risk.**

- **The rules, the claim and the predictions:** [PREREGISTRATION-JOE20.md](PREREGISTRATION-JOE20.md), archived on Zenodo as version 1.4 before the first close.
- **The track:** [data/joe20.csv](data/joe20.csv), updated after every US market close: the share in stocks, and the Joe 20 by Size at 18% and SPY, each starting at 1.0 at the close of December 31, 2026.
- **Corrections:** EODHD corrects some closes in the days after a close. A published day is valued again at the corrected closes for 10 days and is then settled; every value and return restated is listed, with what it was, in `data/revisions.csv`. The columns computed from them are computed again without being listed, and changes too small to matter are ignored ([PREREGISTRATION-JOE20.md](PREREGISTRATION-JOE20.md), section 12, gives the thresholds).
- **Monthly reports:** [reports/](reports/), every month, each also a release that Zenodo archives with its own DOI. Evaluations at one, three and five years.
- **Daily timestamps:** each daily run lists the SHA-256 of every published file in [timestamps/](timestamps/) and has [OpenTimestamps](https://opentimestamps.org) anchor the list in the Bitcoin blockchain, so that anyone can check a day's figures existed by that day, and not only by the month's Zenodo version. How to check one is in [forward/stamp.py](forward/stamp.py).
- **The answers kept:** every quarterly ranking's data from the vendor (EODHD) is kept privately, because it holds licensed prices; the SHA-256 of each ranking's manifest is published the same day in [archive/hashes.csv](archive/hashes.csv), so the ranking can later be rebuilt exactly and shown to have had no look-ahead.
- **Parity with the ledger:** the ranking here and the one in Tangent Atlas's ledger are two independent implementations of the same rules, checked against each other on the same data: [parity/results.csv](parity/results.csv).

**Beside it, the Joe 100 by Quality at 18%** ([PREREGISTRATION-JOE100Q.md](PREREGISTRATION-JOE100Q.md)): the 100 most profitable of the 200 largest US companies (gross profit or, for banks and insurers, net income, to total assets, from SEC filings made by each ranking day), weighted by market value, at an 18% volatility target, as the Joe 20 by Size at 18%; the same days, the same arithmetic and the same start, against the same SPY. Its track is [data/joe100q.csv](data/joe100q.csv); it tests a better return for its risk than SPY's, at no more than SPY's risk.

In short, the Joe 20 by Size at 18% holds the 20 largest US companies by full market value, weighted by size at each quarterly rebalance and traded back to those weights every day (Constant Weight). Its cash is set every day so its volatility stays at 18%, about SPY's own over long periods: fully invested in calm markets, partly in cash in storms.

## Check it yourself

The track is computed by [forward/](forward/) from closing prices and nothing else. The code that runs each day is the code in this repository: see [.github/workflows/daily.yml](.github/workflows/daily.yml) and the run history under Actions.

```
python -m pytest                                  # the rules, on synthetic markets with known answers
EODHD_API_TOKEN=... python -m forward.joe20 daily
python -m forward.parity <answers> <rankings.csv>  # the ranking against the ledger's, from the same answers
```

## History of this record

Version 1.0 (November 4, 2026) froze a forward test of the Ken 11, the illustration on tangentatlas.com, built for one fictional customer. It was withdrawn on November 4, 2026, before its first close, so that the public record tests a generic model rather than an illustration; no Ken 11 results were ever computed. Its rules remain in version 1.0 on Zenodo.

Version 1.1 (November 2026) froze the Joe 10: the 10 largest US companies at a 15% volatility target. Version 1.2 added the Joe 25, Joe 50 and Joe 100 and the ranking archive. Version 1.3 (November 23, 2026) amended their eligibility rules before the December 2026 ranking (head office, the vendor's ADR flag, 12 months of trading).

Version 1.4 (December 2026) starts the Joe 20 by Size at 18% and ends the four earlier tracks. On December 8, 2026 Tangent Atlas decided that its public test would run one model, chosen for the comparison a customer understands at once: more return than the fully invested index fund he would otherwise own, at about the same risk. The one-, three- and five-year evaluations their pre-registrations named will not be made. Version 1.4 also moves the ranking to the method of Tangent Atlas's ledger (the vendor's daily file of every US listing, and share counts as they stood on the day, corrected for the vendor's handling of splits), so that the ranking tested here is the one customers' personal indexes use. See [PREREGISTRATION-JOE20.md](PREREGISTRATION-JOE20.md), sections 1 and 2.

**The four earlier tracks, stopped.** Version 1.4's rules say that the four earlier tracks run to the close of December 31, 2026, end with a final report, and keep their series and reports here. That was changed on December 30, 2026: they were a trial run to work out the process, so they were stopped with their figures of December 29, no final report will be made, and their state, series and reports were taken out of the current files. Their figures also had a fault: dividends paid after their starts were lost, for the tracks and for SPY. Nothing is hidden by this: their rules stay here, and what was published can still be read in this repository's history and in the versions Zenodo already holds (November's results and version 1.4). The two models that start on December 31, 2026 are not affected.

## What this is not

Hypothetical performance of published rules, before taxes, computed from closing prices. It is not an account, not an offer to sell or buy anything, and not investment advice. Past and simulated results don't predict future ones.

## Licence

Apache License 2.0. Prices come from EODHD and are used under its licence; they are not redistributed here.

## The dry run (not part of the record)

From the close of December 16 to the close of December 30, 2026, both models are also run daily by their own code, started early and kept in the private repository ([forward/dryrun.py](forward/dryrun.py)), to find faults before the record starts. Its results are not published as results and are not part of either track. The Play Money accounts traded in the same days, from December 17; those days are in [data/dry-run/](data/dry-run/), apart from the record, and the accounts are emptied and opened again with $1,000,000 before the close of December 31.
