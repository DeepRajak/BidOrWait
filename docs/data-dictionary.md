# Data dictionary

What each file holds, in which unit, and **when each value becomes known**. How the files fit together is in
[architecture.md](architecture.md).

**Conventions**

- **D** is the delivery day, a UK calendar day. **D-1** is the day before. The decision for D is taken at **09:15 UK time on D-1**.
- `date` is the UK delivery day. `period` counts half hours from UK midnight: 1 to 48, or 46 and 50 on clock-change days.
- `start_utc` is the start of the half hour in UTC. `local_time` is the same moment on the UK clock, as `HH:MM` text.
  On the autumn clock-change day, 01:00 and 01:30 appear twice.
- Prices are GBP per MWh, power is MW, energy is MWh, money is GBP for a 1 MW / 2 MWh battery.
- "Price" is always the Elexon APXMIDP market index, a stand-in for the day-ahead auction price.
- An empty CSV cell means "not known" or "does not apply", never zero.

## 1. Raw data: `data/raw/`

Written by notebook 01. Not published.

### `prices.parquet` (Elexon dataset `MID`, provider `APXMIDP`; 87,251 rows)

| Column | Unit | Meaning |
|---|---|---|
| `start_utc` | UTC | Start of the half hour |
| `date`, `period` | | Settlement date and period, as sent by Elexon |
| `price` | GBP/MWh | Index price. A row with zero volume has price 0, which is not a real price |
| `volume` | MWh | Traded volume behind the price |

*Known:* after the half hour. In one live check, the 09:30 UK period appeared at about 09:42. The file has no publication
time, so the features limit prices by their start time instead.

### `demand/YYYY-MM.parquet` (Elexon dataset `NDF`, national boundary only; 1,117,438 rows in all files)

| Column | Unit | Meaning |
|---|---|---|
| `publish_time` | UTC | Elexon's publication stamp |
| `start_utc` | UTC | Half hour being forecast |
| `demand_mw` | MW | Forecast national demand |

Holds what was published from 04:00 to 11:00 UTC on the day before each delivery day. *Known:* at `publish_time`,
plus a delay of up to about two and a half minutes in the live check.

### `wind/YYYY-MM.parquet` (Elexon dataset `WINDFOR`; 950,551 rows in all files)

| Column | Unit | Meaning |
|---|---|---|
| `publish_time` | UTC | Elexon's publication stamp |
| `start_utc` | UTC | **Hour** being forecast (not half hour) |
| `wind_mw` | MW | Forecast wind generation |

Each file starts four days before its month, so neighbouring files overlap. *Known:* at `publish_time`.

### Other files

| File | Content |
|---|---|
| `bank_holidays.json` | GOV.UK bank holidays. Only England and Wales is used. Known well ahead |
| `manifest.json` | Download time, first and last day, row counts, attribution |

In both forecast datasets one target time has many rows, one per publication. Notebook 02 keeps the newest one stamped
**at or before 09:05** UK time on D-1: ten minutes before the 09:15 decision, so that it has time to arrive. Demand
forecasts of 0 MW or less are a feed error and are ignored.

## 2. Model table: `data/processed/model_table.parquet`

Written by notebook 02. One row per half hour, 1 January 2022 to 23 December 2026: 87,264 rows, every half hour present.

### Keys, target and flag

| Column | Unit | Meaning | Known |
|---|---|---|---|
| `date`, `period`, `start_utc`, `local_time` | | Keys, see conventions | Always |
| `price` | GBP/MWh | **Target.** Missing if there was no row or no traded volume | After the half hour on D |
| `day_complete` | true/false | Every half hour of the day has a price, a demand forecast and a wind forecast | After D. Used to choose scored days, never as an input |

### The 22 features

All are known by 09:15 on D-1.

The table also holds `price_avg28` (GBP/MWh): the mean price at the same clock time over the 28 days up to D-2. It is
not a model input; it is the simple forecast the model is measured against.

