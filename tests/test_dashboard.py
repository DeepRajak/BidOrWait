"""The web dashboard shows the published figures, and every page draws."""
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app"
sys.path.insert(0, str(APP))

import dashboard_data as data  # noqa: E402

SUMMARY = json.loads((ROOT / "outputs" / "tables" / "summary.json").read_text(encoding="utf-8"))
TABLES = data.load()


def test_strategy_figures_match_the_published_results():
    results = data.strategy_table(TABLES["daily"], list(TABLES["strategies"]["strategy"]))
    for name, published in SUMMARY["results_test"].items():
        assert results.loc[name, "per_year"] == pytest.approx(published["£ per MW per year"], abs=0.01)
        assert results.loc[name, "share"] == pytest.approx(published["share of ceiling"], abs=1e-4)
        assert results.loc[name, "lost_days"] == pytest.approx(published["days that lost money"], abs=1e-4)
    assert data.days_scored(TABLES["daily"]) == SUMMARY["test_days"]


def test_money_earned_so_far_ends_at_the_total():
    monthly = data.cumulative_by_month(TABLES["daily"])
    daily = TABLES["daily"]
    total = daily[daily["sample"] == "test"].groupby("strategy")["value_gbp"].sum()
    last = monthly.sort_values("month").groupby("strategy")["value"].last()
    pd.testing.assert_series_equal(last, total, check_names=False)


def test_the_repeated_hour_is_marked_when_clocks_go_back():
    day = data.one_day(TABLES["half_hours"], pd.Timestamp("2024-10-27"))
    assert len(day) == 50
    assert day["time"].is_unique
    assert list(day["time"].iloc[2:6]) == ["01:00", "01:30", "01:00 again", "01:30 again"]


def test_assumption_grid_keeps_every_row_and_column():
    for cycles in (1, 2):
        value, lead = data.sensitivity_grid(TABLES["sensitivity"], cycles)
        assert value.shape == lead.shape
        assert value.notna().sum().sum() >= 1
    value, _ = data.sensitivity_grid(TABLES["sensitivity"], 1)
    assert value.loc[0.85, 5.0] == pytest.approx(SUMMARY["results_test"]["LightGBM"]["£ per MW per year"], abs=0.01)


def test_live_totals_count_only_decisions_made_in_time():
    log = pd.DataFrame({
        "status": ["pre_auction", "pre_auction", "late"],
        "realised_gbp": [100.0, None, 500.0],
        "avg28_gbp": [90.0, None, 10.0],
    })
    assert data.live_figures(log) == {"decisions": 2, "scored": 1, "earned": 100.0, "gain": 10.0}


def draw(app_folder: str, name: str):
    import sys

    sys.path.insert(0, app_folder)
    import views

    getattr(views, name)()


@pytest.mark.parametrize("name", ["summary", "forecast", "day", "assumptions", "live"])
def test_every_page_draws(name):
    testing = pytest.importorskip("streamlit.testing.v1")
    page = testing.AppTest.from_function(draw, args=(str(APP), name), default_timeout=60).run()
    assert not page.exception
    assert page.header


def test_the_app_starts():
    testing = pytest.importorskip("streamlit.testing.v1")
    app = testing.AppTest.from_file(str(APP / "dashboard.py"), default_timeout=60).run()
    assert not app.exception
    assert app.metric[0].value == "£24,881"
