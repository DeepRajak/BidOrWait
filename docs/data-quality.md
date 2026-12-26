# Data quality audit

Independent check of `data/raw` and of the cleaning in `notebooks/02_clean_data.ipynb`, 24 December 2026.
Period covered: 1 January 2022 to 23 December 2026 (1,818 days, 87,264 half hours).

**Verdict: the data is fit for the question.** Nothing found invalidates the table. Two points need a decision
(the cut-off comparison, and zeros in the live demand feed) and several limits should be stated with the results.

**Update, 26 December 2026:** both points are fixed. A forecast now counts only if it is stamped at least 10 minutes
before the 09:15 decision, and demand of 0 MW or less is ignored. The text below describes the data as audited.

## Needs a decision

### 1. Forecasts stamped exactly 09:15 are accepted

The stated rule is "published *before* 09:15". The code (`as_of`) uses "at or before". On **807 days**, 8,110 half
hours (9% of the table) use a demand forecast stamped exactly 09:15:00. Apart from one full day
(19 December 2026), these are the ten half hours from 00:00 to 05:00, which is when a battery usually charges.

| Year | Days affected | Mean change if "before" is enforced | Demand error now | Demand error, strict |
|---|---|---|---|---|
| 2022 | 361 | 246 MW | 388 MW | 421 MW |
| 2023 | 323 | 230 MW | 376 MW | 417 MW |
| 2024 | 122 | 210 MW | 307 MW | 343 MW |
| 2025 | 0 | - | - | - |
| 2026 | 1 | 0 MW | 829 MW | 829 MW |

Errors are for the affected half hours only. The pattern has a cause: early stamps fall on exact quarter hours, and
later ones usually fall a minute or more after. So training and development years get slightly fresher overnight
demand than most of the test period. A strict rule would treat all years alike and loses no half hour.
The effect on profit was **not measured**; it needs the models to be retrained.

### 2. The live demand feed contained zeros on 18 December 2026

Publications on that morning included 557 forecasts of 0 MW, for 16, 19 and 20 December. They also covered more days
than usual (192 half hours each). Since then the day-ahead part is refreshed every half hour, with 85 to 98 half hours
per publication against 36 to 49 the day before. The feed's behaviour has changed, so live runs need watching.

- **History is not affected.** The 08:45 publication corrected 19 December before the cut-off. The lowest demand
  value in the model table is 12,080 MW.
- **A live run could be.** `clean_prices` guards against empty prices, but nothing guards against zero demand.
  Forecasts of 0 MW or less should be treated as missing before the newest value is chosen.

## Prices

| Check | Result |
|---|---|
| Duplicate timestamps | 0 |
| Date or period labels that disagree with the UK clock | 0 |
| Half hours with no row | 13, on 10 days. Requested again from Elexon: still missing at the source |
| Half hours with zero traded volume | 56, on 17 days, all priced at exactly 0. Correctly set to missing |
| Price of 0 with real volume | 2, kept |
| Negative prices with volume | 1,891 (131 in 2022, 349 to 495 a year since) |
| Prices above £500/MWh | 301, on 29 days, 280 of them in 2022 |

**The big prices are real.** They come in runs of neighbouring half hours, not single bad points, and have normal traded
volume. Elexon's separately calculated imbalance price was also extreme on the same days:

| Day | Highest market price | Imbalance price, same half hour | Imbalance price, day's highest |
|---|---|---|---|
| 24 Jan 2022 | £1,562 | £4,006 | £4,036 |
| 12 Dec 2022 | £821 | £291 | £1,650 |
| 7 Mar 2023 | £580 | £1,950 | £1,950 |
| 14 Oct 2024 | £605 | £629 | £669 |
| 8 Jan 2025 | £1,353 | £2,900 | £2,900 |
| 23 Jun 2026 | £561 | £800 | £800 |

The deepest negative price (-£103 on 6 September 2025) matches an imbalance price of -£87.

**A few prices rest on very little trade.** 22 half hours traded under 50 MWh, against a typical 1,200 to 2,800.
Next to some zero-volume gaps, one price and volume is repeated over four half hours (27 September 2023 and 27 June 2025).
Those days are already excluded.

**One day matters a lot.** Measured as the four dearest minus the four cheapest half hours, 8 January 2025 alone holds
5.0% of the whole year's price spread, and the best ten days hold 11%. Annual profit should be shown with and without it.

## Excluded days

