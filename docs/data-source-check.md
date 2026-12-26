# Data, licence and timing check (24 December 2026)

Done before the build. **Verdict: the project can be built, but the price source and the wind forecast source first
planned had to change.**

## What must change

| Problem found | What to do |
|---|---|
| NESO's wind forecast history cannot show what was known in time. In 2026, **0 of 17,503 rows** are stamped before the decision time | Use Elexon's forecast versions instead |
| Nord Pool auction prices likely cannot be republished | Publish with Elexon's market price; keep auction prices private |
| Elexon's ready-made demand endpoint returned only 8 of 48 half-hours at decision time | Read the raw `NDF` dataset and keep the latest value per period |
| The day-ahead auction adds 30-minute products from [6 April 2027](https://support.nordpoolgroup.com/support/solutions/articles/8000130426-preparing-for-upcoming-changes-in-the-n2ex-market) | Make the loader handle both resolutions |

## Data results

| Check | Result |
|---|---|
| Elexon API access | Works with no key. No rate-limit response in several hundred calls |
| Elexon market price (`APXMIDP`), 1 Jan 2022 to 23 Dec 2026 | 1,808 of 1,818 days complete. The 10 short days are all before May 2024. 56 half-hours have zero traded volume: treat as missing |
| Elexon's other price series (`N2EXMIDP`) | All zeros on every sampled day. Do not use |
| Wind forecast as known at 09:15 UK the day before | Complete on all 70 days tested (one a month 2022-2026, plus 10 clock-change days). Hourly |
| Demand forecast, same test, from raw `NDF` | Complete on all 70 days, including 46 and 50 period days |
| Demand forecast before 2022 | Missing in 2019-2020, patchy in 2021. Start at 2022 |
| NESO auction price | 20 Sep 2021 to today, every day complete in 2022-2025. Hourly |
| NESO auction price time zone | Fits UTC best in both summer and winter, judged by comparison with Elexon prices. Not stated in the dataset notes |
| Elexon price as a stand-in for the auction price | Correlation 0.91 (July 2026) and 0.84 (February 2026). Average gap £12 and £7 per MWh. Close, not the same |

### NESO wind history: share of rows stamped before 09:15 the day before

| 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|
| 97% | 96% | 97% | 99.7% | 99.7% | 65% | 99% | 70% | **0%** |

It also has 384 duplicate rows. My guess is that the stamp records when a row was archived, not when it was published.

## Timing

- The auction closes at 09:50. [Nord Pool](https://support.nordpoolgroup.com/support/solutions/articles/8000088463-about-the-n2ex-day-ahead-auction) writes "GMT"; a [recent paper](https://arxiv.org/html/2610.25389) says UK clock time. A decision time of **09:15 UK time** is safe either way. In summer that is 08:15 UTC.
- Elexon timestamps are UTC. Convert before comparing.

## Licences

This is my reading, not legal advice.

| Source | Can you publish it? |
|---|---|
| Elexon data | Yes, with "Contains BMRS data © Elexon Limited copyright and database right [year]". **I could not open the [licence page](https://www.elexon.co.uk/bsc/data/balancing-mechanism-reporting-agent/copyright-licence-bmrs-data/)** (bot check), so this comes from a search excerpt. Open it once yourself |
| NESO data | Yes, with "Supported by National Energy SO Open Data" ([licence](https://www.neso.energy/data-portal/neso-open-licence)). It excludes third-party rights |
| Nord Pool prices (inside NESO's file) | Assume no. [Nord Pool](https://www.nordpoolgroup.com/en/services/power-market-data-services/faq/) requires a licence to share its data, including results derived from it. Whether NESO's licence overrides this is unclear |
| Open-Meteo | [Non-commercial only](https://open-meteo.com/en/terms). No longer needed |

## Prior work to cite

[The Hidden Look-Ahead](https://arxiv.org/html/2610.25389) (October 2026) measures this exact timing leakage in British power data, using a commercial vendor's archive. It shows the problem is real, and it means you cannot claim to have discovered it. Your angle: a running pipeline on free public data.

## Not tested

- The Elexon push feed, which needs your own free signup. Its [documentation](https://github.com/elexon-data/iris-clients) confirms messages last 3 days and passwords expire after 2 years.
- Forecast coverage on every single day (70 days were sampled).
- How punctual GitHub's scheduler is.

These results come from one-off live checks made before the build. They are not part of the pipeline.
