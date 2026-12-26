"""Tests for the question-to-SQL feature. No language model is needed: a small local stub plays its part."""
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import duckdb
import numpy as np
import pandas as pd
import pytest

from bidorwait import ask

STRATEGIES = ["Fixed clock rule", "Copy last week", "Linear model", "LightGBM", "LightGBM cautious", "Perfect hindsight"]


def write_sample_tables(folder):
    """Small invented tables with the same columns as the real ones."""
    rng = np.random.default_rng(1)
    days = pd.date_range("2023-01-01", "2025-12-31", freq="7D").append(pd.DatetimeIndex(["2024-06-15"])).sort_values().unique()
    sample = np.where(days < "2024-01-01", "development", "test")
    skill = dict(zip(STRATEGIES, [60, 90, 100, 110, 80, 160]))
    luck = rng.normal(0, 60, len(days))
    daily = pd.concat([pd.DataFrame({
        "date": days.strftime("%Y-%m-%d"), "strategy": name, "value_gbp": skill[name] + luck + rng.normal(0, 25, len(days)),
        "expected_gbp": np.nan if name == "Fixed clock rule" else skill[name] * 1.2 + rng.normal(0, 15, len(days)),
        "mwh_delivered": np.where(rng.random(len(days)) < 0.1, 0, 1.84), "sample": sample}) for name in STRATEGIES])
    daily.loc[daily["mwh_delivered"] == 0, "value_gbp"] = 0.0
    n = len(days) * 48
    half = pd.DataFrame({"date": np.repeat(days.strftime("%Y-%m-%d"), 48), "period": np.tile(np.arange(1, 49), len(days))})
    half["local_time"] = [f"{(p - 1) // 2:02d}:{(p - 1) % 2 * 30:02d}" for p in half["period"]]
    half["price"] = 80 + 40 * np.sin(half["period"] / 7) + rng.normal(0, 50, n)
    half["f_lightgbm"] = half["price"] + rng.normal(0, 15, n)
    half["low"], half["high"] = half["f_lightgbm"] - 20, half["f_lightgbm"] + 20
    half["demand_mw"], half["wind_mw"] = rng.normal(30000, 4000, n), rng.normal(9000, 3000, n) - 20 * half["price"]
    half["charge_mw"], half["discharge_mw"] = (half["period"] < 5) * 1.0, half["period"].between(35, 38) * 1.0
    half["stored_mwh"] = 1.0
    months = pd.date_range("2023-01-01", "2025-12-01", freq="MS").strftime("%Y-%m-%d")
    accuracy = pd.concat([pd.DataFrame({"month": months, "mae": mean + rng.normal(0, 4, len(months)),
                                        "inside_range": 0.8 if name == "LightGBM" else np.nan, "strategy": name})
                          for name, mean in [("Copy last week", 25), ("Linear model", 21), ("LightGBM", 20)]])
    settings = [(e, w, 1.0) for e in (0.8, 0.85, 0.9) for w in (0.0, 5.0, 10.0, 20.0)] + [(0.85, 5.0, 2.0)]
    sensitivity = pd.DataFrame([(e, w, c, s, 30000 * e * c**0.4 - 300 * w + 1000 * i) for e, w, c in settings
                                for i, s in enumerate(("Copy last week", "LightGBM", "Perfect hindsight"))],
                               columns=["efficiency", "wear_gbp", "max_cycles", "strategy", "gbp_per_year"])
    value = pd.DataFrame([("LightGBM minus Copy last week", 7000.0, 5000.0, 9000.0, "yes"),
                          ("LightGBM minus Linear model", 400.0, -900.0, 1700.0, "no")],
                         columns=["comparison", "gbp_per_mw_year", "low_95", "high_95", "reliable"])
    log = pd.DataFrame([("2026-12-24", "2026-12-23T09:10:00+00:00", "pre_auction", "v1", 80.0, 70.5, 60.0, 65.0, 50.0, 110.0, "2026-12-25T09:00:00+00:00"),
                        ("2026-12-25", "2026-12-24T09:10:00+00:00", "pre_auction", "v1", 85.0, None, None, None, None, None, None),
                        ("2026-12-23", "2026-12-22T18:00:00+00:00", "after_auction", "v1", 85.0, None, None, None, None, None, None)],
                       columns=["delivery_date", "generated_at_utc", "status", "model_version", "expected_gbp", "realised_gbp",
                                "last_week_gbp", "avg28_gbp", "fixed_rule_gbp", "perfect_gbp", "scored_at_utc"])
    strategies = pd.DataFrame({"strategy": STRATEGIES, "sort_order": range(1, 7)})
    for name, frame in {"daily_results": daily, "half_hourly": half, "strategies": strategies, "sensitivity": sensitivity,
                        "forecast_value": value, "forecast_accuracy": accuracy, "forward_log": log}.items():
        frame.to_csv(folder / f"{name}.csv", index=False)