31 days are dropped: 12 in 2022, 10 in 2023, 1 in 2024, 4 in 2025 and 4 in 2026. Most lose the whole day over one to
eleven missing half hours. **The rule is fair between strategies, but not neutral for totals:**

- 6 September 2025 had the 5th widest spread of its year and is dropped for one empty half hour.
- 28 June 2025 ranked 15th in its year, and 12 September 2026 ranked 11th.
- In 2025 the four dropped days had an average spread of £118, against £66 for the days kept.

So reported test totals are for complete days, not the full calendar, and probably slightly low.

"Complete" refers to price and forecasts on the day itself. **It does not promise complete price history.**
22 complete days from 2023 onwards have at least one missing `price_d2` (11 in 2023, 2 in 2024, 4 in 2025, 5 in 2026).
LightGBM accepts that; a strategy that plans directly on `price_d2` must fill the gap or it will fail.

## Forecasts known at the decision time

| Check | Demand (`NDF`) | Wind (`WINDFOR`) |
|---|---|---|
| Conflicting values for one publication and target | 0 | 0 |
| Exact duplicate rows | 47 (May 2022), harmless | 0 |
| Days with no usable forecast | 2 (26 and 27 Feb 2022) | 0 |
| Days partly covered | 2 (25 Feb and 1 Mar 2022) | 0 |
| Typical age at the decision | about 30 minutes | 1h45 in winter, 2h45 in summer |
| Unusually old (over 3 hours) | 1 day: 25 Feb 2022, 24.5 hours, already excluded | 0 |

The wind maximum of 10.75 hours shown in notebook 2 comes from target times outside the study period.
In summer the next wind forecast arrives at 09:30 UK time, 15 minutes after the cut-off, so the 06:30 one is used.
In winter the 07:30 one is used. Wind information is therefore an hour older in summer.

**Two demand forecasts were badly wrong, and should stay.** Both are in the test period and were really published that way:

- 5 March 2025: midday demand forecast at 13,600 to 17,200 MW, against about 25,000 MW in later versions.
  Average error for the day 2,989 MW.
- 16 February 2025: from 13:00 the forecast jumps by 7,107 MW to about 40,000 MW. The next version said 33,000 MW.

A real operator would have seen the same numbers. They are good examples for the "when not to trade" question.

## Forecast error against what happened

Compared with Elexon outturn (initial national demand, and metered wind by fuel type).

| Year | Demand: average error | Demand: bias | Wind: average error | Wind: bias |
|---|---|---|---|---|
| 2022 | 625 MW | +20 MW | 1,070 MW | +312 MW |
| 2023 | 600 MW | +16 MW | 1,390 MW | +685 MW |
| 2024 | 627 MW | -6 MW | 1,593 MW | +1,148 MW |
| 2025 | 712 MW | +40 MW | 1,675 MW | +1,275 MW |
| 2026 | 763 MW | -30 MW | 1,749 MW | +1,478 MW |

- **Demand** is close to unbiased, with error rising since 2024.
- **Wind** is forecast too high, and more so each year. A likely reason is that wind farms are increasingly told to
  switch off when the network is full, which outturn includes and the forecast does not. That was not tested.
  Either way, the meaning of `wind_mw` drifts, so a model trained on older years may misread it. Monthly
  retraining helps but does not remove this. The largest daily gap was 7,677 MW on 27 October 2026.
- 38 wind outturn values of zero or less, across 18 days, look like reporting faults. Outturn is not used by the models.

## Time and units

- Every clock-change day has the right number of periods (46 or 50), a full set of prices and forecasts, and is complete.
- Hour-to-hour changes in both forecasts line up best with outturn at zero shift, in winter and in summer.
  There is no one-hour time zone error.
- Two days after each spring change, two half hours have no `price_d2`; seven days after, two have no `price_d7`.
  Those clock times did not exist. This is correct.
- Demand and wind are in MW, volume in MWh and price in £/MWh. Ranges are plausible: demand 12,080 to 46,820 MW, wind
  334 to 22,453 MW.
- Demand minus wind falls as low as -6,814 MW. This is possible: national demand is counted after small local
  solar and wind, and the surplus can be exported or stored.

## Not checked

- The effect of either decision above on forecast error or profit.
- The market index against the day-ahead auction price on every day; only sampled months were compared earlier.
- Whether Elexon's publication stamps equal the moment data could actually be downloaded.
- Whether any price was revised after first publication. The archive shows only the latest value.

Contains BMRS data (c) Elexon Limited copyright and database right 2026.
