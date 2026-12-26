# Architecture

Two paths share the same Python code in `src/bidorwait/`:

- the **backtest** replays every past day from files saved on disk;
- the **forward test** makes one new decision a day from live data, before the result exists.

Every column is described in [data-dictionary.md](data-dictionary.md).

## Data flow

```mermaid
flowchart TD
    ELEXON["Elexon API<br/>prices, demand and wind forecasts"]
    GOV["GOV.UK<br/>bank holidays"]

    subgraph BACKTEST["Backtest: run by hand"]
        NB1["01 collect"] --> RAW[("data/raw")]
        RAW --> NB2["02 clean<br/>keep only what could be read by 09:15"]
        NB2 --> TABLE[("model_table.parquet")]
        TABLE --> NB4["04 forecast<br/>refit every month"]
        NB4 --> PRED[("predictions.parquet")]
        PRED --> NB5["05 battery decisions"]
        TABLE --> NB5
        NB5 --> OUT[("outputs/tables")]
    end

    subgraph FORWARD["Forward test: every morning"]
        TRAIN["train_live_model.py<br/>run by hand"] --> MODELS[("models")]
        MODELS --> DAILY["daily_forward_test.py"]
        DAILY --> LOG[("forward_log")]
    end

    subgraph READERS["What people look at"]
        PBI["Power BI"]
        WEB["Web dashboard"]
        ASK["06 ask the data<br/>local language model and DuckDB"]
    end

    ELEXON --> NB1
    GOV --> NB1
    ELEXON --> DAILY
    TABLE --> TRAIN
    NB4 -->|"model_choice.txt"| TRAIN
    OUT --> PBI
    OUT --> WEB
    OUT --> ASK
    LOG --> PBI
    LOG --> WEB
    LOG --> ASK
```

Notebooks 03 (explore) and 04b (experiments) read the model table and feed nothing downstream. Notebook 07 rebuilds the
model table from `data/raw` with the queries in `sql/`, as an independent check. Notebooks 08 (robustness) and 09 (bid or
wait) read the predictions and write `outputs/analysis`. Charts are saved to `outputs/figures`.

## The parts

| Part | Where | What it does |
|---|---|---|
| Fixed choices | `config.py` | Folders, study dates, 09:15 decision time, 09:50 auction close |
| UK time | `clock.py` | Cut-off in UTC, and days of 46, 48 or 50 half hours |
| Download | `elexon.py` | Three Elexon datasets, with retries. No key needed |
| Features | `features.py` | `as_of` drops forecasts stamped less than 10 minutes before the decision; `build_features` makes the 22 inputs |
| Forecast | `model.py` | LightGBM, monthly refits, adjusted price range |
| Decision | `battery.py` | Best schedule for a set of prices; profit at actual prices |
| Forward test | `live.py` | Trains, decides, logs and scores, reusing the modules above |
| Questions | `ask.py` | Prompt, SQL checks, DuckDB and scoring |

**Power BI** (`powerbi/BidOrWait.pbip`) reads seven CSV files: six from `outputs/tables` and the forward log. The data is
imported, so it changes only on **Refresh**.

**The web dashboard** (`app/`) reads the same files with pandas and draws the same five pages with Streamlit. It uses
none of the modelling code, so a free host installs only the few packages in `app/requirements.txt`.

**The question feature** loads the same seven files into DuckDB in memory, then switches off file and network access.
A language model on the same computer (qwen3:4b through Ollama) sees the table descriptions and the question, not the
data. It writes one query. Code checks that the query only reads known tables, and DuckDB calculates the answer.
This build of the model reasons out loud even when told not to, so Ollama holds its reply to a fixed shape: it must
start with the query or with a refusal. That takes seconds instead of minutes, and leaves it no room to think first.

## One decision day

Delivery day **D**; all times are UK clock time. The decision uses only what is above the 09:15 line.

| When | What happens | Used for D? |
|---|---|---|
| End of D-2 | The last full day of prices is known | Yes: prices from D-7, D-2 and the week D-8 to D-2 |
| D-1, 06:30 in summer, 07:30 in winter | Newest wind forecast before the cut-off | Yes |
| D-1, 08:00 | The last price used covers 07:30 to 08:00 | Yes: average of the early morning |
| D-1, 08:45 | Newest demand forecast on a typical day | Yes. Later ones too, if stamped by 09:05 |
| **D-1, 09:15** | **Decision: forecast 46, 48 or 50 prices, choose the schedule** | |
| D-1, 09:30 in summer | Next wind forecast appears | No, too late |
| D-1, 09:50 | Day-ahead auction closes. Later log entries are marked `after_auction` | |
| D, 00:00 | Delivery starts. From here a decision is refused | |
| D, 00:00 to 24:00 | Battery follows the plan, empty at the start and at the end. Prices appear half hour by half hour | |
| After D | Profit is calculated at actual prices, if none is missing | |

Prices on D-1 from 08:00 onwards are never used, even those already visible at 09:15.

Two limits of this timeline:

- A publication **stamp** is not the moment of arrival: in one morning of live checks, data arrived between about 50
  seconds and two and a half minutes after its stamp. So only forecasts stamped by 09:05 are used (see the
  [leakage audit](audits/look-ahead.md)).
- The battery settles at an index price, half hour by half hour. This is a day-ahead *decision*, not a replay of the auction.

## The forward test each morning

`.github/workflows/daily-forward-test.yml` runs on GitHub's computers at 07:37, 08:37 and 09:33 UTC. Three starts cover
summer time, winter time and late starts. Each run does the following:

1. If it is early, wait up to 60 minutes for 09:15 UK time.
2. Stop deciding if tomorrow is already logged. Check that the model was trained on days up to D-2 at the latest.
3. Download recent prices and forecasts, build the features, forecast, and choose the schedule.
4. Write the schedule and one log row, stamped with the real time. An existing decision is never changed, and a missed day
   is never filled in.
5. Score earlier days whose prices are complete, even if step 2 or 3 stopped.
6. Commit `forward_log/`.

It needs only the code, `models/` and the public API, not `data/`.

**Differences from the backtest**

| | Backtest | Forward test |
|---|---|---|
| Model | Refitted every month | Stays the same until `train_live_model.py` is run again |
| Price range | Adjusted daily, from the 60 days ending at D-2 | One fixed adjustment, from the last 60 training days |
| Missing demand or wind | Day left out | No decision that day |

## Run order

1. Notebooks 01, 02, 04 and 05, in that order. 03, 04b and 07 can run any time after 02.
2. Refresh Power BI, and run notebooks 06, 08 and 09.
3. `python scripts/train_live_model.py` when the live model should be renewed.

`scripts/run_all.ps1` does all of this.

`data/raw` and `data/processed` are not published, so a fresh copy starts at notebook 01.

Contains BMRS data (c) Elexon Limited copyright and database right 2026.
