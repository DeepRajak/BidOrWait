"""Adversarial look-ahead tests. See docs/audits/look-ahead.md for the audit they came from.

The tests on real data are skipped when the raw files have not been downloaded.
"""
import datetime as dt

import numpy as np
import pandas as pd
import pytest

from bidorwait import clock, config, model
from bidorwait.features import FEATURES, as_of, build_features, clean_prices, price_features, price_matrix, to_half_hourly

HAVE_RAW = (config.RAW / "prices.parquet").exists()
needs_raw = pytest.mark.skipif(not HAVE_RAW, reason="raw data not downloaded")
SPACING = 10      # features of a day reach back 8 days, so days 10 apart cannot affect each other


def months(folder, first, last):
    names = pd.date_range(first.replace(day=1), last, freq="MS").strftime("%Y-%m")
    paths = [config.RAW / folder / f"{name}.parquet" for name in names]
    return pd.concat([pd.read_parquet(p) for p in paths if p.exists()], ignore_index=True)


def build(first, last, prices, demand, wind):
    return build_features(clock.day_grid(first, last), prices, as_of(demand, "demand_mw"),
                          to_half_hourly(as_of(wind, "wind_mw")), set())


@needs_raw
@pytest.mark.parametrize("first, last", [
    (dt.date(2022, 3, 1), dt.date(2022, 4, 30)),      # clocks go forward
    (dt.date(2024, 10, 1), dt.date(2024, 11, 30)),    # clocks go back
])
def test_real_days_ignore_everything_unknown_at_the_decision(first, last):
    start = first - dt.timedelta(days=9)
    raw = pd.read_parquet(config.RAW / "prices.parquet", filters=[("date", ">=", start), ("date", "<=", last)])
    prices = clean_prices(raw)
    demand, wind = months("demand", first, last), months("wind", first, last)
    clean = build(first, last, prices, demand, wind)

    # The cut-off is worked out here from UK wall-clock time, not with the project's own function.
    for frame, column in ((demand, "demand_mw"), (wind, "wind_mw")):
        naive = lambda s: s.dt.tz_convert("Europe/London").dt.tz_localize(None)
        limit = naive(frame["start_utc"]).dt.normalize() - pd.Timedelta("1D") + pd.Timedelta("9h15min")
        late = naive(frame["publish_time"]) > limit
        assert late.any()
        frame.loc[late, column] = -1_000_000

    ordinal = prices["date"].map(dt.date.toordinal)
    for phase in range(SPACING):
        same_day = ordinal % SPACING == phase
        after_eight = (ordinal % SPACING == (phase - 1) % SPACING) & (prices["local_time"] >= "08:00")
        broken = prices.copy()
        broken.loc[same_day | after_eight, "price"] = 1e6 + np.arange((same_day | after_eight).sum())
        rebuilt = build(first, last, broken, demand, wind)
        rows = clean["date"].map(dt.date.toordinal) % SPACING == phase
        pd.testing.assert_frame_equal(clean.loc[rows, FEATURES], rebuilt.loc[rows, FEATURES])


@pytest.mark.parametrize("day", [dt.date(2026, 3, 29), dt.date(2026, 3, 30), dt.date(2026, 10, 25),
                                 dt.date(2026, 10, 26), dt.date(2026, 6, 15)])
def test_newest_price_used_is_seven_thirty_the_day_before(day):
    """Store each half hour's own start time as its price; the features then reveal their age."""
    grid = clock.day_grid(day - dt.timedelta(days=20), day)
    hours = (grid["start_utc"] - pd.Timestamp("2026-01-01", tz="UTC")).dt.total_seconds() / 3600
    features = price_features(price_matrix(grid.assign(price=hours), day))
    features = features[features["date"] == day]
    hour_of = lambda when: (when - dt.datetime(2026, 1, 1, tzinfo=clock.UTC)).total_seconds() / 3600
    d2_end = hour_of(clock.local_to_utc(day - dt.timedelta(days=1), dt.time()))
    assert features[["price_d2", "price_d7", "d2_max", "d2_mean", "week_mean"]].max().max() < d2_end
    assert features["d1_morning_mean"].max() < hour_of(clock.local_to_utc(day - dt.timedelta(days=1), dt.time(8)))


def test_forecast_after_the_cutoff_is_never_used_on_clock_change_days():
    for day in (dt.date(2026, 3, 29), dt.date(2026, 3, 30), dt.date(2026, 10, 25), dt.date(2026, 10, 26)):
        grid = clock.day_grid(day, day)[["start_utc"]]
        cutoff = pd.Timestamp(clock.cutoff_utc(day))
        assert cutoff.tz_convert("Europe/London").strftime("%H:%M") == "09:15"
        # The newest allowed stamp is exactly ten minutes before the cut-off; anything later is too late.
        rows = [grid.assign(publish_time=cutoff + pd.Timedelta(minutes=m), demand_mw=1000.0 + m)
                for m in (-30, -10, -9, -1, 1, 45)]
        chosen = as_of(pd.concat(rows, ignore_index=True), "demand_mw")
        assert len(chosen) == clock.periods_in_day(day) and (chosen["demand_mw"] == 990).all()


def small_table(days=130, seed=0):
    grid = clock.day_grid(dt.date(2022, 9, 1), dt.date(2022, 9, 1) + dt.timedelta(days=days))
    rng = np.random.default_rng(seed)
    table = pd.DataFrame(rng.normal(50, 10, (len(grid), len(FEATURES))), columns=FEATURES)
    return pd.concat([grid, table], axis=1).assign(price=rng.normal(50, 20, len(grid)))


@pytest.mark.parametrize("relative", [True, False])
def test_walk_forward_ignores_prices_unknown_when_the_month_starts(monkeypatch, relative):
    monkeypatch.setattr(model, "ROUNDS", 15)
    table = small_table()
    start, end = dt.date(2022, 12, 1), dt.date(2022, 12, 31)
    before = model.walk_forward(table, start, end, relative=relative)
    broken = table.copy()
    broken.loc[broken["date"] >= start - dt.timedelta(days=1), "price"] = 1e6
    pd.testing.assert_series_equal(before, model.walk_forward(broken, start, end, relative=relative))
    broken.loc[broken["date"] == start - dt.timedelta(days=2), "price"] = 1e6       # known, so it must matter
    assert not before.equals(model.walk_forward(broken, start, end, relative=relative))


def test_band_calibration_ignores_misses_after_two_days_before():
    table = small_table(90)[["date", "price"]].assign(q10=40.0, q90=60.0)
    day = table["date"].max() - dt.timedelta(days=10)
    before = model.calibrate_band(table)
    broken = table.copy()
    broken.loc[broken["date"] >= day - dt.timedelta(days=1), "price"] = 1e6
    rows = table["date"] == day
    pd.testing.assert_frame_equal(before.loc[rows, ["low", "high"]], model.calibrate_band(broken).loc[rows, ["low", "high"]])
