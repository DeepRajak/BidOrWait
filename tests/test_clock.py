import datetime as dt

from bidorwait import clock


def test_day_length_follows_the_uk_clock():
    assert clock.periods_in_day(dt.date(2026, 3, 29)) == 46   # clocks go forward
    assert clock.periods_in_day(dt.date(2026, 10, 25)) == 50  # clocks go back
    assert clock.periods_in_day(dt.date(2026, 6, 15)) == 48


def test_decision_time_is_uk_time_not_utc():
    assert clock.cutoff_utc(dt.date(2026, 1, 15)) == dt.datetime(2026, 1, 14, 9, 15, tzinfo=clock.UTC)
    assert clock.cutoff_utc(dt.date(2026, 7, 15)) == dt.datetime(2026, 7, 14, 8, 15, tzinfo=clock.UTC)


def test_grid_has_every_period_once():
    grid = clock.day_grid(dt.date(2026, 3, 28), dt.date(2026, 3, 30))
    assert len(grid) == 48 + 46 + 48
    assert grid["start_utc"].is_unique
    assert "01:00" not in set(grid.loc[grid["date"] == dt.date(2026, 3, 29), "local_time"])
