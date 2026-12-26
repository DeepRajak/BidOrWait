import numpy as np
import pytest

from bidorwait.battery import Battery, fixed_rule, optimise, value

BATTERY = Battery()


def stored_energy(charge, discharge, battery=BATTERY):
    return np.cumsum(charge * battery.eta - discharge / battery.eta) * battery.hours


def check_physics(charge, discharge, battery=BATTERY):
    level = stored_energy(charge, discharge, battery)
    assert level.min() >= -1e-4 and level.max() <= battery.capacity_mwh + 1e-4
    assert abs(level[-1]) < 1e-4                                  # ends the day empty
    assert charge.max() <= battery.power_mw + 1e-6 and discharge.max() <= battery.power_mw + 1e-6
    assert not np.any((charge > 1e-5) & (discharge > 1e-5))       # never both at once
    assert np.sum(discharge / battery.eta) * battery.hours <= battery.capacity_mwh * battery.max_cycles_per_day + 1e-4


def test_buys_cheap_sells_dear_and_pays_for_losses():
    prices = np.r_[[10.0] * 4, [100.0] * 4]
    charge, discharge = optimise(prices, BATTERY)
    check_physics(charge, discharge)
    delivered = 2.0 * 0.85                                        # 2 MWh bought, 85% comes back
    assert value(charge, discharge, prices, BATTERY) == pytest.approx(100 * delivered - 10 * 2 - 5 * delivered, abs=0.01)


def test_waits_when_the_spread_does_not_cover_losses():
    prices = np.r_[[50.0] * 24, [55.0] * 24]
    charge, discharge = optimise(prices, BATTERY)
    assert charge.sum() == 0 and discharge.sum() == 0


def test_negative_prices_do_not_let_it_cheat():
    prices = np.r_[[-80.0] * 12, [-5.0] * 12, [120.0] * 12, [30.0] * 12]
    charge, discharge = optimise(prices, BATTERY)
    check_physics(charge, discharge)


def test_random_days_respect_the_physics():
    rng = np.random.default_rng(3)
    for _ in range(25):
        charge, discharge = optimise(rng.normal(60, 60, 48), BATTERY)
        check_physics(charge, discharge)


def test_fixed_rule_fills_and_empties_the_battery():
    times = [f"{h:02d}:{m:02d}" for h in range(24) for m in (0, 30)]
    charge, discharge = fixed_rule(times, BATTERY, "02:00", "17:00")
    check_physics(charge, discharge)
    assert stored_energy(charge, discharge).max() == pytest.approx(BATTERY.capacity_mwh)
