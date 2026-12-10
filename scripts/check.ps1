$ErrorActionPreference = "Stop"

python -m ruff check src tests
if ($LASTEXITCODE -ne 0) { throw "Ruff lint check failed." }

python -m ruff format --check src tests
if ($LASTEXITCODE -ne 0) { throw "Ruff formatting check failed." }

python -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "Tests failed." }

Write-Host "All TULELA quality checks passed."