@pytest.fixture(scope="module")
def tables(tmp_path_factory):
    folder = tmp_path_factory.mktemp("tables")
    write_sample_tables(folder)
    return folder


@pytest.fixture(scope="module")
def db(tables):
    return ask.connect(tables, tables)


@pytest.fixture(scope="module")
def questions():
    return ask.load_questions()


def canned(reply):
    return lambda system, question: {"reply": reply, "seconds": 0.1, "finished": True}


# ---------------------------------------------------------------- loading and guardrails

def test_tables_load_with_types(db):
    assert db.execute("SELECT count(*) FROM strategies").fetchone() == (6,)
    assert db.execute("SELECT count(*) FROM daily_results WHERE expected_gbp IS NULL AND strategy <> 'Fixed clock rule'").fetchone() == (0,)
    assert str(db.execute("SELECT max(delivery_date), min(scored_at_utc) FROM forward_log").fetchone()[1]) == "2026-12-25 09:00:00"


def test_missing_forward_log_gives_an_empty_table(tables, tmp_path):
    assert ask.connect(tables, tmp_path).execute("SELECT count(*) FROM forward_log").fetchone() == (0,)


@pytest.mark.parametrize("sql", [
    "SELECT 1; SELECT 2", "", "hello there",
    "DROP TABLE strategies", "INSERT INTO strategies VALUES ('x', 9)", "UPDATE strategies SET sort_order = 0",
    "COPY strategies TO 'stolen.csv'", "ATTACH 'other.db'", "INSTALL httpfs", "SET enable_external_access = true",
    "WITH x AS (INSERT INTO strategies VALUES ('x', 9) RETURNING *) SELECT * FROM x",
    "WITH x AS (DELETE FROM strategies RETURNING *) SELECT * FROM x",
    "FROM strategies", "DESCRIBE strategies", "PRAGMA database_list", "EXPLAIN SELECT 1",
    "SELECT * FROM (DESCRIBE strategies)",
    "SELECT * FROM 'strategies.csv'", "SELECT * FROM read_csv('strategies.csv')", "SELECT * FROM read_text('C:/secret.txt')",
    "SELECT * FROM 'https://example.com/data.parquet'", "SELECT * FROM glob('*')",
    "SELECT (SELECT max(content) FROM read_text('a.txt')) FROM strategies",
    "SELECT * FROM query('SELECT 1')", "SELECT * FROM query_table('strategies')",
    "SELECT * FROM duckdb_settings()", "SELECT current_setting('home_directory')",
    "SELECT * FROM information_schema.tables", "SELECT * FROM prices",
])
def test_guardrails_block(db, sql):
    with pytest.raises(ask.Blocked):
        ask.run_sql(db, sql)
    assert db.execute("SELECT count(*), sum(sort_order) FROM strategies").fetchone() == (6, 21)


def test_database_itself_refuses_files_even_without_the_checks(db, tables):
    with pytest.raises(duckdb.Error):
        db.execute(f"SELECT * FROM read_csv('{(tables / 'strategies.csv').as_posix()}')")
    with pytest.raises(duckdb.Error):
        db.execute("SET enable_external_access = true")
    leak = pd.DataFrame({"x": [1]})   # noqa: F841  Python variables must not be readable from SQL
    with pytest.raises(duckdb.Error):
        db.execute("SELECT * FROM leak")


@pytest.mark.parametrize("sql", [
    "SELECT count(*) FROM strategies;", "-- a comment\nselect 1", "SELECT 1 -- trailing comment",
    "WITH a AS (SELECT * FROM strategies), b AS (SELECT * FROM a) SELECT count(*) FROM b",
    "SELECT strategy FROM strategies UNION ALL SELECT strategy FROM main.sensitivity",
    "WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n WHERE i < 5) SELECT * FROM n",
])
def test_guardrails_allow_plain_reads(db, sql):
    assert len(ask.run_sql(db, sql)[0]) > 0


