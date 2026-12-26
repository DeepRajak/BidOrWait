# Web dashboard

The five pages of the [Power BI report](../powerbi/README.md) as a web app, built with Streamlit. It reads the files in
`outputs/tables` and `forward_log`, so it needs no data download and no key.

**Online:** https://bidorwait-dashboard.streamlit.app

## Run it on your computer

```powershell
.venv\Scripts\python.exe -m pip install -r app\requirements.txt
```

```powershell
.venv\Scripts\python.exe -m streamlit run app\dashboard.py --server.address localhost
```

It opens at http://localhost:8501. If it asks for an email the first time, press Enter to skip. Stop it with Ctrl+C.

Streamlit needs an older `pyarrow` (26.0.1) than the one the results were made with (27.0.0), so installing it changes
that one package.

## Put it online

[Streamlit Community Cloud](https://docs.streamlit.io/deploy/streamlit-community-cloud) hosts it free, straight from
GitHub.

1. Push the repository to GitHub.
2. Open [share.streamlit.io](https://share.streamlit.io) and sign in with GitHub.
3. Press **Create app**, then **Yup, I have an app**.
4. Choose this repository, branch `main`, and main file path `app/dashboard.py`.
5. Under **Advanced settings**, choose Python 3.12. No secrets are needed.
6. Press **Deploy**.

The host installs only what [`requirements.txt`](requirements.txt) in this folder lists. A free app goes to sleep after
12 hours without visitors, and the next visitor wakes it.

## Files

| File | What it holds |
|---|---|
| `dashboard.py` | The list of pages and the footer |
| `views.py` | The five pages |
| `dashboard_data.py` | The figures behind them, checked in [`tests/test_dashboard.py`](../tests/test_dashboard.py) |
| `requirements.txt` | Packages for the hosted app |

Contains BMRS data © Elexon Limited copyright and database right 2026.
