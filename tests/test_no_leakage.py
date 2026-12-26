"""Nothing published or traded after the decision time may change a day's features."""
import datetime as dt

import numpy as np
import pandas as pd

from bidorwait import clock
from bidorwait.features import FEATURES, as_of, build_features, clean_prices, to_half_hourly

DAY = dt.date(2026, 6, 15)
START = DAY - dt.timedelta(days=20)


def make_data():
    grid = clock.day_grid(START, DAY)
    rng = np.random.default_rng(1)
    prices = grid[["start_utc", "date", "period"]].assign(price=rng.uniform(20, 120, len(grid)), volume=100.0)
    early = [pd.Timestamp(clock.cutoff_utc(d)) - pd.Timedelta("2h") for d in grid["date"]]
    late = [pd.Timestamp(clock.cutoff_utc(d)) + pd.Timedelta("2h") for d in grid["date"]]

    def publications(value):
        return pd.concat([
            grid[["start_utc"]].assign(publish_time=pd.Series(early).dt.as_unit("us"), **{value: rng.uniform(1, 2, len(grid))}),
            grid[["start_utc"]].assign(publish_time=pd.Series(late).dt.as_unit("us"), **{value: rng.uniform(1, 2, len(grid))}),
        ], ignore_index=True)

    return grid, prices, publications("demand_mw"), publications("wind_mw")


def features(grid, prices, demand, wind):
    wind_known = to_half_hourly(as_of(wind, "wind_mw").iloc[::2])
    table = build_features(grid, clean_prices(prices), as_of(demand, "demand_mw"), wind_known, set())
    assert table.loc[table["date"] == DAY, "price_avg28"].notna().all()
    return table[table["date"] == DAY][FEATURES + ["price_avg28"]].reset_index(drop=True)


def test_a_forecast_stamped_at_the_deadline_is_not_used():
    grid, _, demand, _ = make_data()
    at_deadline = grid[grid["date"] == DAY][["start_utc"]].assign(
        publish_time=pd.Timestamp(clock.cutoff_utc(DAY)), demand_mw=999.0)
    at_deadline["publish_time"] = at_deadline["publish_time"].dt.as_unit("us")
    chosen = as_of(pd.concat([demand, at_deadline], ignore_index=True), "demand_mw")
    assert (chosen["demand_mw"] != 999.0).all()


def test_only_publications_before_the_cutoff_are_used():
    _, _, demand, _ = make_data()
    chosen = as_of(demand, "demand_mw")
    assert (chosen["publish_time"] <= chosen["cutoff"]).all()
    assert chosen["start_utc"].is_unique


def test_corrupting_the_future_changes_nothing():
    grid, prices, demand, wind = make_data()
    before = features(grid, prices, demand, wind)
    decision = pd.Timestamp(clock.cutoff_utc(DAY))
    future = prices["start_utc"] >= pd.Timestamp(clock.local_to_utc(DAY - dt.timedelta(days=1), dt.time(8)))
    prices.loc[future, "price"] = 1e9
    demand.loc[demand["publish_time"] > decision, "demand_mw"] = -1e9
    wind.loc[wind["publish_time"] > decision, "wind_mw"] = -1e9
    pd.testing.assert_frame_equal(before, features(grid, prices, demand, wind))


def test_changing_a_known_price_does_change_the_features():
    grid, prices, demand, wind = make_data()
    before = features(grid, prices, demand, wind)
    prices.loc[prices["date"] == DAY - dt.timedelta(days=2), "price"] += 50
    assert not before.equals(features(grid, prices, demand, wind))


def test_zero_volume_price_is_missing():
    _, prices, _, _ = make_data()
    prices.loc[0, ["price", "volume"]] = [0.0, 0.0]
    assert np.isnan(clean_prices(prices).loc[0, "price"])
