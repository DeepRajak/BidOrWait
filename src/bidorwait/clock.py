"""UK market time.

Timestamps are stored in UTC. A delivery day and its 30-minute "settlement periods"
follow the UK clock, so a day has 46, 48 or 50 periods.
"""
import datetime as dt
from zoneinfo import ZoneInfo

import pandas as pd

from .config import DECISION_TIME

LONDON = ZoneInfo("Europe/London")
UTC = dt.timezone.utc


def local_to_utc(day: dt.date, at: dt.time) -> dt.datetime:
    return dt.datetime.combine(day, at, LONDON).astimezone(UTC)


def cutoff_utc(delivery_day: dt.date, at: dt.time = DECISION_TIME) -> dt.datetime:
    """Latest moment information may be published and still be used for `delivery_day`."""
    return local_to_utc(delivery_day - dt.timedelta(days=1), at)


def periods_in_day(day: dt.date) -> int:
    seconds = (local_to_utc(day + dt.timedelta(days=1), dt.time()) - local_to_utc(day, dt.time())).total_seconds()
    return int(seconds // 1800)


def delivery_date(start_utc: pd.Series) -> pd.Series:
    return start_utc.dt.tz_convert(LONDON).dt.date


def day_grid(start: dt.date, end: dt.date) -> pd.DataFrame:
    """One row for every settlement period from `start` to `end`, inclusive."""
    frames = []
    for offset in range((end - start).days + 1):
        day = start + dt.timedelta(days=offset)
        n = periods_in_day(day)
        starts = pd.date_range(local_to_utc(day, dt.time()), periods=n, freq="30min")
        frames.append(pd.DataFrame({"date": day, "period": range(1, n + 1), "start_utc": starts}))
    grid = pd.concat(frames, ignore_index=True)
    grid["start_utc"] = grid["start_utc"].dt.as_unit("us")
    grid["local_time"] = grid["start_utc"].dt.tz_convert(LONDON).dt.strftime("%H:%M")
    return grid