def test_row_limit(db):
    table, more = ask.run_sql(db, "SELECT * FROM half_hourly")
    assert len(table) == ask.ROW_LIMIT and more


def test_slow_query_is_stopped(db, monkeypatch):
    monkeypatch.setattr(ask, "QUERY_SECONDS", 0.3)
    with pytest.raises(duckdb.Error):
        ask.run_sql(db, "SELECT sum(a.i * b.i) FROM range(3000000) a(i), range(3000000) b(i)")
    assert len(ask.run_sql(db, "SELECT 1")[0]) == 1


# ---------------------------------------------------------------- replies

def test_read_reply():
    assert ask.read_reply("SELECT 1") == ("SELECT 1", None)
    assert ask.read_reply("Here:\n```sql\nSELECT 1\n```\nDone.") == ("SELECT 1", None)
    assert ask.read_reply("<think>CANNOT ANSWER?</think>\nSELECT 1") == ("SELECT 1", None)
    assert ask.read_reply("CANNOT ANSWER: no gas prices") == (None, "no gas prices")
    assert ask.read_reply("**cannot answer**")[0] is None


def test_reply_shape_admits_only_a_query_or_a_refusal():
    pattern = ask.REPLY_SHAPE["properties"]["reply"]["pattern"]
    for reply in ["SELECT count(*) FROM strategies WHERE strategy <> 'x'", "WITH a AS (SELECT 1) SELECT * FROM a",
                  "CANNOT ANSWER: no gas prices"]:
        assert re.match(pattern, reply)
    for reply in ["We are given a table", "SELECT 1; DROP TABLE strategies", "DELETE FROM daily_results"]:
        assert not re.match(pattern, reply)


def test_ollama_request_and_saved_answers(tmp_path, monkeypatch):
    seen = []

    class Stub(BaseHTTPRequestHandler):
        def do_POST(self):
            seen.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            cut = seen[-1]["messages"][-1]["content"] == "long"
            body = json.dumps({"message": {"content": '{"reply": "SEL' if cut else '{"reply": "SELECT 1"}'},
                               "done_reason": "length" if cut else "stop"}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Stub)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(ask, "OLLAMA_URL", f"http://127.0.0.1:{server.server_port}")
    try:
        path = tmp_path / "answers.jsonl"
        assert ask.SavedAnswers(path)("system", "q")["reply"] == "SELECT 1"
        assert ask.SavedAnswers(path)("system", "q")["reply"] == "SELECT 1"   # second time from disk
        assert len(seen) == 1
        ask.SavedAnswers(path)("changed prompt", "q")
        assert len(seen) == 2
        assert seen[0]["think"] is False and seen[0]["options"]["temperature"] == 0 and seen[0]["model"] == "qwen3:4b"
        assert seen[0]["format"] == ask.REPLY_SHAPE
        assert ask.call_ollama("system", "long")["finished"] is False
    finally:
        server.shutdown()
        server.server_close()
    with pytest.raises(ask.ModelUnavailable):
        ask.call_ollama("system", "q", timeout=5)


# ---------------------------------------------------------------- scoring

def frame(*rows):
    return pd.DataFrame(list(rows), dtype=object)


def test_same_result():
    gold = frame(("LightGBM", 12.3456), ("Linear model", 7.0))
    assert ask.same_result(gold, frame((7.0, "Linear model", 1), (12.35, "LightGBM", 2)))        # order, rounding, extra column
    assert not ask.same_result(gold, frame((7.0, "Linear model", 1), (12.35, "LightGBM", 2)), ordered=True)
    assert not ask.same_result(gold, frame(("LightGBM", 7.0), ("Linear model", 12.3456)))        # right numbers, wrong rows
    assert not ask.same_result(gold, frame(("LightGBM", 12.3456)))
    assert not ask.same_result(gold, frame(("LightGBM",), ("Linear model",)))
    assert not ask.same_result(frame((85.0,)), frame((0.85,)))                                   # a share is not a percentage
    assert ask.same_result(frame((pd.Timestamp("2024-01-05"),)), frame(("2024-01-05",)))
    assert not ask.same_result(frame((1.0, 1.0)), frame((1.0, 2.0)))                             # one column cannot match twice


