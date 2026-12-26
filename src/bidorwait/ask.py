"""Ask the results a question in plain English: a local language model writes SQL, guardrails check it, DuckDB runs it.

The model never sees the data and never writes a number. It only writes the query, which is always shown.
"""
import datetime as dt
import decimal
import hashlib
import json
import re
import threading
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from . import config

MODEL = "qwen3:4b"
OLLAMA_URL = "http://localhost:11434"
OPTIONS = {"temperature": 0, "seed": 0, "num_ctx": 4096, "num_predict": 800}
ROW_LIMIT = 200
QUERY_SECONDS = 20
REFUSAL = "CANNOT ANSWER"
# This build of qwen3:4b reasons out loud even with "think" off, and ran out of room before writing any SQL. Ollama
# holds the reply to this shape: it must start with the query or the refusal, and cannot hold a second statement.
REPLY_SHAPE = {"type": "object", "required": ["reply"], "properties": {"reply": {
    "type": "string", "pattern": rf'^(SELECT |WITH |{REFUSAL}: )[ !#-:<-\[\]-~]*$'}}}

SCHEMA = """
CREATE TABLE daily_results (      -- one row per delivery day and strategy, from 2023-01-01
  date DATE,
  strategy VARCHAR,               -- see strategies.strategy
  value_gbp DOUBLE,               -- actual profit that day, GBP
  expected_gbp DOUBLE,            -- profit expected when deciding; NULL for 'Fixed clock rule'
  mwh_delivered DOUBLE,           -- energy discharged that day, MWh
  sample VARCHAR                  -- 'development' = 2023, 'test' = 2024-01-01 onwards
);
CREATE TABLE half_hourly (        -- one row per half hour, LightGBM strategy only, from 2023-01-01
  date DATE,
  period INTEGER,                 -- settlement period, 1 to 50
  local_time VARCHAR,             -- UK clock time at the start, 'HH:MM'
  price DOUBLE,                   -- actual market price, GBP per MWh
  f_lightgbm DOUBLE,              -- price forecast made the day before
  low DOUBLE,                     -- low price estimate
  high DOUBLE,                    -- high price estimate
  demand_mw DOUBLE,               -- forecast national demand
  wind_mw DOUBLE,                 -- forecast wind generation
  charge_mw DOUBLE,               -- power bought
  discharge_mw DOUBLE,            -- power sold
  stored_mwh DOUBLE               -- energy in the battery at the end
);
CREATE TABLE strategies (
  strategy VARCHAR,               -- 'Fixed clock rule', 'Copy last week', '28-day average', 'Linear model', 'LightGBM', 'LightGBM cautious', 'Perfect hindsight'
  sort_order INTEGER              -- display order
);
CREATE TABLE sensitivity (        -- test-period result under other battery assumptions
  efficiency DOUBLE,              -- round trip, 0.80 to 0.90
  wear_gbp DOUBLE,                -- wear cost, GBP per MWh delivered
  max_cycles DOUBLE,              -- cycles allowed per day, 1 or 2
  strategy VARCHAR,               -- '28-day average', 'LightGBM', 'Perfect hindsight'
  gbp_per_year DOUBLE
);
CREATE TABLE forecast_value (     -- test-period difference between two strategies
  comparison VARCHAR,             -- for example 'LightGBM minus Copy last week'
  gbp_per_mw_year DOUBLE,
  low_95 DOUBLE,
  high_95 DOUBLE,
  reliable VARCHAR                -- 'yes' or 'no'
);
CREATE TABLE forecast_accuracy (  -- one row per month and forecast
  month DATE,                     -- first day of the month
  mae DOUBLE,                     -- mean absolute error, GBP per MWh
  inside_range DOUBLE,            -- share (0 to 1) of prices inside the range; LightGBM rows only
  strategy VARCHAR                -- 'Copy last week', '28-day average', 'Linear model', 'LightGBM'
);
CREATE TABLE forward_log (        -- live forecasts, one row per delivery day
  delivery_date DATE,
  generated_at_utc TIMESTAMP,
  status VARCHAR,                 -- 'pre_auction' or 'after_auction'
  model_version VARCHAR,
  expected_gbp DOUBLE,
  realised_gbp DOUBLE,            -- NULL until scored
  last_week_gbp DOUBLE,
  avg28_gbp DOUBLE,
  fixed_rule_gbp DOUBLE,
  perfect_gbp DOUBLE,
  scored_at_utc TIMESTAMP
);
""".strip()

