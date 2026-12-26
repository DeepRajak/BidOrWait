# Recommendation

For a team deciding how to plan a two-hour battery's day-ahead trade. Based on a simulation of 1,079 days
(2024 to 23 December 2026). Figures are pounds per MW per year at market-index prices.

## Do this

1. **Plan every day with the LightGBM forecast and let the optimiser choose the hours.** It earned £24,881, the most of
   any method that could really be run.
2. **Do not add a "wait" rule to earn more.** The optimiser already stays idle when the spread cannot cover losses and
   wear. If losing days matter to the owner, plan 10% of the way towards the cautious prices: in the test years the worst
   days were slightly milder (losing days 13.1% to 12.1%) with no reliable change in profit.
3. **Judge any forecast against the 28-day average, not against last week.** The average needs no model and earned
   £23,639. It is the honest bar.
4. **Do not pay more than about £1,200 per MW per year for the forecast** beyond that average, on this evidence. The 95%
   range of the gain is £340 to £2,151.

## Why

| Question | Finding |
|---|---|
| Does a better forecast earn more? | Yes: £1,242 over the 28-day average, a difference unlikely to be luck |
| Is it large? | No. About 5% more income. The daily price pattern is what earns most of the money |
| Would a linear model do? | No. It was no better than the 28-day average |
| Should the battery sometimes not trade? | Not to earn more: none of 28 careful settings beat trading every day on 2023 |
| Is the plan's own profit estimate reliable? | Only roughly. It was too high in 2023 (86% delivered) and slightly low since (106%) |
| Does the answer survive other battery assumptions? | Yes: the model led the 28-day average in all 13 settings tried, by £1,208 to £3,295 |

A second cycle a day raises the model's income from £24,881 to £26,756. Whether that is worth the extra wear depends on
the real battery's warranty, which this simulation does not model.

## What this does not tell you

* It covers one day-ahead trade, not the Balancing Mechanism, frequency services or the Capacity Market.
* It uses a market index, not the auction price. Absolute pounds are approximate; test on auction prices before relying
  on them.
* The model's edge varied by year (£2,287 in 2024, £528 in 2025, £891 in 2026). In 2025 and 2026 on their own it could
  be luck, and on the most volatile periods the model was behind the 28-day average (by £419 a year). Do not count on
  the edge in any single year.
* It depends partly on a few days: the model's best 53 test days brought in 24% of its profit.

## What would change the answer

* Auction prices give a materially different ranking.
* The live test, run over several months, earns clearly less than the backtest.
* Intraday re-planning is allowed: then a fresher forecast could be worth more or less.

Contains BMRS data © Elexon Limited copyright and database right 2026.
