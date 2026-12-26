"""The daily forward test: decide for tomorrow, write it down, score it later.

A decision is only ever written once, before delivery starts. The timestamp is the
real clock at the moment of writing.
"""
import csv
import datetime as dt
import hashlib
import io
import json
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

from .battery import Battery, fixed_rule, optimise, value
from .clock import LONDON, UTC, cutoff_utc, day_grid, local_to_utc
from .config import AUCTION_CLOSE
from .elexon import ElexonClient
from .features import FEATURES, as_of, build_features, clean_prices, to_half_hourly
from .model import PARAMS, ROUNDS, band_adjustment, fit, predict

LOG_COLUMNS = ["delivery_date", "generated_at_utc", "status", "model_version", "expected_gbp", "realised_gbp",
               "last_week_gbp", "avg28_gbp",
               "fixed_rule_gbp", "perfect_gbp", "scored_at_utc"]
MODEL_NAMES = {"point": ("mae", None), "q10": ("quantile", 0.1), "q90": ("quantile", 0.9)}
PRICE_DAYS = 35          # days of price history needed (the 28-day benchmark), with room to spare
CALIBRATION_DAYS = 60
COVERAGE = 0.8


class Refused(Exception):
    """The rules of the test do not allow a decision now."""


def utc_text(moment: dt.datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------- training

def fixed_rule_hours(table: pd.DataFrame) -> tuple[str, str]:
    """Cheapest charging and dearest discharging start times, from 2022 averages."""
    profile = table[pd.to_datetime(table["date"]).dt.year == 2022].groupby("local_time")["price"].mean()
    charge_from = profile.rolling(5).mean().shift(-4).idxmin()
    charged_by = profile.index.get_loc(charge_from) + 5      # a full charge takes five half hours
    discharge_from = profile.iloc[charged_by:].rolling(4).mean().shift(-3).idxmax()
    return charge_from, discharge_from


def range_adjustment(table: pd.DataFrame, relative: bool) -> float:
    """How much to widen the q10-q90 range, measured on the last 60 days.

    The two models used here are trained without those days, so the misses are honest.
    """
    first = table["date"].max() - dt.timedelta(days=CALIBRATION_DAYS - 1)
    earlier, recent = table[table["date"] < first - dt.timedelta(days=1)], table[table["date"] >= first]
    low, high = (predict(fit(earlier, "quantile", q, relative), recent, relative) for q in (0.1, 0.9))
    price = recent["price"].to_numpy(dtype=float)
    return band_adjustment(np.maximum(low - price, price - high), COVERAGE)


def train(table: pd.DataFrame, holidays: list[str], folder: Path, relative: bool = True) -> dict:
    """Fit the three live models and save them with everything the daily script needs."""
    boosters = {name: fit(table, objective, alpha, relative) for name, (objective, alpha) in MODEL_NAMES.items()}
    texts = {name: booster.model_to_string() for name, booster in boosters.items()}
    fingerprint = hashlib.sha256("".join(texts.values()).encode()).hexdigest()[:8]
    charge_from, discharge_from = fixed_rule_hours(table)
    end = table["date"].max()
    meta = {
        "version": f"{end}-{'relative' if relative else 'raw'}-{fingerprint}",
        "trained_at_utc": utc_text(dt.datetime.now(UTC)),
        "training_start": str(table["date"].min()), "training_end": str(end),
        "training_rows": int(table["price"].notna().sum()),
        "relative": relative, "features": FEATURES, "params": PARAMS, "rounds": ROUNDS,
        "range_shift_gbp": range_adjustment(table, relative),
        "range_note": f"q10-q90 adjusted to {COVERAGE:.0%} coverage on the last {CALIBRATION_DAYS} training days, "
                      "using models trained without them",
        "fixed_rule": {"charge_from": charge_from, "discharge_from": discharge_from, "learned_from": "2022"},
        "lightgbm": lgb.__version__,
        "bank_holidays": sorted(holidays),
        "attribution": "Contains BMRS data (c) Elexon Limited copyright and database right 2026",
    }
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in texts.items():
        (folder / f"{name}.txt").write_text(text, encoding="utf-8", newline="\n")
    (folder / "metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8", newline="\n")
    return meta


def load_models(folder: Path) -> tuple[dict, dict]:
    meta = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
    if meta["features"] != FEATURES:
        raise RuntimeError("The saved models use other features than the code: run scripts/train_live_model.py")
    # Read as text so that line endings changed by git cannot break the file.
    boosters = {name: lgb.Booster(model_str=(folder / f"{name}.txt").read_text(encoding="utf-8"))
                for name in MODEL_NAMES}
    return boosters, meta


# ---------------------------------------------------------------- rules

def tomorrow(now: dt.datetime) -> dt.date:
    return now.astimezone(LONDON).date() + dt.timedelta(days=1)


def check_time(day: dt.date, now: dt.datetime) -> None:
    """A decision needs all allowed information (09:15) and must precede delivery."""
    if now < cutoff_utc(day):
        raise Refused(f"too early for {day}: wait until {utc_text(cutoff_utc(day))}")
    if now >= local_to_utc(day, dt.time()):
        raise Refused(f"{day} has already started; past days are never filled in")


def auction_status(day: dt.date, now: dt.datetime) -> str:
    return "pre_auction" if now < cutoff_utc(day, AUCTION_CLOSE) else "after_auction"


# ---------------------------------------------------------------- deciding

def features_for(day: dt.date, client: ElexonClient, holidays: set) -> pd.DataFrame:
    """Download and build the inputs for one delivery day, as known at 09:15 the day before."""
    cutoff, before = cutoff_utc(day), day - dt.timedelta(days=1)
    raw = client.market_price(local_to_utc(day - dt.timedelta(days=PRICE_DAYS), dt.time()), cutoff)
    if raw.empty:
        raise RuntimeError("No prices received")
    raw = raw[raw["start_utc"] < pd.Timestamp(local_to_utc(before, dt.time(8)))]
    demand = client.demand_publications(local_to_utc(before, dt.time(4)), cutoff)
    wind = client.wind_publications(local_to_utc(before - dt.timedelta(days=3), dt.time()), cutoff)
    if demand.empty or wind.empty:
        raise RuntimeError("No demand or wind forecast received")
    table = build_features(day_grid(day, day), clean_prices(raw), as_of(demand, "demand_mw"),
                           to_half_hourly(as_of(wind, "wind_mw")), holidays)
    needed = ["demand_mw", "wind_mw", "d2_mean", "week_mean"]
    missing = table[needed].isna().sum()
    if missing.any():
        raise RuntimeError(f"Inputs missing for {day}: {missing[missing > 0].to_dict()}")
    return table


def make_schedule(table: pd.DataFrame, boosters: dict, meta: dict, battery: Battery) -> tuple[pd.DataFrame, float]:
    """Forecast, then choose the battery schedule. Also plans the three simple strategies."""
    forecast, q10, q90 = (predict(boosters[name], table, meta["relative"]) for name in MODEL_NAMES)
    q10, q90 = q10 - meta["range_shift_gbp"], q90 + meta["range_shift_gbp"]
    plan = table[["period", "local_time"]].assign(
        forecast=forecast.round(4), low=np.minimum(q10, q90).round(4), high=np.maximum(q10, q90).round(4))
    plan["charge_mw"], plan["discharge_mw"] = optimise(plan["forecast"], battery)

    last_week = table["price_d7"].fillna(table["price_d2"]).fillna(table["week_mean"])
    plan["last_week_charge_mw"], plan["last_week_discharge_mw"] = optimise(last_week, battery)
    average = table["price_avg28"].fillna(last_week)         # the benchmark the model has to beat
    plan["avg28_charge_mw"], plan["avg28_discharge_mw"] = optimise(average, battery)
    rule = meta["fixed_rule"]
    charge, discharge = fixed_rule(table["local_time"], battery, rule["charge_from"], rule["discharge_from"])
    plan["fixed_rule_charge_mw"], plan["fixed_rule_discharge_mw"] = charge.round(6), discharge.round(6)
    powers = [column for column in plan if column.endswith("_mw")]
    plan[powers] = plan[powers] + 0.0        # turns the solver's -0.0 into 0.0
    return plan, value(plan["charge_mw"], plan["discharge_mw"], plan["forecast"], battery)


# ---------------------------------------------------------------- the log

def read_log(folder: Path) -> list[dict]:
    path = folder / "forward_log.csv"
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_log(folder: Path, rows: list[dict]) -> None:
    text = io.StringIO()
    writer = csv.DictWriter(text, LOG_COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    temporary = folder / "forward_log.csv.tmp"
    temporary.write_text(text.getvalue(), encoding="utf-8", newline="\n")
    temporary.replace(folder / "forward_log.csv")


def check_not_logged(folder: Path, day: dt.date) -> None:
    if any(row["delivery_date"] == str(day) for row in read_log(folder)):
        raise Refused(f"{day} is already logged; a decision is never changed")
    if (folder / "schedules" / f"{day}.csv").exists():
        raise RuntimeError(f"A schedule for {day} exists without a log row: check it by hand")


def record(folder: Path, day: dt.date, plan: pd.DataFrame, expected: float, version: str, now=None) -> dict:
    """Write the schedule and its log row, stamped with the current time."""
    check_not_logged(folder, day)
    now = now or dt.datetime.now(UTC)
    check_time(day, now)
    (folder / "schedules").mkdir(parents=True, exist_ok=True)
    plan.to_csv(folder / "schedules" / f"{day}.csv", index=False, mode="x", lineterminator="\n")
    row = dict.fromkeys(LOG_COLUMNS, "") | {
        "delivery_date": str(day), "generated_at_utc": utc_text(now), "status": auction_status(day, now),
        "model_version": version, "expected_gbp": f"{expected:.2f}"}
    write_log(folder, read_log(folder) + [row])
    return row


def score(folder: Path, client: ElexonClient, battery: Battery, now=None) -> list[str]:
    """Fill in the results of logged days whose prices are all published. Returns the days scored."""
    now = now or dt.datetime.now(UTC)
    rows, scored = read_log(folder), []
    for row in rows:
        day = dt.date.fromisoformat(row["delivery_date"])
        start, end = local_to_utc(day, dt.time()), local_to_utc(day + dt.timedelta(days=1), dt.time())
        if row["scored_at_utc"] or now < end:
            continue
        raw = client.market_price(start, end)
        if raw.empty:
            continue
        actual = day_grid(day, day).merge(clean_prices(raw)[["start_utc", "price"]], on="start_utc", how="left")["price"]
        if actual.isna().any():       # not all published, or a half hour without trades: no invented prices
            print(f"{day}: {int(actual.isna().sum())} prices missing, not scored")
            continue
        plan = pd.read_csv(folder / "schedules" / f"{day}.csv")
        for column, prefix in (("realised_gbp", ""), ("last_week_gbp", "last_week_"), ("avg28_gbp", "avg28_"),
                               ("fixed_rule_gbp", "fixed_rule_")):
            if f"{prefix}charge_mw" not in plan:       # schedules saved before this comparison was added
                continue
            earned = value(plan[f"{prefix}charge_mw"], plan[f"{prefix}discharge_mw"], actual, battery)
            row[column] = f"{earned:.2f}"
        row["perfect_gbp"] = f"{value(*optimise(actual, battery), actual, battery):.2f}"
        row["scored_at_utc"] = utc_text(now)
        scored.append(str(day))
    if scored:
        write_log(folder, rows)
    return scored
