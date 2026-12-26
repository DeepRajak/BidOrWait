"""Small client for the public Elexon Insights API (no key needed).

Contains BMRS data (c) Elexon Limited copyright and database right.
"""
import datetime as dt
import time

import pandas as pd
import requests

BASE = "https://data.elexon.co.uk/bmrs/api/v1"


def _stamp(moment: dt.datetime) -> str:
    return moment.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


def _utc(column: pd.Series) -> pd.Series:
    return pd.to_datetime(column, utc=True, format="ISO8601").dt.as_unit("us")


class ElexonClient:
    def __init__(self, retries: int = 5, timeout: int = 180):
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "bidorwait-portfolio/0.1", "Accept": "application/json"})
        self.retries = retries
        self.timeout = timeout

    def _get(self, path: str, params: dict) -> list:
        for attempt in range(self.retries):
            try:
                response = self.session.get(BASE + path, params=params, timeout=self.timeout)
                if response.status_code == 200:
                    body = response.json()
                    return body["data"] if isinstance(body, dict) else body
                if response.status_code not in (429, 500, 502, 503, 504):
                    response.raise_for_status()
            except (requests.ConnectionError, requests.Timeout):
                pass
            time.sleep(2 ** attempt)
        raise RuntimeError(f"Elexon request failed after {self.retries} tries: {path} {params}")

    def market_price(self, start: dt.datetime, end: dt.datetime) -> pd.DataFrame:
        """APX market index price, one row per half hour (GBP per MWh)."""
        rows = self._get("/datasets/MID/stream", {"from": _stamp(start), "to": _stamp(end), "dataProviders": "APXMIDP"})
        columns = ["start_utc", "date", "period", "price", "volume"]
        if not rows:
            return pd.DataFrame(columns=columns)
        frame = pd.DataFrame(rows).rename(columns={"startTime": "start_utc", "settlementDate": "date", "settlementPeriod": "period"})
        frame["start_utc"] = _utc(frame["start_utc"])
        frame["date"] = pd.to_datetime(frame["date"]).dt.date
        return frame[columns]

    def demand_publications(self, publish_from: dt.datetime, publish_to: dt.datetime) -> pd.DataFrame:
        """Every national demand forecast (NDF) published in the window."""
        rows = self._get("/datasets/NDF/stream", {"publishDateTimeFrom": _stamp(publish_from), "publishDateTimeTo": _stamp(publish_to)})
        columns = ["publish_time", "start_utc", "demand_mw"]
        if not rows:
            return pd.DataFrame(columns=columns)
        frame = pd.DataFrame(rows)
        frame = frame[frame["boundary"] == "N"].rename(columns={"publishTime": "publish_time", "startTime": "start_utc", "demand": "demand_mw"})
        frame["publish_time"] = _utc(frame["publish_time"])
        frame["start_utc"] = _utc(frame["start_utc"])
        return frame[columns].reset_index(drop=True)

    def wind_publications(self, publish_from: dt.datetime, publish_to: dt.datetime) -> pd.DataFrame:
        """Every hourly wind generation forecast (WINDFOR) published in the window."""
        rows = self._get("/datasets/WINDFOR/stream", {"publishDateTimeFrom": _stamp(publish_from), "publishDateTimeTo": _stamp(publish_to)})
        columns = ["publish_time", "start_utc", "wind_mw"]
        if not rows:
            return pd.DataFrame(columns=columns)
        frame = pd.DataFrame(rows).rename(columns={"publishTime": "publish_time", "startTime": "start_utc", "generation": "wind_mw"})
        frame["publish_time"] = _utc(frame["publish_time"])
        frame["start_utc"] = _utc(frame["start_utc"])
        return frame[columns]
