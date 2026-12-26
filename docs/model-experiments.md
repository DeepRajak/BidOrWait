# Can the forecast be improved?

Short version: **not by enough to change the model.** One combination looks promising, but it does not clearly beat
the version of the model that earned the most in 2023. Full code and results: `notebooks/04b_model_experiments.ipynb`.
The figures below were copied from that notebook; if it is rerun and differs, the notebook is right.

## How it was tested

- Only 2022 and 2023 data were loaded. No row from 2024 onwards was read, so the test period played no part.
- Each month of 2023 was predicted by a model trained only on earlier data.
- Main score: what the 1 MW / 2 MWh battery would have earned over the 355 complete days of 2023. Second score: mean
  absolute error (MAE).
- Ranges come from resampling whole weeks 10,000 times. The *adjusted* ranges allow for testing many ideas at once.
- Rule for a change: the adjusted money range must be above zero **and** the error must not be higher, against
  whichever of the two existing targets earned more in 2023.

The two existing versions learn either the price itself (*raw*) or its difference from last week's level (*relative*).
All new ideas start from the relative version.

## Results for 2023

| Model | Money | MAE, £/MWh | Money against relative (adjusted 95% range) | Money against raw (adjusted 95% range) |
|---|---|---|---|---|
| More price history, averaged with ridge | £24,509 | 21.89 | +£1,027 (+£181 to +£1,874) | +£422 (-£548 to +£1,391) |
| **Raw target (existing)** | £24,088 | 26.05 | +£606 (-£218 to +£1,429) | - |
| Smaller trees (15 leaves) | £24,035 | 22.94 | +£553 (-£199 to +£1,304) | -£53 (-£1,003 to +£898) |
| LightGBM averaged with ridge | £23,889 | 23.82 | +£407 (-£507 to +£1,321) | -£198 (-£1,291 to +£894) |
| Scaled target | £23,888 | 20.73 | +£406 (-£481 to +£1,293) | -£200 (-£1,134 to +£734) |
| Fewer rounds (300) | £23,876 | 21.89 | +£394 (-£265 to +£1,054) | -£211 (-£1,096 to +£674) |
| More price history | £23,794 | 20.69 | +£312 (-£746 to +£1,370) | -£294 (-£1,445 to +£858) |
| Larger trees (63 leaves) | £23,793 | 22.39 | +£311 (-£243 to +£866) | -£294 (-£1,180 to +£591) |
| Ridge only | £23,485 | 28.27 | +£3 (-£1,068 to +£1,073) | -£603 (-£1,786 to +£581) |
| **Relative target (existing)** | £23,482 | 22.44 | - | -£606 (-£1,409 to +£198) |
| Squared error | £23,477 | 22.79 | -£5 (-£786 to +£776) | -£611 (-£1,531 to +£310) |
| Last 180 days only | £23,234 | 21.78 | -£248 (-£1,437 to +£941) | -£854 (-£2,167 to +£460) |

## What this says

- **Keep the current approach.** Nothing beats the raw target in money once luck is allowed for.
- **The best candidate** is more price history averaged with ridge. It clearly beats the relative version, in both
  halves of the year, but not the raw version. It would also add ten inputs and a second model to maintain.
- **Raw or relative is a close call.** Raw earned £606 more, which is within the adjusted noise range, while its error
  was 3.61 £/MWh higher. The choice should not be presented as a strong finding.
- **Lower error did not mean more money.** More price history cut the error the most, yet earned less than the raw
  target. The battery needs the right order of the half hours, not the exact price.
- **Luck matters.** Changing only the random seed of the relative model moved its money by +£339 and +£145. Its usual
  seed gave the lowest of the three results, so gains measured against it look a little too large: against the average
  of the three seeds, the best candidate gains £866 instead of £1,027.

## Limits

- One year (53 calendar weeks) is a small sample; a modest real gain could be missed.
- The ranges do not include random-seed luck and are slightly too narrow. They cover only the ideas listed.
- The model to beat is the better of two on the same year, so its score is slightly flattering.
- 2023 followed the gas crisis and may not represent later years.
- Prices are the Elexon market index, a stand-in for the day-ahead auction price.

Contains BMRS data © Elexon Limited copyright and database right 2026.
