# BidOrWait

**What is a better price forecast worth to a battery?**

A simulated 1 MW / 2 MWh battery on the Great Britain power market buys when electricity is cheap and sells when it is
dear. Every morning at **09:15** it has to plan the next day using only what is already known. This project measures, in
pounds, how much a machine-learning forecast adds over simple rules, and whether the battery should ever sit a day out.

`Python` · `pandas` · `LightGBM` · `SciPy (HiGHS)` · `DuckDB SQL` · `Power BI` · `Streamlit` · `GitHub Actions` · `Ollama`

**[Open the live dashboard](https://bidorwait-dashboard.streamlit.app)** (free hosting: if it is asleep, give it a moment to wake)

![Summary page of the Power BI dashboard](docs/images/dashboard-summary.png)

[Results](#results) · [How it works](#how-it-works) · [Dashboard](#dashboard) ·
[Why trust it](#why-the-numbers-can-be-trusted) · [Run it](#run-it-yourself) · [Layout](#repository-layout) ·
[Documentation](#documentation) · [Limits](#what-this-is-not)

## Results

Test period: 1 January 2024 to 23 December 2026, 1,079 days. Pounds per MW of battery per year.

| How the day is planned | £ per MW per year | Share of perfect hindsight | Days that lost money |
|---|---:|---:|---:|
| Fixed clock rule (hours learned from 2022) | 13,664 | 40% | 31% |
| Copy last week's prices | 16,484 | 49% | 26% |
| Linear model | 23,511 | 69% | 14% |
| **28-day average price** (no model) | **23,639** | **70%** | 13% |
| **LightGBM forecast** | **24,881** | **73%** | 13% |
| Perfect hindsight (cannot be done) | 33,962 | 100% | 0% |

* **A plain 28-day average gets most of the way.** The model beats it by **£1,242 a year** (95% range £340 to £2,151).
  Against "copy last week", a weaker rule that projects like this often use, the gain looks seven times larger (£8,396).
* **The forecast is clearly more accurate.** It missed prices by £17.54 per MWh, 22% less than the 28-day average, and
  had the lower error in 33 of 36 months.
* **Its lead in money is not steady.** By year it was £2,287 (2024), £528 (2025) and £891 (2026); the last two, taken
  alone, could be luck. In the most volatile periods the model was behind the average.
* **Waiting does not earn more.** The optimiser already stays idle when the price gap would not cover losses and wear.
  Of 28 more careful settings none beat trading every day on 2023, and even perfect knowledge of the losing days would
  add only £664 a year. Losing days (13%) cost 2.7% of net profit.
* **A linear model is no better than the 28-day average** (£127 a year worse, range from £1,234 worse to £914 better).

The full argument is in the [recommendation](docs/recommendation.md).

![Money earned over time by each way of planning](outputs/figures/cumulative_value.png)

<details>
<summary><b>Where the model's lead holds, and where it does not</b></summary>

![Gain of the model over three simpler rules by year, season, weekday and market conditions](outputs/figures/robust_advantage.png)

Grey means the difference could be luck. Details are in [notebook 8](notebooks/08_robustness.ipynb).

</details>

## How it works

```mermaid
flowchart LR
    A["<b>Collect</b><br/>prices, demand and<br/>wind forecasts"] --> B["<b>Clean</b><br/>keep only what was<br/>known at 09:15"]
    B --> C["<b>Forecast</b><br/>half-hour prices<br/>and an 80% range"]
    C --> D["<b>Decide</b><br/>when to charge<br/>and discharge"]
    D --> E["<b>Score</b><br/>at the prices that<br/>really happened"]
    E --> F["<b>Show</b><br/>dashboard and<br/>reports"]
```

1. **Collect** almost five years of half-hour prices and day-ahead forecasts from the free Elexon API.
2. **Clean** them into 22 inputs per half hour, each limited to what existed at the decision time.
3. **Forecast** with LightGBM, refitted every month and always tested on days it has not seen.
4. **Decide** with a linear program that finds the most profitable schedule the battery can physically follow.
5. **Score** that schedule at the actual prices, against simpler rules on the same days.

A daily script uses the same code to make one real decision before the auction closes, and logs it. The
[architecture](docs/architecture.md) shows the timeline of one day.

One week of forecasts against what happened:

![One week of forecasts against actual prices, with the 80% range](outputs/figures/forecast_week.png)

## Dashboard

A Power BI report in [`powerbi/`](powerbi/README.md) with five pages: summary (shown at the top), forecast quality, one
battery day, assumptions, and the live test. The same five pages are [online as a web app](https://bidorwait-dashboard.streamlit.app),
built with Streamlit; its code is in [`app/`](app/README.md).

**Forecast quality:** the error each month, and whether the 80% range held 80% of prices.

![Forecast quality page of the dashboard](docs/images/dashboard-forecast.png)

**One battery day:** the plan against what happened. This is the latest day in the data, and a bad one. The real price
in the charging hours was far above the forecast, so the battery bought dear and lost £35. With hindsight, the best
choice that day was not to trade.

![One battery day page of the dashboard](docs/images/dashboard-battery-day.png)

## Why the numbers can be trusted

* **Nothing from the future.** A forecast counts only if it was published at least 10 minutes before the decision.
  Prices are used up to two days back, plus the early hours of the day before. Tests replace everything later with
  nonsense and check that no input changes.
* **Choices were made on 2023 only.** 2024 onwards is used once, to report.
* **Same days for every strategy**, and ranges from resampling whole weeks.
* **The optimiser is checked** against a second solver written a different way ([audit](docs/audits/battery-optimiser.md)).
* **A second look for leaks** and unfair comparisons is written up with its findings ([audit](docs/audits/look-ahead.md)).
* **The model table was rebuilt in SQL** straight from the raw files and compared value by value
  ([notebook 7](notebooks/07_sql_checks.ipynb)).
* **A live test has started:** decisions are written down before the auction and scored later. A missed day is never
  filled in. See [`forward_log`](forward_log/forward_log.csv) or the [live test page](https://bidorwait-dashboard.streamlit.app/live).

## Asking in plain English

A small language model on the laptop (qwen3:4b) turns a question into SQL, code checks that the SQL only reads, and
DuckDB calculates the answer. **It is not accurate enough to trust**, and the test shows how far off it is.

| 40 test questions | Table descriptions only | Plus metric definitions |
|---|---:|---:|
| Correct | 19 | 16 |
| Results shown that were wrong | 4 of 15 | 5 of 13 |

Refusing every question would score 8. Both settings refused all 8 questions the data cannot answer, but also refused
some it can. Adding definitions made no reliable difference (it fixed 1 question and broke 4). Use it to draft a query
that someone then checks ([notebook 6](notebooks/06_ask_the_data.ipynb)).

## Run it yourself

**You need** Python 3.12 and an internet connection for the first download. No account or API key is needed. The
commands are for Windows PowerShell, run from the project folder. Power BI Desktop (for the dashboard) and
[Ollama](https://ollama.com) with `qwen3:4b` (for notebook 6) are optional.

Create the environment and install the packages:

```powershell
python -m venv .venv
```

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
```

Rebuild everything from the public data. The first run downloads almost five years of it. Leave out `-SkipQuestions`
if Ollama is running.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\run_all.ps1 -SkipQuestions
```

Run only the tests:

```powershell
.venv\Scripts\python.exe -m pytest
```

Make tomorrow's decision (works after 09:15 UK time):

```powershell
.venv\Scripts\python.exe scripts\daily_forward_test.py
```

Open the dashboard in your browser (more in [`app/README.md`](app/README.md)):

```powershell
.venv\Scripts\python.exe -m pip install -r app\requirements.txt
```

```powershell
.venv\Scripts\python.exe -m streamlit run app\dashboard.py --server.address localhost
```

On GitHub, [a scheduled workflow](.github/workflows/daily-forward-test.yml) makes that decision every morning. To open
the Power BI dashboard, see [`powerbi/README.md`](powerbi/README.md).

## Repository layout

```text
BidOrWait/
├── src/bidorwait/       Reusable code: download, features, model, optimiser, live test, questions
├── notebooks/           The analysis in order, 01 to 09, saved with their outputs
├── sql/                 DuckDB checks and an independent rebuild of the model table
├── scripts/             Run everything, daily decision, publish check, dashboard setup
├── tests/               No look-ahead, optimiser, clock changes, question safety, dashboard figures
├── powerbi/             Power BI project with five pages
├── app/                 The same five pages as a web app (Streamlit)
├── models/              Saved model used by the daily decision
├── forward_log/         Decisions written down before each auction
├── evaluation/          40 test questions and the language model's answers
├── outputs/             Result tables and figures
├── docs/                Architecture, data, audits and findings
├── .streamlit/          Theme of the web app
└── .github/workflows/   The daily run
```

The downloaded data (`data/`) is not stored in the repository; notebook 1 fetches it.

| | Notebook | Question it answers |
|---|---|---|
| 1 | [Collect data](notebooks/01_collect_data.ipynb) | Where do prices and forecasts come from? |
| 2 | [Clean data](notebooks/02_clean_data.ipynb) | What is missing or odd, and what was known at 09:15? |
| 3 | [Explore](notebooks/03_explore.ipynb) | Where is the money, and how predictable is it? |
| 4 | [Forecast](notebooks/04_forecast.ipynb) | How good is the price forecast, and is its range honest? |
| 4b | [Model experiments](notebooks/04b_model_experiments.ipynb) | Can the forecast be improved? (2023 only) |
| 5 | [Battery decisions](notebooks/05_battery_decisions.ipynb) | What is each way of planning worth? |
| 6 | [Ask the data](notebooks/06_ask_the_data.ipynb) | Can a small local language model answer questions safely? |
| 7 | [SQL checks](notebooks/07_sql_checks.ipynb) | Does a separate SQL rebuild give the same inputs? |
| 8 | [Robustness](notebooks/08_robustness.ipynb) | When does the method fail? |
| 9 | [Bid or wait](notebooks/09_bid_or_wait.ipynb) | Can losing days be spotted the morning before? |

## Documentation

[Recommendation](docs/recommendation.md) · [Architecture](docs/architecture.md) ·
[Data dictionary](docs/data-dictionary.md) · [Data quality](docs/data-quality.md) ·
[Source checks](docs/data-source-check.md) · [Context and sources](docs/context-and-sources.md) ·
[Model experiments](docs/model-experiments.md) · [Look-ahead audit](docs/audits/look-ahead.md) ·
[Optimiser audit](docs/audits/battery-optimiser.md)

## What this is not

* **Not a battery's income.** Only one day-ahead trade per day is simulated. Real GB batteries earned roughly £50k per
  MW in 2024 and £70k in 2025 across all markets ([context](docs/context-and-sources.md)).
* **Not auction prices.** The free Elexon market index stands in for the day-ahead auction price. The two are close but
  not the same, so a real bid would earn a different amount, possibly less.
* **Simple battery.** 85% round trip, £5 wear per MWh delivered, at most one full cycle a day, empty at midnight.
* **One market, one country, three test years.** Income moved more from year to year than between good methods.

## Data

Contains BMRS data © Elexon Limited copyright and database right 2026. Sources are listed in
[context and sources](docs/context-and-sources.md).