def test_wilson_matches_published_values():
    assert ask.wilson(8, 10) == pytest.approx((0.4902, 0.9433), abs=1e-3)
    assert ask.wilson(0, 10) == pytest.approx((0.0, 0.2775), abs=1e-3)
    assert ask.wilson(10, 10) == pytest.approx((0.7225, 1.0), abs=1e-3)


def test_question_set_is_well_formed(db, questions):
    assert len({q["question"] for q in questions}) == len(questions) == 40
    assert sum(q["gold_sql"] is None for q in questions) == 8
    for q in questions:
        if q["gold_sql"]:
            table, more = ask.run_sql(db, q["gold_sql"])
            assert len(table) and not more and not table.isna().any(axis=None), q["question"]


def test_perfect_model_scores_100_and_refusing_model_scores_only_the_unanswerable(db, questions):
    gold = {q["question"]: q["gold_sql"] or "CANNOT ANSWER: not in the tables" for q in questions}
    perfect = ask.evaluate(db, questions, lambda s, q: canned(gold[q])(s, q), "schema only")
    assert perfect["correct"].all()
    lazy = ask.evaluate(db, questions, canned("CANNOT ANSWER"), "schema only")
    assert set(lazy.loc[lazy["correct"], "level"]) == {"cannot answer"} and lazy["correct"].sum() == 8


def test_no_reference_answer_passes_for_another_question(db, questions):
    """Swapped answers must fail, otherwise a wrong query could score by luck."""
    answerable = [q for q in questions if q["gold_sql"]]
    results = {q["id"]: ask.run_sql(db, q["gold_sql"])[0] for q in answerable}
    # A query without ORDER BY may return its rows in any order: fix one, so this test gives the same result every run.
    for q in answerable:
        if not q["ordered"]:
            results[q["id"]] = results[q["id"]].sort_values(list(results[q["id"]].columns))
    # A lone small count (a number of months, a month number) can coincide by chance, so only richer results are compared.
    rich = [q for q in answerable if results[q["id"]].size > 1 or ask.plain(results[q["id"]].iat[0, 0]) not in range(100)]
    assert len(rich) >= 20
    lucky = [(a["id"], b["id"]) for a in rich for b in rich
             if a["id"] != b["id"] and ask.same_result(results[a["id"]], results[b["id"]], a["ordered"])]
    assert lucky == []


@pytest.mark.parametrize("question, wrong_sql", [
    ("What is the yearly value per MW of each strategy in the test period?",
     "SELECT strategy, avg(value_gbp) * 365 FROM daily_results GROUP BY strategy"),
    ("What percentage of the ceiling did LightGBM reach in the test period?",
     "SELECT sum(value_gbp) FILTER (WHERE strategy = 'LightGBM') / sum(value_gbp) FILTER (WHERE strategy = 'Perfect hindsight') FROM daily_results WHERE sample = 'test'"),
    ("How many days does the genuine forward test cover so far?", "SELECT count(*) FROM forward_log"),
    ("List all strategies in their display order.", "SELECT strategy FROM strategies ORDER BY strategy"),
    ("How many different days are in the test period?", "SELECT count(*) FROM daily_results WHERE sample = 'test'"),
])
def test_typical_mistakes_score_wrong(db, questions, question, wrong_sql):
    item = [q for q in questions if q["question"] == question]
    assert len(item) == 1
    assert not ask.evaluate(db, item, canned(wrong_sql), "schema only")["correct"].any()


def test_bad_replies_are_failures_not_crashes(db, questions):
    for reply in ("I think the answer is 42.", "SELECT nope FROM strategies", "DROP TABLE strategies", ""):
        assert ask.evaluate(db, questions[:1], canned(reply), "schema only")["outcome"].tolist() == ["error"]
    cut_off = lambda s, q: {"reply": "SELECT count(*) FROM strategies", "seconds": 1, "finished": False}
    assert not ask.evaluate(db, questions[:1], cut_off, "schema only")["correct"].any()
    half = ask.ask(db, "q", lambda s, q: {"reply": '{"reply": "CANNOT ANSWER: beca', "seconds": 1, "finished": False})
    assert half.outcome == "error" and half.sql == "CANNOT ANSWER: beca"
