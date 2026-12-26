"""The forward test must be honest: right time, written once, scored only on real prices."""
import datetime as dt

import numpy as np
import pandas as pd
import pytest

from bidorwait import config, live
from bidorwait.battery import Battery, optimise, value
from bidorwait.clock import UTC, day_grid

DAY = dt.date(2026, 12, 25)
BATTERY = Battery()


def at(hour, minute=0, day=24, month=12):
    return dt.datetime(2026, month, day, hour, minute, tzinfo=UTC)


def make_plan():
    grid = day_grid(DAY, DAY)
    plan = grid[["period", "local_time"]].assign(forecast=np.linspace(10, 100, len(grid)), low=0.0, high=120.0)
    for prefix in ("", "last_week_", "avg28_", "fixed_rule_"):
        plan[f"{prefix}charge_mw"], plan[f"{prefix}discharge_mw"] = optimise(plan["forecast"], BATTERY)
    return plan


class FakeClient:
    """Stands in for Elexon: prices for one day, optionally with holes; remembers what was asked."""

    def __init__(self, missing=0, untraded=0):
        grid = day_grid(DAY, DAY)
        self.prices = grid[["start_utc", "date", "period"]].assign(price=np.linspace(20, 90, len(grid)), volume=50.0)
        self.prices.loc[:untraded - 1, "volume"] = 0.0
        self.prices = self.prices.iloc[missing:]
        self.calls = 0

    def market_price(self, start, end):
        self.calls += 1
        return self.prices


def test_a_decision_is_refused_before_0915_uk_time_in_winter_and_summer():
    with pytest.raises(live.Refused):
        live.check_time(DAY, at(9, 14))
    live.check_time(DAY, at(9, 15))
    summer = dt.date(2026, 7, 2)
    with pytest.raises(live.Refused):
        live.check_time(summer, at(8, 14, day=1, month=7))
    live.check_time(summer, at(8, 15, day=1, month=7))


def test_a_day_that_has_started_is_refused(tmp_path):
    with pytest.raises(live.Refused):
        live.record(tmp_path, DAY, make_plan(), 1.0, "v", now=at(0, 0, day=25))
    assert not list(tmp_path.rglob("*.csv"))


def test_status_changes_when_the_auction_closes():
    assert live.auction_status(DAY, at(9, 49)) == "pre_auction"
    assert live.auction_status(DAY, at(9, 50)) == "after_auction"


def test_a_logged_day_is_never_overwritten(tmp_path):
    live.record(tmp_path, DAY, make_plan(), 1.0, "first", now=at(9, 20))
    before = {path: path.read_bytes() for path in tmp_path.rglob("*.csv")}
    assert len(before) == 2
    with pytest.raises(live.Refused):
        live.record(tmp_path, DAY, make_plan(), 2.0, "second", now=at(9, 30))
    assert before == {path: path.read_bytes() for path in tmp_path.rglob("*.csv")}


def test_scoring_waits_for_every_price_and_keeps_the_decision(tmp_path):
    decision = live.record(tmp_path, DAY, make_plan(), 1.0, "v", now=at(9, 20))
    early = FakeClient()
    assert live.score(tmp_path, early, BATTERY, now=at(23, 59, day=25)) == [] and early.calls == 0
    for incomplete in (FakeClient(missing=1), FakeClient(untraded=1)):
        assert live.score(tmp_path, incomplete, BATTERY, now=at(9, day=26)) == []
    assert live.read_log(tmp_path) == [decision]

    client, plan = FakeClient(), make_plan()
    assert live.score(tmp_path, client, BATTERY, now=at(9, day=26)) == [str(DAY)]
    row = live.read_log(tmp_path)[0]
    expected = value(plan["charge_mw"], plan["discharge_mw"], client.prices["price"], BATTERY)
    assert float(row["realised_gbp"]) == pytest.approx(expected, abs=0.006)
    assert float(row["perfect_gbp"]) >= float(row["realised_gbp"]) - 0.01
    results = {"realised_gbp", "last_week_gbp", "avg28_gbp", "fixed_rule_gbp", "perfect_gbp", "scored_at_utc"}
    assert {k: v for k, v in row.items() if k not in results} == {k: v for k, v in decision.items() if k not in results}
    assert live.score(tmp_path, client, BATTERY, now=at(9, day=27)) == [] and client.calls == 1


def test_saved_models_give_a_schedule_the_battery_can_follow():
    boosters, meta = live.load_models(config.MODELS)
    table = day_grid(DAY, DAY)
    for name in live.FEATURES:
        table[name] = np.linspace(50, 60, len(table))
    table["price_avg28"] = np.linspace(40, 70, len(table))
    plan, expected = live.make_schedule(table, boosters, meta, BATTERY)
    assert (plan["low"] <= plan["high"]).all() and np.isfinite(expected)
    for prefix in ("", "last_week_", "avg28_", "fixed_rule_"):
        charge, discharge = plan[f"{prefix}charge_mw"], plan[f"{prefix}discharge_mw"]
        stored = (charge * BATTERY.eta - discharge / BATTERY.eta).cumsum() * BATTERY.hours
        assert stored.between(-1e-4, BATTERY.capacity_mwh + 1e-4).all() and abs(stored.iloc[-1]) < 1e-4
        assert not ((charge > 1e-6) & (discharge > 1e-6)).any()


def test_the_real_log_follows_its_own_rules():
    rows = live.read_log(config.FORWARD)
    days = [row["delivery_date"] for row in rows]
    assert len(days) == len(set(days))
    for row in rows:
        assert list(row) == live.LOG_COLUMNS
        day, made = dt.date.fromisoformat(row["delivery_date"]), dt.datetime.fromisoformat(row["generated_at_utc"])
        live.check_time(day, made)
        assert row["status"] == live.auction_status(day, made)
        assert (config.FORWARD / "schedules" / f"{day}.csv").exists()
