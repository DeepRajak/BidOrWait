# Rebuild everything from the public data: notebooks in order, then the live model and the tests.
# Run from anywhere:  powershell -ExecutionPolicy Bypass -File scripts\run_all.ps1
# The downloads are cached in data\raw, so a second run is much quicker.
# Notebook 6 needs Ollama running with the model qwen3:4b; pass -SkipQuestions to leave it out.
param([switch]$SkipQuestions)

$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
$python = Join-Path (Get-Location) '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { throw 'No .venv found. See "Run it yourself" in README.md.' }

$notebooks = '01_collect_data', '02_clean_data', '03_explore', '04_forecast', '05_battery_decisions',
             '06_ask_the_data', '07_sql_checks', '08_robustness', '09_bid_or_wait'
foreach ($name in $notebooks) {
    if ($SkipQuestions -and $name -eq '06_ask_the_data') { continue }
    "== $name"
    & $python -m jupyter nbconvert --to notebook --execute --inplace "notebooks\$name.ipynb" --ExecutePreprocessor.timeout=3600
    if ($LASTEXITCODE -ne 0) { throw "$name failed" }
}
& $python scripts\train_live_model.py
if ($LASTEXITCODE -ne 0) { throw 'training the live model failed' }
& $python -m pytest -q
exit $LASTEXITCODE
