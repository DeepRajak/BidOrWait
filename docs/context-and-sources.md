# Context and sources

What the simulated battery's results can and cannot be compared with. Web sources were read on 24 December 2026. Many industry reports are partly behind a sign-up, so only figures visible on the open pages are used. This page quotes no result from this project: those are in the notebooks and `outputs/tables`.

## In short

- Real GB batteries earned roughly **£50k per MW in 2024** and **£70k per MW in 2025** across *all* markets. The same industry index ran between about £41k and £99k (annualised) in individual months of 2026.
- For a typical two-hour battery, wholesale and Balancing Mechanism income together were about **60%** of the total in the year to April 2026. This project models one part of that 60%, so its result should not be read as a whole-battery income.
- The project settles at a **market index**, not at the auction price a day-ahead bidder would receive. Its pounds are an approximation. The ranking of strategies is likely to be more reliable than the pounds, but that has not been tested on auction prices.
- Neither the timing problem nor the battery simulation is a new idea. The contribution is a careful, reproducible answer on free public data.

## What real batteries earned

All figures are pounds per MW of power per year. Monthly figures are annualised.

| Period | Total, all markets | Wholesale part | Source |
|---|---:|---:|---|
| 2024 average | about £51k (£48.7k under the revised index method) | not published openly | Modo Energy [1], [2] |
| 2025 average | about £72k by late October; about £69k for the full year (implied) | not published openly | Modo Energy [1], [3] |
| Year to April 2026, typical two-hour battery | £73.1k | £43.8k, *including* the Balancing Mechanism | Modo Energy [4] |
| January 2026 | £52k | £5.1k | Modo Energy [3] |
| February 2026 | £41k | minus £6k | Modo Energy [5] |
| April 2026 | £69k | £23k | Modo Energy [6] |
| May 2026 | £44k | £18.5k | Modo Energy [7] |
| July 2026 | £63k | £43k | Modo Energy [8] |
| September 2026 | £99k | £68k, the highest month on that index | Modo Energy [9] |
| October 2026 | £93k | £55k | Modo Energy [10] |
| 2024 and 2025, one listed fund's fleet | £59.8k and £68.6k | not stated | Gresham House fund, via Edison [11] |

Notes on the table:

- The £69k for 2025 is worked out here from Modo's statement that January 2026 (£52k) was 25% below the 2025 average. Modo does not print the number on that page.
- The index covers batteries of all durations unless the row says otherwise. Longer batteries can earn more per MW, so compare a two-hour battery with a two-hour figure where one exists.
- Almost every figure comes from one company's index. The fund's figures point the same way, but that is not a full independent check.
- No open source was found for the actual full-year wholesale-only income of GB batteries in 2024 or 2025.

## Why real income differs from this simulation

**The simulation leaves income out.**

| Income source | What it pays for | In this project? |
|---|---|---|
| Wholesale arbitrage | Buying cheap power and selling it at a higher price | Yes, one day-ahead schedule |
| Balancing Mechanism | Changing output in real time at the system operator's request | No |
| Frequency response and reserve | Being ready to react within seconds or minutes | No |
| Capacity Market | Being available at times of system stress | No |
| Intraday re-trading and imbalance | Changing the plan after the auction | No |

In the year to April 2026 the typical two-hour battery received about £7.5k from the Capacity Market. Subtracting the other parts leaves about £21.9k for ancillary services such as frequency response [4].

**A real battery's "wholesale income" is not a clean measure of arbitrage.** Batteries choose between markets each half hour. They may buy energy in the wholesale market and deliver it through the Balancing Mechanism. The cost then appears under wholesale and the income somewhere else. That helps explain how the wholesale part can be negative in a month, and how the top battery in October 2026 could show £275k wholesale beside minus £131k in the Balancing Mechanism [10]. A simulated wholesale-only profit can be higher or lower than the published wholesale part without either being wrong.

**The simulation is also kinder than reality in some ways.** It assumes that:

- the full schedule always trades at the index price, with no bid rejected and no effect on the price;
- the battery is never broken or restricted by the grid;
- there are no trading, network, optimiser or financing costs.

Wear and energy losses are included, but as simple fixed assumptions.

**Modo's index is an estimate too.** Contracts are private, so it infers trades from the output schedule each battery submits. Volume with an hourly shape is priced at day-ahead auction averages, and the rest at a half-hourly intraday index. It excludes network charges and private contracts [12].

