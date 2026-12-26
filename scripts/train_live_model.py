"""Train the models used by the daily forward test and save them in models/.

Run after notebooks 1 and 2 have refreshed data/processed/model_table.parquet.
"""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from bidorwait import config, live

table = pd.read_parquet(config.PROCESSED / "model_table.parquet")
choice = config.PROCESSED / "model_choice.txt"      # written by notebook 4, chosen on 2023 only
relative = not (choice.exists() and choice.read_text(encoding="utf-8").strip() == "raw")
events = json.loads((config.RAW / "bank_holidays.json").read_text(encoding="utf-8"))["england-and-wales"]["events"]

meta = live.train(table, [event["date"] for event in events], config.MODELS, relative)
print({key: meta[key] for key in ("version", "training_end", "training_rows", "range_shift_gbp", "fixed_rule")})