| Feature | Unit | Meaning | Newest information used |
|---|---|---|---|
| `demand_mw` | MW | Demand forecast | Stamp at or before 09:05, D-1 |
| `wind_mw` | MW | Wind forecast. The hourly value is used for both half hours | Same |
| `net_mw` | MW | `demand_mw - wind_mw` | Same |
| `net_day_mean`, `net_day_min`, `net_day_max` | MW | Mean, lowest and highest `net_mw` of day D | Same |
| `net_vs_day` | MW | `net_mw - net_day_mean` | Same |
| `net_rank` | 0 to 1 | Rank of `net_mw` within day D, as a share. 1 is the highest | Same |
| `hour` | hours | UK clock hour with half hours as decimals: 13.5 is 13:30 | Calendar |
| `weekday` | 0 to 6 | Monday is 0 | Calendar |
| `month` | 1 to 12 | UK month | Calendar |
| `doy_sin`, `doy_cos` | -1 to 1 | Day of the year as a point on a circle, so December is next to January | Calendar |
| `is_weekend`, `is_holiday` | 0 or 1 | Weekend; bank holiday in England and Wales | Calendar |
| `price_d2` | GBP/MWh | Price at the same clock time on D-2 | End of D-2 |
| `price_d7` | GBP/MWh | Price at the same clock time on D-7 | End of D-7 |
| `d1_morning_mean` | GBP/MWh | Mean price of the half hours starting before 08:00 on D-1 | 08:00, D-1 |
| `d2_mean`, `d2_min`, `d2_max` | GBP/MWh | Mean, lowest and highest price of D-2 | End of D-2 |
| `week_mean` | GBP/MWh | Mean of the daily mean prices from D-8 to D-2. Needs at least four of the seven | End of D-2 |

Price features can be missing: at the start of 2022, after a price gap, and at clock times that did not exist on a
spring clock-change day. The LightGBM and linear models can learn either the price itself or its difference from
`week_mean` (or `d2_mean` if that is missing). On 2023 the price itself earned more, so that is what they learn.

`model_choice.txt`, next to the table, records that choice as `relative` or `raw`. Notebook 04 makes it on 2023 only.

## 3. Forecasts: `data/processed/predictions.parquet`

Written by notebook 04. Same rows as the model table, from 1 January 2023, including days that are not complete.

| Column | Unit | Meaning | Known |
|---|---|---|---|
| `date`, `period`, `start_utc`, `local_time` | | Keys | Always |
| `price` | GBP/MWh | Actual price, for scoring | After the half hour |
| `is_complete` | true/false | Same as `day_complete` | After D |
| `demand_mw`, `wind_mw` | MW | As in the model table | 09:15, D-1 |
| `f_last_week` | GBP/MWh | `price_d7`; if missing `price_d2`, then `week_mean` | End of D-2 |
| `f_avg28` | GBP/MWh | `price_avg28`; if missing `f_last_week` | End of D-2 |
| `f_linear` | GBP/MWh | Ridge regression forecast | 09:15, D-1 |
| `f_lightgbm` | GBP/MWh | LightGBM forecast, trained on absolute error | 09:15, D-1 |
| `q10`, `q90` | GBP/MWh | LightGBM 10% and 90% quantiles, before adjustment | 09:15, D-1 |
| `low`, `high` | GBP/MWh | `q10` and `q90` adjusted to aim for 80% coverage, using misses from D-61 to D-2 | 09:15, D-1 |

The models are refitted for each month. The training data ends two days before the month begins.

## 4. Result tables: `outputs/tables/`

Written by notebook 05. Complete days only, from 1 January 2023. Everything here is calculated **after** delivery,
except the columns marked *before*, which hold what was known at the decision.

### `daily_results.csv`: one row per day and strategy

| Column | Unit | Meaning |
|---|---|---|
| `date` | | Delivery day |
| `strategy` | | One of the seven names in `strategies.csv` |
| `value_gbp` | GBP | Profit at actual prices, after energy losses and wear |
| `expected_gbp` | GBP | *Before.* Profit at the prices the strategy planned with. Empty for Fixed clock rule. For Perfect hindsight it equals `value_gbp` |
| `mwh_delivered` | MWh | Energy discharged. 1.84 MWh is one full cycle |
| `sample` | | `development` (2023) or `test` (2024 onwards) |

### `half_hourly.csv`: one row per half hour, LightGBM strategy only

