"""Price models, retrained month by month using only the past."""
import datetime as dt

import lightgbm as lgb
import numpy as np
import pandas as pd

from .features import FEATURES, PRICE_HISTORY

PARAMS = {
    "learning_rate": 0.03, "num_leaves": 31, "min_data_in_leaf": 100, "feature_fraction": 0.8,
    "bagging_fraction": 0.8, "bagging_freq": 1, "lambda_l2": 1.0, "seed": 7, "deterministic": True,
    "force_row_wise": True, "num_threads": 6, "verbose": -1,
}
ROUNDS = 600


def reference_level(table: pd.DataFrame) -> np.ndarray:
    """Recent price level. With `relative=True` models learn the difference from it, so a change in the
    general price level (as after 2022) does not make old data useless."""
    return table["week_mean"].fillna(table["d2_mean"]).to_numpy(dtype=float)


def design(table: pd.DataFrame, relative: bool) -> tuple[pd.DataFrame, np.ndarray]:
    x = table[FEATURES].astype(float)
    ref = reference_level(table) if relative else np.zeros(len(table))
    if relative:
        x = x.copy()
        for column in PRICE_HISTORY:
            if column != "week_mean":
                x[column] = x[column] - ref
    return x, ref


def fit(train: pd.DataFrame, objective: str = "mae", alpha: float | None = None, relative: bool = True) -> lgb.Booster:
    x, ref = design(train, relative)
    y = train["price"].to_numpy(dtype=float) - ref
    keep = ~np.isnan(y)
    params = PARAMS | {"objective": objective}
    if alpha is not None:
        params["alpha"] = alpha
    return lgb.train(params, lgb.Dataset(x[keep], label=y[keep]), num_boost_round=ROUNDS)


def predict(booster: lgb.Booster, table: pd.DataFrame, relative: bool = True) -> np.ndarray:
    x, ref = design(table, relative)
    return booster.predict(x) + ref


def month_starts(first: dt.date, last: dt.date) -> list[dt.date]:
    return [d.date() for d in pd.date_range(first.replace(day=1), last, freq="MS")]


def walk_forward(table: pd.DataFrame, first: dt.date, last: dt.date, objective: str = "mae",
                 alpha: float | None = None, relative: bool = True) -> pd.Series:
    """Predict each month with a model trained on data that ended before it began."""
    out = pd.Series(np.nan, index=table.index)
    for start in month_starts(first, last):
        end = (pd.Timestamp(start) + pd.offsets.MonthBegin(1)).date()
        # The first forecast of the month is made the day before, when prices up to
        # two days earlier are complete.
        train = table[table["date"] < start - dt.timedelta(days=1)]
        test = table[(table["date"] >= max(start, first)) & (table["date"] < end) & (table["date"] <= last)]
        if len(test) and len(train):
            out.loc[test.index] = predict(fit(train, objective, alpha, relative), test, relative)
    return out


def band_adjustment(scores: np.ndarray, coverage: float) -> float:
    """Split-conformal correction: how much to widen (or narrow) a quantile band."""
    scores = scores[~np.isnan(scores)]
    if len(scores) < 500:
        return 0.0
    level = min(1.0, coverage * (1 + 1 / len(scores)))
    return float(np.quantile(scores, level))


def calibrate_band(frame: pd.DataFrame, coverage: float = 0.8, window_days: int = 60) -> pd.DataFrame:
    """Adjust `q10`/`q90` using misses from earlier days only (outcomes known up to D-2)."""
    score = np.maximum(frame["q10"] - frame["price"], frame["price"] - frame["q90"])
    daily = {day: values.to_numpy(dtype=float) for day, values in score.groupby(frame["date"])}
    days = sorted(daily)
    shift = {}
    for day in days:
        first, last = day - dt.timedelta(days=window_days + 1), day - dt.timedelta(days=2)
        past = [daily[d] for d in days if first <= d <= last]
        shift[day] = band_adjustment(np.concatenate(past), coverage) if past else 0.0
    move = frame["date"].map(shift).astype(float)
    return frame.assign(low=np.minimum(frame["q10"] - move, frame["q90"] + move),
                        high=np.maximum(frame["q10"] - move, frame["q90"] + move), band_shift=move)