## Market index versus auction price

The project uses Elexon's Market Index Data (`APXMIDP`) as a stand-in for the day-ahead auction price. They are different things:

| | Day-ahead auction | Market index used here |
|---|---|---|
| When the price is set | One auction, the morning before | Many trades, close to delivery |
| How | Everyone gets the same clearing price | Volume-weighted average of trades |
| Shape | Smoother | More uneven, reacts to late news |

Auction and continuous-trading behaviour is described in [13]. Two older Elexon papers give the index rules [14], [17]:

- It averages half-hour, one-, two- and four-hour products, weighted by volume. Day-ahead auction trades have **zero weight**.
- Only trades made shortly before delivery count: 12 hours before gate closure at the time of the 2014 paper, which proposed cutting this to eight. A search excerpt of the 2023 review says eight.
- If too little is traded in a half hour (a 25 MWh threshold), price and volume are both reported as zero. So a zero price with zero volume means "no index", not free power. This project treats those half hours as missing.

The live version is 9.0 [18], but its full text was not read, so the exact current rules are not confirmed.

How much it matters:

- In two sampled months, the project's [data check](data-source-check.md) found correlations of **0.91 and 0.84** between the index and the auction price. The average absolute gaps were **£12 and £7 per MWh**.
- Battery profit depends on the *gap* between high and low prices, so small price differences can matter. Modo's average intraday price spread was wider than its day-ahead spread by 14% to 35% in the five months checked: November 2025 [15], February [5], April [6], June [16] and October 2026 [10].
- That suggests profits measured on the index may be **higher** than the same schedule would earn in the auction. This is an inference: Modo's intraday spread is not the same series as `APXMIDP`.
- There is an effect the other way. Late news moves the index after the 09:15 decision, which makes it harder to forecast than the auction price. The value of a better forecast could therefore differ too, in either direction.

Two months are a small sample. A firm answer needs licensed auction prices, which this project does not use or publish.

## Similar public work

