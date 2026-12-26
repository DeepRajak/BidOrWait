# Power BI dashboard

The dashboard is saved as a Power BI project: text files that show up in a diff.

1. Run the notebooks first. They write the CSV files in `outputs/tables`. `forward_log/forward_log.csv` comes from the daily script.
2. Tell the project where it is: `powershell -ExecutionPolicy Bypass -File scripts\set_powerbi_folder.ps1`
3. Open `BidOrWait.pbip` in Power BI Desktop (written for the July 2026 version).
4. Press **Refresh**. A project file holds no data, so the pages are empty until then.

| Page | What it answers |
|---|---|
| Summary | What does the battery earn, and is the better forecast's gain reliable? |
| Forecast quality | How large is the error each month, and is the 80% range honest? |
| One battery day | What did the plan look like against the real price? |
| Assumptions | Does the answer change with efficiency and wear? |
| Live forward test | How do decisions logged before the auction turn out? |

Measures use the **test period (2024 onwards)** unless their name says otherwise. 2023 was used to choose settings, so it is not a fair test.

Contains BMRS data © Elexon Limited copyright and database right 2026.
