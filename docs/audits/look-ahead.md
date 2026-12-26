# Audit: look-ahead bias and fair comparisons

24 December 2026. The aim was to break the backtest: find any way that information from after 09:15 UK time on D-1
reaches the decision for day D, or any comparison that flatters the model.

**Result.** No leak that changes the results was found. One timing rule is slightly too loose. The more serious problem
is a comparison: the baselines are weak, so the stated value of a better forecast is about seven times too large.
One sentence in notebook 5 is contradicted by the data.

**What was done afterwards (26 December 2026).** The 28-day average is now the benchmark in notebooks 4, 5, the
dashboard and the live test. A forecast must be stamped 10 minutes before the decision. Notebook 5 now states the
expected-against-actual result from the data, separately for 2023 and the test period. The auction's hours are noted in
its limits. The figures below are from the audit date, before these changes.

Money below is GBP per MW per year. Test = 2024 onwards (1,079 days), 2023 = development year (355 days).
Ranges are 95%, from resampling whole weeks 5,000 times.

## Problems found

### 1. The value of the forecast is measured against weak baselines (high)

"Copy last week" uses one noisy day. An equally simple rule needs no model: use the **average price at each clock time
over the last 28 days** (up to D-2), then plan on it.

| Strategy | 2023 | Test |
|---|---|---|
| Fixed clock rule (2022 hours, never updated) | 19,207 | 13,664 |
| Copy last week | 16,104 | 16,484 |
| 7-day average by clock time | 22,175 | 23,109 |
| **28-day average by clock time** | **23,439** | **23,639** |
| Linear model | 24,083 | 23,499 |
| LightGBM | 24,766 | 24,843 |
| Perfect hindsight | 37,724 | 33,962 |

| LightGBM minus | Test difference | 95% range |
|---|---|---|
| Copy last week | 8,359 | 7,284 to 9,456 |
| 28-day average | **1,205** | 312 to 2,118 |

The linear model does not reliably beat the 28-day average (-140, range -1,236 to 898).

*Fix:* add the 28-day average as a strategy in notebooks 4 and 5, and make it the main comparison. Two averages were
tried here. 28 days is also the better one on 2023 alone, so the choice does not depend on the test period.

### 2. The text says the optimiser is too optimistic; the test data say the opposite (high)

Notebook 5, section 5.6, has a fixed heading and explanation: expected profit should be higher than actual profit.
On 2023 it was (29,008 expected, 24,766 actual). On the test period it was **lower** (23,607 expected, 24,843 actual).
The number below the text is computed, so the published notebook would contradict itself.

*Fix:* choose the wording from the result, and show both periods.

### 3. "Published before 09:15" is not quite what the code does (medium, small effect)

`as_of` keeps forecasts with `publish_time <= cutoff`, and `publishTime` is a stamp, not the moment of arrival. The live
API was polled every 45 seconds or so on 24 December:

| Record | Stamp (UTC) | First seen (UTC) |
|---|---|---|
| Demand forecast | 09:13 | 09:15:31 |
| Demand forecast | 09:43 | 09:45:17 |
| Wind forecast | 09:30 | 09:30:48 |

So a demand forecast stamped 09:15 could not have been read at 09:15. The table uses such rows for 8,110 half hours on
807 days, nearly all 00:00 to 05:00, the hours when the battery charges. They sit mostly in 2022, 2023 and early 2024.

Effect, measured by rebuilding everything with a 10-minute arrival delay: 7,963 demand values change, none are lost.
LightGBM changes by +37 on test (range -166 to 238) and +213 on 2023 (range -229 to 658). **The conclusions stand.**

*Fix:* require `publish_time <= cutoff - 10 minutes`, or say plainly that stamps are used as arrival times.

### 4. The simulated market is not the auction it refers to (medium, disclose)

Nord Pool's GB product specification (18 April 2023) describes the 09:50 auction as **hourly**, for a delivery day from
**23:00 to 23:00** UK time. The battery here trades **half hours**, midnight to midnight, at an index price. An older
Elexon index definition (2012) gives day-ahead auction trades zero weight; the current one could not be opened.