| Work | What it does | How this project differs |
|---|---|---|
| [The Hidden Look-Ahead](https://arxiv.org/abs/2610.25389) (Alfalah, October 2026) | Audits when weather-model runs were really available before two GB auctions, using a commercial archive. In six of ten model set-ups, the naive "latest run" was not yet published on over 99% of days at one of the two auctions. It leaves the money value to later work | Uses free Elexon wind and demand forecasts with their publication times, and turns forecasts into battery decisions and pounds. It did **not** discover the timing problem, and it does not repeat the paper's audit |
| [Tempo](https://github.com/ernqiteng/Tempo) | The closest match: a GB battery of the same size (1 MW / 2 MWh), the same Elexon price index and a LightGBM forecast. Re-forecasts every 30 minutes. Reports 66% to 68% of perfect foresight over 100 test weeks, October 2024 to October 2026 | Takes one decision at 09:15 the day before, so it knows less. Has a separate development year, a longer test period and an explicit question about when not to trade |
| [GridTime](https://github.com/mintyfizz/gridtime) | Belgian grid data platform that stores every version of every value, so past knowledge can be replayed. Forecasts system imbalance, not battery profit | An analysis, not a data platform. Same principle: use only what was known at the time |
| [bess-revenue-stack](https://github.com/ibarapascal/bess-revenue-stack) | GB two-hour battery with a wholesale model. Reports about £45k per MW-year with perfect foresight before wear, and about £15k with real forecasts after wear, March 2024 to January 2026 | One cycle a day, publication-time checks, simple rules as rivals |
| [Hou and Bunn, 2024](https://ideas.repec.org/a/sae/enejou/v45y2024i4p179-194.html) | Academic comparison of three GB battery trading policies. Day-ahead spread trading looked most attractive for risk and return | Focuses on the value of the forecast and of waiting |
| [Forecast evaluation beyond RMSE and MAE](https://arxiv.org/html/2511.13616v1), 2025 | On German day-ahead data, usual error measures tracked battery profit poorly. Getting the daily price *shape* right tracked it well | Supports scoring forecasts in pounds as well as in error |

**Percentages of perfect foresight are not directly comparable between projects.** They change with decision time, efficiency, wear cost, cycle limit and test dates. Tempo, for example, assumes 90% efficiency and £20 wear per cycle. This project assumes 85% and £5 per MWh delivered.

As a rough scale only, Tempo's reported totals convert to about £46k per MW-year with perfect foresight and £31k with its linear-programme version (total divided by 700 days, times 365). They also use the market index, so they share its limitation.

## Data licence and attribution

Attribution used in this project:

> Contains BMRS data © Elexon Limited copyright and database right 2026.

- **The official [BMRS data licence page](https://www.elexon.co.uk/bsc/data/balancing-mechanism-reporting-agent/copyright-licence-bmrs-data/) could not be read.** It refused automated access, and no attempt was made to get around that. The permission to reuse and the exact wording are therefore **not confirmed at source**.
- The wording matches a [third-party API directory](https://apis.io/providers/elexon/), which says the data may be reused with attribution. That page is not a legal source.
- Search excerpts of an Elexon page show a *different* statement for data under the "Elexon Public Data Licence". It appears to cover other Elexon data, but this is also unconfirmed.
- **Before publishing, a person should open the licence page in a browser** and check the wording, the year and any limits on sharing raw data.
- Nord Pool and NESO auction prices are not included. They were used only for the private comparison above.

This is a plain reading of what was available, not legal advice.

## Sources

1. Modo Energy, [de-risking battery returns](https://modoenergy.com/research/gb-battery-energy-storage-derisking-returns-revenues-great-britain-offtake-ldes-p462-q3-2025), 29 October 2025
2. Modo Energy, [index method change](https://modoenergy.com/research/en/me-bess-gb-index-battery-energy-storage-product-release-december-2024), December 2024 (figure read in a search excerpt)
3. Modo Energy, [January 2026 revenues](https://modoenergy.com/research/en/me-bess-gb-revenues-january-2026-balancing-mechanism-wholesale-prices-gas-carbon)
4. Modo Energy, [how batteries make money](https://modoenergy.com/research/how-does-battery-energy-storage-make-money), 2026
5. Modo Energy, [February 2026 revenues](https://modoenergy.com/research/en/me-bess-gb-revenues-february-2026-wholesale-battery-energy-storage-balancing-mechanism)
6. Modo Energy, [April 2026 revenues](https://modoenergy.com/research/en/gb-bess-revenues-april-2026-balancing-mechanism-wholesale-negative-prices-solar-record)
7. Modo Energy, [May 2026 revenues](https://modoenergy.com/research/en/gb-bess-revenues-may-2026-balancing-mechanism-negative-wholesale-spreads-wind)
8. Modo Energy, [July 2026 revenues](https://modoenergy.com/research/en/gb-bess-revenues-july-2026-wholesale-record-balancing-mechanism-bid-volumes)
9. Modo Energy, [September 2026 revenues](https://modoenergy.com/research/en/gb-bess-revenues-september-2026-wholesale-record-gas-wind-spreads)
10. Modo Energy, [October 2026 revenues](https://modoenergy.com/research/en/gb-bess-revenues-october-2026-gas-prices-spreads-balancing-mechanism-mdo-mdb)
11. Edison Group, [Gresham House Energy Storage Fund](https://www.edisongroup.com/spark/gresham-house-energy-storage-fund-lse-grid-crosses-1gw-capacity-milestone/GB00BFX3K770/), 2026
12. Modo Energy, [GB index method](https://modoenergy.com/methodology/gb)
13. Modo Energy, [GB wholesale markets explained](https://modoenergy.com/research/en/wholesale-trading-markets-explainer-gb-n2ex-epex-dayahead-intraday)
14. Elexon, [Market Index Definition Statement review 2014](https://assets.elexon.co.uk/wp-content/uploads/2014/08/28164154/MIDS-review-2014-consultation.pdf). Eight-hour window: search excerpt of the [2023 review](https://elexon.co.uk/article/market-index-definition-statement-review-2023), whose page refused access
15. Modo Energy, [November 2025 revenues](https://modoenergy.com/research/me-bess-gb-battery-energy-storage-revenues-november-2025-balancing-mechanism-gas-wind)
16. Modo Energy, [June 2026 revenues](https://modoenergy.com/research/en/gb-bess-revenues-june-2026-wholesale-volatility-heatwave-negative-prices)
17. Elexon, [change paper CP1358](https://assets.elexon.co.uk/wp-content/uploads/2012/02/28170754/CP1358_ISG131_decision_paper.pdf), 2011
18. Elexon, [Market Index Definition Statement](https://bscdocs.elexon.co.uk/category-3-documents/market-index-definition-statement), version 9.0 (contents page only)
