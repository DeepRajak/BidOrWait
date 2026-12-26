"""Paths and the fixed choices of the study."""
import datetime as dt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
TABLES = ROOT / "outputs" / "tables"
FIGURES = ROOT / "outputs" / "figures"
MODELS = ROOT / "models"
FORWARD = ROOT / "forward_log"

HISTORY_START = dt.date(2022, 1, 1)   # demand forecasts are patchy before this
DEV_START = dt.date(2023, 1, 1)       # 2023 is used to choose settings
TEST_START = dt.date(2024, 1, 1)      # 2024 onwards is only used to report results
DECISION_TIME = dt.time(9, 15)        # UK clock time, the day before delivery
AUCTION_CLOSE = dt.time(9, 50)        # UK day-ahead auction gate closure
ARRIVAL_MARGIN = dt.timedelta(minutes=10)  # a forecast stamped later than 09:05 may not be readable by 09:15
