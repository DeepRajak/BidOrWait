# Audit of the battery optimiser

**Result: no error found in the optimiser.** On every day tried, `battery.optimise` earns the same as an independently written solver, apart from rounding and the solver's stopping tolerance. The points to know are at the end.

## How it was checked

`tests/test_battery_dp.py` contains a second solver that shares no code with the optimiser. It uses dynamic programming: it works backwards from midnight and tries every whole-step charge or discharge from every energy level. It cannot charge and discharge at once. It was first checked against trying every possible schedule on 40 tiny problems.

The grid is exact, not approximate. One period can store 17 steps or draw 20 (17/20 is the 85% round-trip efficiency), and when all limits are whole steps, some best schedule also moves in whole steps. A 2 MWh battery is 73.76 steps, so the main comparison uses 74 steps (2.0066 MWh). The real 2 MWh battery is then bracketed between 295 and 296 steps of a grid four times finer.

## What was compared

Differences are optimiser minus second solver, for the planned value of one day.

| Check | Days | Largest difference |
|---|---|---|
| Real days, including all ten 46- and 50-period days | 309 | 0.00004 GBP |
| Real days with separate buy and sell prices | 150 | 0.00007 GBP |
| Real 2 MWh battery against the bracket | 60 | always inside it; at most 0.03 GBP above the lower end |
| Made-up days: noise, daily shape, negative, tied prices | 150 | 0.00002% |
| Made-up days, negative all day | 60 | 0.00003% |
| Real days with the lowest prices, two cycles a day | 211 | 0.007% |

The tests also cover other battery sizes, wear costs and cycle limits.

All 1,787 complete days were also optimised at their actual prices and checked for physics. None broke the power, storage, cycle or empty-at-midnight limits (largest slip 0.0000003 MWh, from rounding), and none charged and discharged together.

## What the settings mean

- **One cycle** means 2 MWh taken *out of storage* in a day. To do that the battery buys 2.17 MWh and delivers 1.84 MWh.
- **Wear** is 5 GBP per MWh delivered, so a full cycle costs 9.22 GBP. Charging carries no wear.
- **Break-even:** a trade pays only if the selling price less 5 GBP is above the buying price divided by 0.85. Buying at 40 needs a sale above 52.06 GBP/MWh.
- **Cautious plan:** charging is costed at `prices` and discharging at `sell_prices`. The planned profit never rises as the margin widens. It is a planning figure; `value` must still settle the schedule at actual prices.
- **Perfect hindsight** uses 0.99 cycles a day on average and stays idle on 4 of the 1,787 days.

## Speed

One call took 12 ms (median; 95% of calls under 30 ms, slowest 94 ms) on a busy laptop. When the yes/no solver was needed it took about 50 ms, 325 ms at most.

## Points to know

1. **The rule against charging and discharging at once was never needed** at one cycle a day: the simple linear programme was enough on all 1,787 days at actual prices. It was needed on 9 of the 211 lowest-price days at two cycles. The two older tests in `tests/test_battery.py` that use negative prices never reach that branch; a new test forces it.
2. **That branch stops within 0.01% of the best answer**, the solver's default. The largest shortfall seen was 0.006%.
3. **`fixed_rule` does not check itself.** If discharging starts before charging can finish (about 2.5 hours), or too close to midnight to finish (2 hours), it returns an impossible schedule without an error. It also ignores the cycle limit: at half a cycle it still trades a full one. Times must be written `09:00`; `9:00` gives no charging at all. *Since fixed:* it now raises an error for a schedule the battery cannot follow.
4. **`value` does not check itself either.** It prices whatever schedule it is given.
5. **Missing prices** stop `optimise` with an error, which is the safe behaviour.
6. **Simplifications:** the battery starts and ends every day empty, so it cannot carry energy overnight, and its trades do not move the price.
