# Scripts

Run them from the project folder.

| Script | What it does |
|---|---|
| `run_all.ps1` | Rebuilds everything: notebooks in order, the live model, then the tests |
| `daily_forward_test.py` | Makes tomorrow's decision, logs it, and scores earlier days |
| `train_live_model.py` | Trains the model that the daily decision uses, and saves it in `models/` |
| `set_powerbi_folder.ps1` | Tells the Power BI project where this folder is; `-Reset` puts the placeholder back |
| `check_publish.py` | Looks for user names, local paths, keys and large files before publishing |