DEFINITIONS = """
Metric definitions used in this project:
- Yearly value (GBP per MW per year): average value_gbp per day times 365. The battery is 1 MW.
- Ceiling: the 'Perfect hindsight' strategy. Share of the ceiling (%): 100 * total value_gbp of a strategy / total value_gbp of 'Perfect hindsight' over the same days.
- Losing day: value_gbp < -0.005.
- Waited (idle) day: mwh_delivered < 0.001. Every other day is a traded day.
- Realised share (%): 100 * total value_gbp / total expected_gbp, traded days only.
- Range coverage (%): 100 * share of half hours where price is between low and high, both included.
- Forecast error (MAE): average absolute difference between forecast and actual price over half hours.
- Base case battery: efficiency 0.85, wear_gbp 5, max_cycles 1.
- Genuine forward test: forward_log rows with status 'pre_auction' only.
""".strip()

INSTRUCTIONS = f"""You translate questions about a simulated battery on the GB power market into DuckDB SQL.
Reply with exactly one SELECT statement (it may start with WITH) and nothing else.
Use only the tables and columns below. Return only the columns the question asks for. Do not round.
If the tables do not contain the information needed, reply instead with: {REFUSAL}: followed by a short reason."""

CONDITIONS = {
    "schema only": f"{INSTRUCTIONS}\n\n{SCHEMA}",
    "schema + definitions": f"{INSTRUCTIONS}\n\n{SCHEMA}\n\n{DEFINITIONS}",
}


# ---------------------------------------------------------------- database

def connect(tables: Path = config.TABLES, forward: Path = config.FORWARD) -> duckdb.DuckDBPyConnection:
    """Load the CSV files into memory, then switch off file and network access for good."""
    connection = duckdb.connect(config={"python_enable_replacements": "false", "memory_limit": "400MB", "threads": "2"})
    connection.execute(SCHEMA)
    for name in table_names():
        path = (forward if name == "forward_log" else tables) / f"{name}.csv"
        if name == "forward_log" and not path.exists():
            continue   # the live test may not have started: an empty table is the truth
        columns = [row[0] for row in connection.execute(f"DESCRIBE {name}").fetchall()]
        values = ", ".join(f"NULLIF({column}, '')" for column in columns)
        connection.execute(f"INSERT INTO {name} SELECT {values} FROM read_csv(?, header = true, all_varchar = true)",
                           [str(path)])
    for setting in ("autoinstall_known_extensions", "autoload_known_extensions", "enable_external_access"):
        connection.execute(f"SET {setting} = false")
    connection.execute("SET lock_configuration = true")   # nothing can switch them back on
    return connection


def table_names() -> list[str]:
    return re.findall(r"CREATE TABLE (\w+)", SCHEMA)


# ---------------------------------------------------------------- guardrails

class Blocked(ValueError):
    """The generated SQL broke a rule and was not run."""


QUERY_NODES = {"SELECT_NODE", "SET_OPERATION_NODE", "RECURSIVE_CTE_NODE", "CTE_NODE"}
TABLE_FUNCTIONS = {"range", "generate_series", "unnest"}
FORBIDDEN_FUNCTIONS = re.compile(r"^(current_setting|getenv|getvariable|duckdb_.*|pragma_.*|read_.*|query|query_table|glob)$")


def check(connection, sql: str) -> str:
    """Return the statement if it is one plain read of the known tables, otherwise raise Blocked."""
    try:
        statements = connection.extract_statements(sql)
    except duckdb.Error as error:
        raise Blocked(f"not valid SQL: {first_line(error)}") from error
    if len(statements) != 1:
        raise Blocked(f"exactly one statement is allowed, found {len(statements)}")
    query = statements[0].query.strip().rstrip(";").strip()
    bare = re.sub(r"\A(\s+|--[^\n]*(\n|\Z)|/\*.*?\*/)+", "", query, flags=re.S)
    if not re.match(r"(select|with)\b", bare, flags=re.I):
        raise Blocked("only SELECT or WITH queries are allowed")
    tree = json.loads(connection.execute("SELECT json_serialize_sql(?::VARCHAR)", [query]).fetchone()[0])
    if tree["error"]:
        raise Blocked("only SELECT or WITH queries are allowed")

    # Walk the parsed query. Its text alone is not enough: DuckDB 2 accepts INSERT inside WITH and calls it a SELECT.
    nodes, known = list(walk(tree["statements"])), set(table_names())
    for node in nodes:
        known |= {entry["key"].lower() for entry in (node.get("cte_map") or {}).get("map", [])}
        known |= {str(node.get("cte_name") or "").lower()}
    for node in nodes:
        kind = str(node.get("type", ""))
        if kind.endswith("_NODE") and kind not in QUERY_NODES:
            raise Blocked("only SELECT or WITH queries are allowed")
        if kind == "BASE_TABLE":
            if node["table_name"].lower() not in known or node["schema_name"].lower() not in ("", "main") or node["catalog_name"]:
                raise Blocked(f"unknown table: {node['table_name']}")
        if kind == "SHOW_REF":
            raise Blocked("only SELECT or WITH queries are allowed")
        if kind == "TABLE_FUNCTION" and node["function"]["function_name"].lower() not in TABLE_FUNCTIONS:
            raise Blocked(f"table function not allowed: {node['function']['function_name']}")
        if FORBIDDEN_FUNCTIONS.match(str(node.get("function_name", "")).lower()):
            raise Blocked(f"function not allowed: {node['function_name']}")
    return query


