# SQL

DuckDB queries that read the raw files directly. [Notebook 7](../notebooks/07_sql_checks.ipynb) runs them and shows
the results. Run notebook 1 first, so that `data/raw` exists.

| Path | What it does |
|---|---|
| `0_views.sql` | Names the raw files and builds the calendar of every half hour that should exist |
| `1_quality/` | Counts missing, duplicated and odd values, and finds gaps in the prices |
| `2_rebuild/` | Rebuilds the model table without the Python code, then compares the two value by value |
| `3_questions/` | Answers market questions: daily price shape, spreads, negative prices, best days |

Files run from the project folder, in the order of their numbers.
