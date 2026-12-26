"""Point-in-time features: only what was known before the decision time.

For delivery day D the decision is taken at 09:15 UK time on D-1. Therefore:
  * forecasts must have been published before that moment (`as_of`);
  * prices can be used up to D-2 in full, plus the early morning of D-1.
"""
import datetime as dt

import numpy as np
import pandas as pd

from .clock import LONDON, cutoff_utc, delivery_date
from .config import ARRIVAL_MARGIN, DECISION_TIME

PRICE_HISTORY = ["price_d2", "price_d7", "d1_morning_mean", "d2_mean", "d2_min", "d2_max", "week_mean"]

FEATURES = [
    "demand_mw", "wind_mw", "net_mw", "net_day_mean", "net_day_min", "net_day_max", "net_vs_day", "net_rank",
    "hour", "weekday", "month", "doy_sin", "doy_cos", "is_weekend", "is_holiday",
] + PRICE_HISTORY


def clean_prices(raw: pd.DataFrame) -> pd.DataFrame:
    """One row per half hour; a half hour with no traded volume has no real price."""
    prices = raw.drop_duplicates("start_utc", keep="last").sort_values("start_utc").reset_index(drop=True)
    prices["price"] = prices["price"].astype(float).where(prices["volume"].astype(float) > 0)
    prices["local_time"] = prices["start_utc"].dt.tz_convert(LONDON).dt.strftime("%H:%M")
    return prices


def as_of(publications: pd.DataFrame, value: str, at: dt.time = DECISION_TIME) -> pd.DataFrame:
    """For each target time keep the newest forecast that could be read by its cut-off.

    The publication stamp is not the moment of arrival, so a forecast counts only if it
    is stamped at least `ARRIVAL_MARGIN` before the decision.
    """
    frame = publications.copy()
    if value == "demand_mw":
        frame = frame[frame[value] > 0]          # the feed has published zeros by mistake
    frame["date"] = delivery_date(frame["start_utc"])
    cutoffs = {day: cutoff_utc(day, at) for day in frame["date"].unique()}
    frame["cutoff"] = pd.to_datetime(frame["date"].map(cutoffs), utc=True).dt.as_unit("us")
    frame = frame[frame["publish_time"] <= frame["cutoff"] - ARRIVAL_MARGIN]
    frame = frame.sort_values("publish_time").drop_duplicates("start_utc", keep="last")
    return frame[["start_utc", "date", value, "publish_time", "cutoff"]].sort_values("start_utc").reset_index(drop=True)


def to_half_hourly(hourly: pd.DataFrame) -> pd.DataFrame:
    """The wind forecast is hourly: use each value for both half hours."""
    second = hourly.assign(start_utc=hourly["start_utc"] + pd.Timedelta("30min"))
    both = pd.concat([hourly, second], ignore_index=True)
    return both.sort_values("start_utc").drop_duplicates("start_utc", keep="first").reset_index(drop=True)


def price_matrix(prices: pd.DataFrame, last_day: dt.date) -> pd.DataFrame:
    """Rows are delivery days (no gaps), columns are UK clock times."""
    matrix = prices.pivot_table(index="date", columns="local_time", values="price", aggfunc="mean", dropna=False)
    days = [d.date() for d in pd.date_range(matrix.index.min(), last_day)]
    return matrix.reindex(days)


def price_features(matrix: pd.DataFrame) -> pd.DataFrame:
    morning = matrix[[t for t in matrix.columns if t < "08:00"]].mean(axis=1)
    daily_mean = matrix.mean(axis=1)
    daily = pd.DataFrame({
        "d1_morning_mean": morning.shift(1),
        "d2_mean": daily_mean.shift(2),
        "d2_min": matrix.min(axis=1).shift(2),
        "d2_max": matrix.max(axis=1).shift(2),
        "week_mean": daily_mean.rolling(7, min_periods=4).mean().shift(2),
    }).rename_axis("date").reset_index()

    # price_avg28 is not a model input. It is the benchmark the model has to beat: the average
    # price at the same clock time over the 28 days up to D-2.
    by_time = {"price_d2": matrix.shift(2), "price_d7": matrix.shift(7),
               "price_avg28": matrix.rolling(28, min_periods=14).mean().shift(2)}
    result = None
    for name, values in by_time.items():
        long = (values.rename_axis(index="date", columns="local_time").reset_index()
                .melt(id_vars="date", var_name="local_time", value_name=name))
        result = long if result is None else result.merge(long, on=["date", "local_time"])
    return result.merge(daily, on="date")


def build_features(grid: pd.DataFrame, prices: pd.DataFrame, demand: pd.DataFrame, wind: pd.DataFrame,
                   holidays: set) -> pd.DataFrame:
    """One row per half hour in `grid`, with the target price where it is already known.

    `prices` comes from `clean_prices`; `demand` and `wind` come from `as_of`
    (wind already expanded to half hours).
    """
    table = grid.merge(demand[["start_utc", "demand_mw"]], on="start_utc", how="left")
    table = table.merge(wind[["start_utc", "wind_mw"]], on="start_utc", how="left")
    table = table.astype({"demand_mw": float, "wind_mw": float})
    table["net_mw"] = table["demand_mw"] - table["wind_mw"]

    by_day = table.groupby("date")["net_mw"]
    table["net_day_mean"] = by_day.transform("mean")
    table["net_day_min"] = by_day.transform("min")
    table["net_day_max"] = by_day.transform("max")
    table["net_vs_day"] = table["net_mw"] - table["net_day_mean"]
    table["net_rank"] = by_day.rank(pct=True)

    local = table["start_utc"].dt.tz_convert(LONDON)
    table["hour"] = local.dt.hour + local.dt.minute / 60
    table["weekday"] = local.dt.day_of_week
    table["month"] = local.dt.month
    angle = 2 * np.pi * local.dt.day_of_year / 365.25
    table["doy_sin"], table["doy_cos"] = np.sin(angle), np.cos(angle)
    table["is_weekend"] = (table["weekday"] >= 5).astype(int)
    table["is_holiday"] = table["date"].isin(holidays).astype(int)

    history = price_features(price_matrix(prices, grid["date"].max()))
    table = table.merge(history, on=["date", "local_time"], how="left")
    table = table.merge(prices[["start_utc", "price"]], on="start_utc", how="left")
    return table.sort_values("start_utc").reset_index(drop=True)