def walk(value):
    if isinstance(value, dict):
        yield value
        value = value.values()
    elif not isinstance(value, list):
        return
    for item in value:
        yield from walk(item)


def run_sql(connection, sql: str, limit: int = ROW_LIMIT) -> tuple[pd.DataFrame, bool]:
    """Check and run a query. Returns at most `limit` rows and whether more were available."""
    query = check(connection, sql)
    timer = threading.Timer(QUERY_SECONDS, connection.interrupt)
    timer.start()
    try:
        cursor = connection.execute(f"SELECT * FROM (\n{query}\n) LIMIT {limit + 1}")
        columns, rows = [item[0] for item in cursor.description], cursor.fetchall()
    finally:
        timer.cancel()
    return pd.DataFrame(rows[:limit], columns=columns, dtype=object), len(rows) > limit


def first_line(error) -> str:
    return str(error).strip().splitlines()[0]


# ---------------------------------------------------------------- language model

class ModelUnavailable(RuntimeError):
    """Ollama gave no usable reply. Never counted as a wrong answer: the evaluation stops instead."""


def call_ollama(system: str, question: str, timeout: float = 900) -> dict:
    body = {"model": MODEL, "stream": False, "think": False, "format": REPLY_SHAPE, "options": OPTIONS,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": question}]}
    request = urllib.request.Request(f"{OLLAMA_URL}/api/chat", json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            reply = json.load(response)
        finished, text = reply.get("done_reason") != "length", reply["message"]["content"]
        if finished:   # a reply cut off part way is not valid JSON; it is kept as it is and counted as unfinished
            text = json.loads(text)["reply"]
        return {"reply": text, "seconds": round(time.perf_counter() - started, 1), "finished": finished}
    except (OSError, ValueError, KeyError) as error:
        raise ModelUnavailable(f"no usable reply from Ollama ({type(error).__name__}: {error}). "
                               f"Start Ollama and run: ollama pull {MODEL}") from error


class SavedAnswers:
    """Keep each raw model reply on disk, so an interrupted run resumes and a rerun is repeatable.

    The key covers everything sent to the model, so changing a prompt, setting or question asks again.
    Only the model's text is saved. The SQL is always checked, run and scored afresh on the current data.
    """

    def __init__(self, path: Path, ask_model=call_ollama):
        self.path, self.ask_model, self.saved = Path(path), ask_model, {}
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    entry = json.loads(line)
                    self.saved[entry["key"]] = entry

    def __call__(self, system: str, question: str) -> dict:
        key = hashlib.sha256(json.dumps([MODEL, OPTIONS, REPLY_SHAPE, system, question]).encode()).hexdigest()[:16]
        if key not in self.saved:
            entry = {"key": key, "model": MODEL, "question": question, **self.ask_model(system, question)}
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry) + "\n")
            self.saved[key] = entry
        return self.saved[key]


def read_reply(text: str) -> tuple[str | None, str | None]:
    """Split a raw reply into (sql, refusal reason). Exactly one of them is set."""
    text = re.sub(r"\A.*</think>", "", text, flags=re.S).strip()
    refusal = re.match(rf"[\s`*\"']*{REFUSAL}\b[\s:.*`\"']*(.*)", text, flags=re.S | re.I)
    if refusal:
        return None, refusal.group(1).strip(" `*\n") or "no reason given"
    fenced = re.findall(r"```(?:\w+)?\s*\n?(.*?)```", text, flags=re.S)
    return (fenced[-1] if fenced else text).strip(), None


@dataclass
class Answer:
    question: str
    sql: str | None = None
    refusal: str | None = None
    error: str | None = None        # blocked by a guardrail, or failed when run
    table: pd.DataFrame | None = None
    truncated: bool = False
    seconds: float = 0.0

    @property
    def outcome(self) -> str:
        return "refused" if self.refusal else "error" if self.error else "answered"