Forcing hourly prices lowers LightGBM by 133 on test and perfect hindsight by 905, so the resolution matters little.
The last hour of each day belongs to the next auction. Deciding it a day early is a handicap, not a leak.

*Fix:* one sentence in the limits: this is a day-ahead *decision* paid at an index price, not a replay of the auction.

### 5. Smaller points (low)

- **Zero volume does not always mean "nothing traded".** Elexon's service description says prices and volumes are set to
  zero when volume is under a liquidity threshold or data was not submitted. Treating them as missing is right; the
  explanation in notebook 2 is too narrow.
- **31 days are left out because of what happened on the day itself** (missing prices or forecasts). It is the same for
  every strategy. Their average price is close to the rest (127 against 112). Nine of the 31 are in the test period.
- **The demand feed changed.** By 22 December 2026 the separate 08:45 forecast was no longer in the days sampled, and
  every update covered both days. The live test therefore gets slightly different inputs from most of the backtest.

## Checked and found sound

| Question | How it was checked | Result |
|---|---|---|
| Do features use anything unknown at 09:15? | For **all 1,818 days**, on the raw data: every price from 08:00 on D-1, and every late forecast (867,160 demand, 440,655 wind rows), replaced with nonsense | 0 days changed. As a control, changing the 07:30 price changed 1,816 days |
| Does the saved table match the code? | Rebuilt from raw | Identical |
| Are prices before 08:00 available by 09:15? | Live API: the 09:30 period appeared at about 09:42 | Yes, with over an hour to spare (one observation) |
| Is wind known in time? | Age of every forecast used | 105 to 165 minutes old at the cut-off, never close |
| UTC, UK time and clock changes | Cut-off recomputed from UK wall-clock time; 46 and 50 period days tested | Correct. Raw dates and period numbers all match |
| Is 09:15 before the auction closes in summer too? | Nord Pool: gate closure "09:50 GMT/BST" | Yes |
| Does monthly training see the future? | Prices from the day before the month corrupted | Predictions unchanged |
| Does the price range use later misses? | Recomputed for 15 dates with later prices corrupted | Unchanged |
| Fixed-rule hours | Computed from 2022 only (02:30 and 17:00) | Sound, but see problem 1 |
| Waiting threshold | Chosen on 2023: GBP 0, so it never waits | Sound. No tested threshold does better, in 2023 or in the test period |
| Choice of target, and the ideas in notebook 4b | Read the code | 2023 only; 4b never loads later rows |
| Holidays | The one-off holidays are 3 June 2022, 19 September 2022 and 8 May 2023 | All before the test period and public before the decision; the first two from general knowledge |

## Not proven

- Arrival times were measured on one morning. Delays in 2022 to 2025 are unknown, and Elexon's documentation does not
  define `publishTime` precisely. The important 08:45 demand forecast has 30 minutes to spare.
- Whether Elexon later corrected old index prices cannot be seen: the API returns only the current value.
- The corruption tests prove the code respects the stamps. They cannot prove that the stamps are true.

## Repeat it

`python -m pytest tests/test_audit_leakage.py` runs the main checks: two real two-month windows with clock changes,
price age, cut-off on clock-change days, monthly training and range calibration. The money comparisons were one-off runs.

Sources: [Elexon API](https://data.elexon.co.uk/swagger/v1/swagger.json),
[Elexon BMRA service description](https://assets.elexon.co.uk/wp-content/uploads/2018/11/28160210/BMRA_SD_v21.2_P369.pdf),
[Elexon index definition, 2012](https://assets.elexon.co.uk/wp-content/uploads/sites/11/2012/02/28171703/CP1359_MIDS_v6-0_redlined.pdf),
[Nord Pool GB specification](https://www.nordpoolgroup.com/497dea/globalassets/download-center/rules-and-regulations/product-specifications-gb-18.04.23.pdf).
Contains BMRS data (c) Elexon Limited copyright and database right 2026.