| Column | Unit | Meaning |
|---|---|---|
| `date`, `period`, `local_time` | | Keys |
| `price` | GBP/MWh | Actual price |
| `f_lightgbm`, `low`, `high` | GBP/MWh | *Before.* Forecast and range |
| `demand_mw`, `wind_mw` | MW | *Before.* Forecasts, not outturn |
| `charge_mw`, `discharge_mw` | MW | *Before.* Planned power bought and sold, 0 to 1 |
| `stored_mwh` | MWh | *Before.* Energy in the battery at the **end** of the half hour, 0 to 2 |

Numbers are rounded to four decimals.

### `strategies.csv`

| Column | Meaning |
|---|---|
| `strategy` | Fixed clock rule, Copy last week, 28-day average, Linear model, LightGBM, LightGBM cautious, Perfect hindsight |
| `sort_order` | Display order, 1 to 7 |

*LightGBM cautious* plans to buy at `high` and sell at `low`. *Perfect hindsight* plans on the actual price; it is a ceiling,
not a strategy anyone could run.

### `sensitivity.csv`: one row per battery setting and strategy, test period

| Column | Unit | Meaning |
|---|---|---|
| `efficiency` | share | Round-trip efficiency: 0.80, 0.85 or 0.90 |
| `wear_gbp` | GBP/MWh delivered | Wear cost: 0, 5, 10 or 20 |
| `max_cycles` | per day | 1. One extra setting (0.85, 5) allows 2 |
| `strategy` | | 28-day average, LightGBM or Perfect hindsight |
| `gbp_per_year` | GBP per MW per year | Mean daily profit times 365 |

### `forecast_value.csv`: one row per pair of strategies, test period

| Column | Unit | Meaning |
|---|---|---|
| `comparison` | | "A minus B" |
| `gbp_per_mw_year` | GBP per MW per year | Mean daily difference times 365 |
| `low_95`, `high_95` | GBP per MW per year | 95% range from resampling whole weeks 5,000 times |
| `reliable` | | `yes` if the range excludes zero, otherwise `no` |

### `forecast_accuracy.csv`: one row per month and forecast

| Column | Unit | Meaning |
|---|---|---|
| `month` | | First day of the month |
| `mae` | GBP/MWh | Mean absolute error |
| `inside_range` | 0 to 1 | Share of prices from `low` to `high`. LightGBM rows only |
| `strategy` | | Copy last week, 28-day average, Linear model or LightGBM |

### `summary.json`

| Key | Content |
|---|---|
| `data_to`, `test_from`, `test_days` | Period covered |
| `battery`, `charge_from`, `discharge_from` | Battery settings and fixed-rule start times (UK clock) |
| `results_test` | Per strategy: yearly value, share of ceiling, losing days, idle days, worst day, cycles, concentration |
| `forecast_value` | Same content as the CSV |
| `threshold_gbp` and `threshold_test_*` | Waiting rule chosen on 2023, and its test result |
| `perfect_waiting_gbp_per_year` | Most that could be gained by skipping every losing day |
| `expected_vs_actual_share` | Actual profit divided by expected profit, LightGBM, traded test days |
| `mae_test`, `coverage_test` | Test-period error and range coverage |

## 5. Robustness tables: `outputs/analysis/`

Written by notebook 08, all calculated after delivery. Test period unless stated.
Money is GBP per MW per year, except in `robust_worst_days.csv` and `robust_extreme_days.csv`.

Shared columns: `days` is the number of days in the row. `gain`, `low`, `high` and `reliable` are the yearly difference,
its 95% range, and `yes` if that range excludes zero. In the first three files they describe LightGBM minus the `rival`, or the
pair named in `comparison`.