def ask(connection, question: str, model=call_ollama, condition: str = "schema + definitions") -> Answer:
    reply = model(CONDITIONS[condition], question)
    answer = Answer(question, seconds=reply["seconds"])
    if not reply["finished"]:   # half a reply is neither a query nor a refusal; show it without its wrapper
        answer.sql = re.sub(r'\A\s*\{\s*"reply"\s*:\s*"', "", reply["reply"])
        answer.error = "the model ran out of space before finishing its reply"
        return answer
    answer.sql, answer.refusal = read_reply(reply["reply"])
    if answer.refusal:
        return answer
    try:
        answer.table, answer.truncated = run_sql(connection, answer.sql)
    except (Blocked, duckdb.Error) as error:
        answer.error = f"{type(error).__name__}: {first_line(error)}"
    return answer


# ---------------------------------------------------------------- evaluation

def same_result(gold: pd.DataFrame, given: pd.DataFrame, ordered: bool = False) -> bool:
    """Do two results hold the same rows? Column names, column order and extra columns do not matter."""
    if len(gold) != len(given) or gold.shape[1] > given.shape[1]:
        return False
    left = [[plain(v) for v in row] for row in gold.itertuples(index=False, name=None)]
    right = [[plain(v) for v in row] for row in given.itertuples(index=False, name=None)]

    def rows_match(columns) -> bool:
        width = len(columns)
        remaining = [[row[c] for c in columns] for row in right]
        for position, row in enumerate(left):
            candidates = [position] if ordered else range(len(remaining))
            hit = next((i for i in candidates if remaining[i] is not None
                        and all(close(a, b) for a, b in zip(row[:width], remaining[i]))), None)
            if hit is None:
                return False
            remaining[hit] = None
        return True

    def search(columns) -> bool:   # try to pair every gold column with a different given column
        if len(columns) == gold.shape[1]:
            return True
        return any(rows_match([*columns, c]) and search([*columns, c])
                   for c in range(given.shape[1]) if c not in columns)

    return search([])


def plain(value):
    """Reduce a database value to None, a float or lower-case text."""
    if value is None or value is pd.NaT or (isinstance(value, float) and np.isnan(value)):
        return None
    if isinstance(value, (bool, int, float, decimal.Decimal, np.number)):
        return float(value)
    if isinstance(value, dt.datetime) and value.time() == dt.time():
        value = value.date()
    text = str(value).strip().lower()
    try:
        return float(text)
    except ValueError:
        return text.removesuffix(" 00:00:00")


def close(a, b) -> bool:
    """Equal text, or numbers that differ by no more than rounding to two decimals would explain."""
    if isinstance(a, float) and isinstance(b, float):
        return a == b or abs(a - b) <= max(0.0051, 1e-5 * abs(a))
    return a == b


def load_questions(path: Path = config.ROOT / "evaluation" / "questions.json") -> list[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def evaluate(connection, questions: list[dict], model, condition: str) -> pd.DataFrame:
    """Ask every question once. A question with no gold SQL is correct only if the model refuses."""
    rows = []
    for item in questions:
        answer = ask(connection, item["question"], model, condition)
        if item["gold_sql"] is None:
            correct, problem = answer.outcome == "refused", "answered although the data cannot"
        else:
            gold, too_long = run_sql(connection, item["gold_sql"])
            if gold.empty or too_long or gold.isna().any(axis=None):
                raise ValueError(f"question {item['id']}: the reference query gives no usable answer on this data")
            correct = answer.outcome == "answered" and not answer.truncated and same_result(gold, answer.table, item["ordered"])
            problem = {"refused": "refused although the data can answer", "error": answer.error,
                       "answered": "wrong result"}[answer.outcome]
        rows.append({"condition": condition, "id": item["id"], "level": item["level"], "question": item["question"],
                     "correct": bool(correct), "outcome": answer.outcome, "problem": "" if correct else problem,
                     "sql": answer.sql or "", "refusal": answer.refusal or "", "seconds": answer.seconds})
    return pd.DataFrame(rows)


def wilson(correct: int, total: int, z: float = 1.959964) -> tuple[float, float]:
    """95% interval for a proportion; behaves sensibly for small samples and for 0% or 100%."""
    if total == 0:
        return 0.0, 1.0
    share, spread = correct / total, z * z / total
    centre = (share + spread / 2) / (1 + spread)
    half = z * np.sqrt(share * (1 - share) / total + spread / (4 * total)) / (1 + spread)
    return max(0.0, float(centre - half)), min(1.0, float(centre + half))


def score(results: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    table = results.groupby(by, sort=False)["correct"].agg(correct="sum", questions="size").reset_index()
    table["accuracy"] = table["correct"] / table["questions"]
    table[["low_95", "high_95"]] = [wilson(c, n) for c, n in zip(table["correct"], table["questions"])]
    return table
