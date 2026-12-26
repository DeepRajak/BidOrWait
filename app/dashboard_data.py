"""The figures behind each page of the web dashboard, read from the result files. No Streamlit here, so tests can use it."""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
TABLES = ROOT / "outputs" / "tables"
FORWARD_LOG = ROOT / "forward_log" / "forward_log.csv"
TEST_FROM = pd.Timestamp("2024-01-01")   # 2023 was used to choose settings, so it is not a fair test
CEILING = "Perfect hindsight"
MODELS = ["Copy last week", "28-day average", "Linear model", "LightGBM"]


def load() -> dict[str, pd.DataFrame]:
    """Every table the pages need."""
    return {
        "daily": pd.read_csv(TABLES / "daily_results.csv", parse_dates=["date"]),
        "accuracy": pd.read_csv(TABLES / "forecast_accuracy.csv", parse_dates=["month"]),
        "value": pd.read_csv(TABLES / "forecast_value.csv"),
        "half_hours": pd.read_csv(TABLES / "half_hourly.csv", parse_dates=["date"]),
        "sensitivity": pd.read_csv(TABLES / "sensitivity.csv"),
        "strategies": pd.read_csv(TABLES / "strategies.csv").sort_values("sort_order"),
        "log": pd.read_csv(FORWARD_LOG),
    }


def strategy_table(daily: pd.DataFrame, order: list[str]) -> pd.DataFrame:
    """One row per strategy: yearly value per MW (test period and 2023), share of the ceiling and share of loss days."""
    test = daily[daily["sample"] == "test"]
    total = test.groupby("strategy")["value_gbp"].sum()
    table = pd.DataFrame({
        "per_year": test.groupby("strategy")["value_gbp"].mean() * 365,
        "per_year_2023": daily[daily["sample"] == "development"].groupby("strategy")["value_gbp"].mean() * 365,
        "share": total / total[CEILING],
        "lost_days": (test["value_gbp"] < -0.005).groupby(test["strategy"]).mean(),
    })
    return table.reindex(order)


def days_scored(daily: pd.DataFrame) -> int:
    return daily.loc[daily["sample"] == "test", "date"].nunique()


def cumulative_by_month(daily: pd.DataFrame) -> pd.DataFrame:
    """Money earned since the start of the test period, to the end of each month, per strategy."""
    test = daily[daily["sample"] == "test"]
    month = test["date"].dt.to_period("M").dt.to_timestamp().rename("month")
    monthly = test.groupby(["strategy", month])["value_gbp"].sum()
    return monthly.groupby(level="strategy").cumsum().rename("value").reset_index()


def test_months(accuracy: pd.DataFrame) -> pd.DataFrame:
    return accuracy[accuracy["month"] >= TEST_FROM]


def average_errors(accuracy: pd.DataFrame) -> pd.Series:
    """Mean absolute error per model over the test months. Each month counts equally, as in the Power BI report."""
    return test_months(accuracy).groupby("strategy")["mae"].mean()


def share_inside_range(accuracy: pd.DataFrame) -> float:
    months = test_months(accuracy)
    return months.loc[months["strategy"] == "LightGBM", "inside_range"].mean()


def one_day(half_hours: pd.DataFrame, date: pd.Timestamp) -> pd.DataFrame:
    """The half hours of one delivery date. The hour that repeats when the clocks go back is marked 'again'."""
    day = half_hours[half_hours["date"] == date].sort_values("period").copy()
    repeated = day["local_time"].duplicated()
    day["time"] = day["local_time"].where(~repeated, day["local_time"] + " again")
    return day


def day_values(daily: pd.DataFrame, date: pd.Timestamp) -> dict[str, float]:
    """What the LightGBM plan expected and earned on one date, and what perfect hindsight would have earned."""
    rows = daily[daily["date"] == date].set_index("strategy")
    return {
        "expected": rows.loc["LightGBM", "expected_gbp"],
        "actual": rows.loc["LightGBM", "value_gbp"],
        "ceiling": rows.loc[CEILING, "value_gbp"],
    }


def sensitivity_grid(sensitivity: pd.DataFrame, cycles: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Efficiency by wear cost: LightGBM value per year, and its lead over the 28-day average."""
    rows = sensitivity[sensitivity["max_cycles"] == cycles]
    wide = rows.pivot_table(index=["efficiency", "wear_gbp"], columns="strategy", values="gbp_per_year")
    every = (sorted(sensitivity["efficiency"].unique()), sorted(sensitivity["wear_gbp"].unique()))

    def grid(column: pd.Series) -> pd.DataFrame:
        return column.unstack("wear_gbp").reindex(index=every[0], columns=every[1])

    return grid(wide["LightGBM"]), grid(wide["LightGBM"] - wide["28-day average"])


def live_figures(log: pd.DataFrame) -> dict:
    """Totals for the forward test. Only decisions made before the auction count."""
    in_time = log[log["status"] == "pre_auction"]
    scored = in_time.dropna(subset=["realised_gbp"])
    compared = scored.dropna(subset=["avg28_gbp"])
    return {
        "decisions": len(in_time),
        "scored": len(scored),
        "earned": scored["realised_gbp"].sum() if len(scored) else None,
        "gain": (compared["realised_gbp"] - compared["avg28_gbp"]).sum() if len(compared) else None,
    }