| File | One row per | Other columns |
|---|---|---|
| `robust_clock_rule.csv` | Period and comparison | `period`: 2023 (development), all test days, or one test year. `comparison`: "A minus B" |
| `robust_advantage.csv` | Slice of days and rival | `group`: All, Year, Season, Weekday or Regime. `slice`: the member. `rival` |
| `robust_top_days.csv` | Set of days and rival | `days_kept`: which extreme days were removed. `rival` |
| `robust_slices.csv` | Slice of days | `group`, `slice`, one yearly value per strategy, and four shares from 0 to 1: `share_of_ceiling`, `share_of_days`, `share_of_lightgbm_profit`, `days_losing_money` |
| `robust_worst_days.csv` | Each of LightGBM's ten worst days | See below |
| `robust_extreme_prices.csv` | Situation and forecast | `situation`: all, ordinary, spike or negative. `half_hours`: count. `mean_abs_error`, `bias` (forecast minus actual): GBP/MWh. `inside_80pct_range`: 0 to 1, LightGBM only |
| `robust_extreme_warnings.csv` | Event and forecast | `event`: negative price or spike. `happened`, `forecast_said_so`: half hours. `caught`, `right_when_said`: 0 to 1 |
| `robust_extreme_days.csv` | Kind of day (`kind`) | GBP **per day** for LightGBM, 28-day average and perfect hindsight; `share of ceiling` and `share of LightGBM profit`, 0 to 1 |

`robust_worst_days.csv`: `date`, `weekday`; GBP for the day in `expected`, `actual`, `28-day average`, `perfect`,
`charging error` and `selling error` (`expected` plus the two errors gives `actual`); GBP/MWh in `buy forecast`, `buy actual`,
`sell forecast`, `sell actual` and `highest price`; `dearest half hour` (UK clock); `main cause`.

Terms: a *spike* is a price above the 99th percentile of 2023. *Regime* is calm, normal or volatile, from the average price
spread of the 28 days ending at D-2, with limits set on 2023. *Relearned clock rule* picks its hours again every day
from the 365 days ending at D-2. *28-day average* plans on the mean price at each clock time over the 28 days ending at D-2.

## 6. Forward test: `forward_log/`

Written by `scripts/daily_forward_test.py`. Unlike the tables above, this is recorded live.

### `forward_log.csv`: one row per delivery day

| Column | Unit | Meaning | Filled in |
|---|---|---|---|
| `delivery_date` | | Day D | At the decision |
| `generated_at_utc` | UTC | Real clock time of writing | At the decision |
| `status` | | `pre_auction` if written before 09:50 UK time on D-1, otherwise `after_auction` | At the decision |
| `model_version` | | Training end date, target type and fingerprint of the model files | At the decision |
| `expected_gbp` | GBP | Expected profit | At the decision |
| `realised_gbp` | GBP | Profit of the logged schedule at actual prices | After D |
| `last_week_gbp`, `avg28_gbp`, `fixed_rule_gbp` | GBP | Profit of the three simple schedules saved on the same morning (copy last week, 28-day average price, fixed clock rule). `avg28_gbp` is empty for days logged before it was added | After D |
| `perfect_gbp` | GBP | Perfect hindsight | After D |
| `scored_at_utc` | UTC | When the results were filled in | After D |

A day with any missing price is never scored, so its result columns stay empty.

### `schedules/YYYY-MM-DD.csv`: one row per half hour, all written at the decision

| Column | Unit | Meaning |
|---|---|---|
| `period`, `local_time` | | Keys. The delivery day is the file name |
| `forecast`, `low`, `high` | GBP/MWh | LightGBM forecast and adjusted range |
| `charge_mw`, `discharge_mw` | MW | The logged decision |
| `last_week_charge_mw`, `last_week_discharge_mw` | MW | Copy last week |
| `avg28_charge_mw`, `avg28_discharge_mw` | MW | Plan on the 28-day average price |
| `fixed_rule_charge_mw`, `fixed_rule_discharge_mw` | MW | Fixed clock rule |

## 7. Question feature: `evaluation/`

`questions.json` holds the test questions with their reference SQL (`id`, `level`, `question`, `gold_sql`, `ordered`).
`gold_sql` is null when the right reply is "cannot answer". `answers.jsonl` keeps the raw model replies.

`results.csv` is written by notebook 06, one row per question and condition:

| Column | Meaning |
|---|---|
| `condition` | `schema only` or `schema + definitions`: what the model was shown |
| `id`, `level`, `question` | From `questions.json` |
| `correct` | True if the result matched the reference, or if an unanswerable question was refused |
| `outcome` | `answered`, `refused` or `error` |
| `problem` | Why it was wrong. Empty if correct |
| `sql`, `refusal` | The model's query, or its reason for refusing |
| `seconds` | Time the model took |

Contains BMRS data (c) Elexon Limited copyright and database right 2026.
