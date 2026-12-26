"""Check battery.optimise against a second solver that shares none of its code.

The second solver is dynamic programming on a grid of energy levels. Power, storage
and the daily limit are whole numbers of grid steps, and prices are linear, so some
best schedule also moves in whole steps: the grid answer is exact, not approximate.

With 85% round-trip efficiency a period can store 17 steps or draw 20 (17/20 = 0.85).
2 MWh is not a whole number of those steps, so the grid tests use 74 steps (2.0066 MWh);
the real 2 MWh battery is then bracketed between two grids.
"""
from itertools import product

import numpy as np
import pytest

import bidorwait.battery
from bidorwait.battery import Battery, fixed_rule, optimise, value
from bidorwait.config import PROCESSED

HOURS, ETA = 0.5, np.sqrt(0.85)
REAL = Battery()


def grid_battery(steps, fine=1, cycles=1.0, wear=5.0):
    return Battery(capacity_mwh=steps * HOURS / ETA / (20 * fine), max_cycles_per_day=cycles, wear_gbp_per_mwh=wear)


def dp_best(buy, sell, *, capacity, limit, up, down, step_mwh, eta, wear):
    """Most money possible, working backwards from midnight.

    best[s, u] = most still to be earned with s steps stored and u steps already drawn today.
    """
    best = np.full((capacity + 1, limit + 1), -np.inf)
    best[0] = 0.0                                          # must finish empty
    for p_buy, p_sell in zip(buy[::-1], sell[::-1]):
        now = best.copy()                                  # do nothing
        for k in range(1, min(up, capacity) + 1):          # store k steps
            now[:-k] = np.maximum(now[:-k], best[k:] - p_buy * k * step_mwh / eta)
        for k in range(1, min(down, capacity, limit) + 1):  # draw k steps
            now[k:, :-k] = np.maximum(now[k:, :-k], best[:-k, k:] + (p_sell - wear) * k * step_mwh * eta)
        best = now
    return best[0, 0]


def dp_for(steps, buy, sell=None, fine=1, cycles=1.0, wear=5.0):
    sell = buy if sell is None else sell
    return dp_best(np.asarray(buy), np.asarray(sell), capacity=steps, limit=round(steps * cycles), up=17 * fine,
                   down=20 * fine, step_mwh=HOURS / ETA / (20 * fine), eta=ETA, wear=wear)


def planned(charge, discharge, buy, sell, battery):
    return HOURS * (np.sum(sell * discharge) - np.sum(buy * charge) - battery.wear_gbp_per_mwh * discharge.sum())


def assert_feasible(charge, discharge, battery):
    level = np.cumsum(charge * battery.eta - discharge / battery.eta) * HOURS
    assert min(charge.min(), discharge.min(), level.min()) >= -1e-4
    assert max(charge.max(), discharge.max()) <= battery.power_mw + 1e-6
    assert level.max() <= battery.capacity_mwh + 1e-4 and abs(level[-1]) <= 1e-4
    assert discharge.sum() * HOURS / battery.eta <= battery.max_cycles_per_day * battery.capacity_mwh + 1e-4
    assert not np.any((charge > 1e-6) & (discharge > 1e-6))


def assert_optimal(buy, steps=74, sell=None, cycles=1.0, wear=5.0):
    battery = grid_battery(steps, cycles=cycles, wear=wear)
    charge, discharge = optimise(buy, battery, sell_prices=sell)
    assert_feasible(charge, discharge, battery)
    best = dp_for(steps, buy, sell, cycles=cycles, wear=wear)
    got = planned(charge, discharge, buy, buy if sell is None else sell, battery)
    # 1e-4 relative is the stopping gap of the yes/no solver; the rest is 6-digit rounding
    assert got == pytest.approx(best, rel=1.1e-4, abs=0.005)


def random_day(rng, n):
    """Four kinds of day: noise, a daily shape, mostly negative, and many tied prices."""
    kind = rng.integers(4)
    noise = rng.normal(0, 1, n)
    if kind == 0:
        return 60 + 70 * noise
    if kind == 1:
        return 70 + 50 * np.sin(np.linspace(0, 4 * np.pi, n) + rng.uniform(0, 6)) + 12 * noise
    if kind == 2:
        return -30 + 40 * noise
    return np.round(noise * 2) * 25


def test_dp_itself_matches_trying_every_schedule():
    rng = np.random.default_rng(0)
    for _ in range(40):
        n, capacity, limit = 6, int(rng.integers(1, 4)), int(rng.integers(1, 6))
        buy = rng.normal(20, 60, n)
        sell = buy - rng.uniform(0, 20)
        best = -np.inf
        for moves in product((-2, -1, 0, 1), repeat=n):    # one step up, or two down (50% round trip)
            moves = np.array(moves)
            level, drawn = np.cumsum(moves), -moves[moves < 0].sum()
            if level.min() < 0 or level.max() > capacity or level[-1] != 0 or drawn > limit:
                continue
            money = np.where(moves > 0, -buy * moves / 0.7, -(sell - 5) * moves * 0.7).sum() * 0.3
            best = max(best, money)
        assert dp_best(buy, sell, capacity=capacity, limit=limit, up=1, down=2,
                       step_mwh=0.3, eta=0.7, wear=5) == pytest.approx(best)


@pytest.mark.parametrize("n", [46, 48, 50])
def test_random_days(n):
    rng = np.random.default_rng(n)
    for _ in range(40):
        assert_optimal(random_day(rng, n))


