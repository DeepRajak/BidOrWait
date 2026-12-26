"""Decide tomorrow's battery schedule before the auction, log it, and score earlier days.

Needs only the files in models/ and the public Elexon API, so it runs on a fresh checkout.
    python scripts/daily_forward_test.py [--wait-minutes 60]
"""
import argparse
import datetime as dt
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from bidorwait import config, live
from bidorwait.battery import Battery
from bidorwait.clock import UTC, cutoff_utc
from bidorwait.elexon import ElexonClient


def decide(client: ElexonClient, battery: Battery) -> None:
    day = live.tomorrow(dt.datetime.now(UTC))
    live.check_not_logged(config.FORWARD, day)
    live.check_time(day, dt.datetime.now(UTC))
    boosters, meta = live.load_models(config.MODELS)
    if dt.date.fromisoformat(meta["training_end"]) > day - dt.timedelta(days=2):
        raise RuntimeError("The model was trained on prices not known at the decision time")
    holidays = {dt.date.fromisoformat(date) for date in meta["bank_holidays"]}
    table = live.features_for(day, client, holidays)
    plan, expected = live.make_schedule(table, boosters, meta, battery)
    row = live.record(config.FORWARD, day, plan, expected, meta["version"])
    print(f"logged {day}: expected £{expected:.2f}, {row['status']}, {row['generated_at_utc']}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wait-minutes", type=float, default=0,
                        help="if started early, wait up to this long for 09:15 UK time")
    wait_limit = parser.parse_args().wait_minutes * 60
    now = dt.datetime.now(UTC)
    early = (cutoff_utc(live.tomorrow(now)) - now).total_seconds()
    if 0 < early <= wait_limit:
        print(f"waiting {early / 60:.0f} minutes for 09:15 UK time", flush=True)
        time.sleep(early + 1)

    client, battery = ElexonClient(), Battery()
    try:
        decide(client, battery)
    except live.Refused as reason:
        print(f"no new decision: {reason}")
    finally:
        print("scored:", ", ".join(live.score(config.FORWARD, client, battery)) or "nothing new")


if __name__ == "__main__":
    main()
