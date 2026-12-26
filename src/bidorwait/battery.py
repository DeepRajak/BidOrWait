"""Battery scheduling: decide, then settle at the price that actually happened."""
from dataclasses import dataclass

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, linprog, milp


@dataclass(frozen=True)
class Battery:
    power_mw: float = 1.0
    capacity_mwh: float = 2.0
    round_trip_efficiency: float = 0.85   # energy out / energy in
    wear_gbp_per_mwh: float = 5.0         # cost of ageing, per MWh delivered
    max_cycles_per_day: float = 1.0
    hours: float = 0.5                    # length of one settlement period

    @property
    def eta(self) -> float:
        """One-way efficiency (charging and discharging lose the same share)."""
        return float(np.sqrt(self.round_trip_efficiency))


def optimise(prices, battery: Battery, sell_prices=None) -> tuple[np.ndarray, np.ndarray]:
    """Charge and discharge power (MW) per period that maximise value at `prices`.

    `sell_prices` defaults to `prices`; give it to plan cautiously (expect to pay
    more when buying and receive less when selling).

    The battery starts and ends the day empty. A linear programme is enough,
    except when negative prices make it "profitable" to charge and discharge at
    once (burning energy). Then a yes/no variable per period forbids that.
    """
    prices = np.asarray(prices, dtype=float)
    sell = prices if sell_prices is None else np.asarray(sell_prices, dtype=float)
    n, h, eta = len(prices), battery.hours, battery.eta
    cost = np.r_[prices * h, -(sell - battery.wear_gbp_per_mwh) * h]   # minimised
    running = np.tril(np.ones((n, n)))
    stored = np.hstack([running * eta * h, -running * h / eta])          # energy in the battery after each period
    drawn = np.r_[np.zeros(n), np.full(n, h / eta)]                      # energy taken out of storage
    daily_limit = battery.max_cycles_per_day * battery.capacity_mwh

    result = linprog(cost, A_ub=np.vstack([stored, -stored, drawn]),
                     b_ub=np.r_[np.full(n, battery.capacity_mwh), np.zeros(n), daily_limit],
                     A_eq=stored[-1:], b_eq=[0.0], bounds=(0, battery.power_mw), method="highs")
    if not result.success:
        raise RuntimeError(result.message)
    charge, discharge = result.x[:n], result.x[n:]

    if np.any((charge > 1e-6) & (discharge > 1e-6)):
        eye, zero = np.eye(n), np.zeros((n, n))
        upper = np.r_[np.full(n, battery.capacity_mwh), daily_limit]
        constraints = [
            LinearConstraint(np.hstack([np.vstack([stored, drawn]), np.zeros((n + 1, n))]), np.r_[np.zeros(n), 0], upper),
            LinearConstraint(np.r_[stored[-1], np.zeros(n)], 0, 0),
            LinearConstraint(np.hstack([eye, zero, -battery.power_mw * eye]), -np.inf, 0),
            LinearConstraint(np.hstack([zero, eye, battery.power_mw * eye]), -np.inf, battery.power_mw),
        ]
        result = milp(np.r_[cost, np.zeros(n)], constraints=constraints,
                      integrality=np.r_[np.zeros(2 * n), np.ones(n)],
                      bounds=Bounds(0, np.r_[np.full(2 * n, battery.power_mw), np.ones(n)]))
        if not result.success:
            raise RuntimeError(result.message)
        charge, discharge = result.x[:n], result.x[n:2 * n]
    return np.round(charge, 6), np.round(discharge, 6)


def fixed_rule(local_times, battery: Battery, charge_from: str, discharge_from: str) -> tuple[np.ndarray, np.ndarray]:
    """A schedule with no forecast: fill up at one clock time, empty at another."""
    times = np.asarray(local_times)
    n, h, eta = len(times), battery.hours, battery.eta

    def block(start: str, energy: float) -> np.ndarray:
        power = np.zeros(n)
        for i in np.flatnonzero(times >= start):
            power[i] = min(battery.power_mw, energy / h)
            energy -= power[i] * h
            if energy <= 1e-9:
                break
        return power

    charge, discharge = block(charge_from, battery.capacity_mwh / eta), block(discharge_from, battery.capacity_mwh * eta)
    stored = np.cumsum(charge * eta - discharge / eta) * h
    if (battery.max_cycles_per_day < 1 or np.any((charge > 0) & (discharge > 0))
            or stored.min() < -1e-6 or abs(stored[-1]) > 1e-6):
        raise ValueError(f"A rule of charging at {charge_from} and discharging at {discharge_from} is not possible")
    return charge, discharge


def value(charge, discharge, prices, battery: Battery) -> float:
    """Money made by a schedule at the given prices, after losses and wear (GBP)."""
    prices = np.asarray(prices, dtype=float)
    return float(np.sum(prices * (discharge - charge) - battery.wear_gbp_per_mwh * discharge) * battery.hours)