def test_yes_no_solver_is_really_needed_and_correct(monkeypatch):
    calls, original = [], bidorwait.battery.milp
    monkeypatch.setattr(bidorwait.battery, "milp", lambda *a, **k: calls.append(1) or original(*a, **k))
    rng = np.random.default_rng(21)
    for _ in range(8):                                     # flat negative prices and no real cycle limit:
        assert_optimal(rng.uniform(-52, -48, 48), cycles=6)    # the plain LP would burn energy all day
    assert len(calls) == 8


@pytest.mark.parametrize("cycles", [0.5, 1.5, 2.0])
def test_other_cycle_limits(cycles):
    rng = np.random.default_rng(int(cycles * 10))
    for _ in range(12):
        assert_optimal(random_day(rng, 48), cycles=cycles)


@pytest.mark.parametrize("steps", [20, 37, 148])
def test_other_battery_sizes_and_wear(steps):
    rng = np.random.default_rng(steps)
    for wear in (0.0, 5.0, 20.0):
        for _ in range(4):
            assert_optimal(random_day(rng, 48), steps=steps, wear=wear)


def test_cautious_buy_and_sell_prices():
    rng = np.random.default_rng(11)
    for _ in range(40):
        middle = random_day(rng, 48)
        assert_optimal(middle + rng.uniform(0, 25, 48), sell=middle - rng.uniform(0, 25, 48))


def test_more_caution_never_plans_more_profit():
    rng = np.random.default_rng(12)
    for _ in range(15):
        prices, last = random_day(rng, 48), np.inf
        for margin in (0, 5, 15, 40):
            charge, discharge = optimise(prices + margin, REAL, sell_prices=prices - margin)
            now = planned(charge, discharge, prices + margin, prices - margin, REAL)
            assert -0.001 <= now <= last + 0.01 + 1e-4 * abs(last)
            last = now


def test_real_battery_lies_between_two_grids():
    rng = np.random.default_rng(13)
    for _ in range(3):                                     # 2 MWh = 295.03 steps of a 4 times finer grid
        prices = random_day(rng, 48)
        got = value(*optimise(prices, REAL), prices, REAL)
        low, high = dp_for(295, prices, fine=4), dp_for(296, prices, fine=4)
        assert low - 0.005 - 1e-4 * low <= got <= high + 0.005


@pytest.mark.skipif(not (PROCESSED / "model_table.parquet").exists(), reason="needs the processed table")
def test_real_days():
    import pandas as pd
    table = pd.read_parquet(PROCESSED / "model_table.parquet", columns=["date", "period", "price", "day_complete"])
    table = table[table.day_complete].sort_values(["date", "period"])
    days = {date: prices.to_numpy() for date, prices in table.groupby("date").price}
    lowest = pd.Series({date: prices.min() for date, prices in days.items()})
    length = pd.Series({date: len(prices) for date, prices in days.items()})
    chosen = {*length.index[length != 48], *lowest.nsmallest(15).index, *lowest.sample(40, random_state=1).index}
    assert {46, 50} <= set(length)
    for date in chosen:
        assert_optimal(days[date])


def test_cycle_limit_counts_energy_drawn_from_storage():
    prices = np.tile(np.r_[[0.0] * 6, [200.0] * 6], 4)     # four clear chances to cycle
    for cycles in (0.5, 1.0, 2.0):
        _, discharge = optimise(prices, Battery(max_cycles_per_day=cycles))
        assert discharge.sum() * HOURS / REAL.eta == pytest.approx(cycles * 2.0, abs=1e-4)
        assert discharge.sum() * HOURS == pytest.approx(cycles * 2.0 * ETA, abs=1e-4)    # delivered: 1.84 MWh a cycle


def test_value_by_hand_and_wear_only_on_delivery():
    charge, discharge = np.array([1.0, 0.0, 0.5]), np.array([0.0, 0.6, 0.0])
    prices = [10.0, 100.0, -20.0]
    # buy 0.5 MWh at 10, sell 0.3 MWh at 100, be paid to take 0.25 MWh at -20, wear on 0.3 MWh
    assert value(charge, discharge, prices, REAL) == pytest.approx(-5 + 30 + 5 - 1.5)


def test_wear_decides_whether_a_spread_is_worth_trading():
    # With p to buy and s to sell, trading pays when s - wear > p / 0.85
    for sell, trades in ((40 / 0.85 + 5 - 0.1, False), (40 / 0.85 + 5 + 0.1, True)):
        _, discharge = optimise(np.r_[[40.0] * 24, [sell] * 24], REAL)
        assert (discharge.sum() > 0) == trades


@pytest.mark.parametrize("n", [46, 48, 50])
def test_fixed_rule_on_long_and_short_days(n):
    clock = [f"{h:02d}:{m:02d}" for h in range(24) for m in (0, 30)]
    times = {46: clock[:2] + clock[4:], 48: clock, 50: clock[:4] + clock[2:]}[n]
    for start, end in (("00:00", "17:00"), ("01:00", "16:30"), ("02:30", "18:00")):
        charge, discharge = fixed_rule(times, REAL, start, end)
        assert_feasible(charge, discharge, REAL)
        assert charge.sum() * HOURS == pytest.approx(2 / ETA) and discharge.sum() * HOURS == pytest.approx(2 * ETA)
        assert min(np.array(times)[charge > 0]) >= start and min(np.array(times)[discharge > 0]) == end
