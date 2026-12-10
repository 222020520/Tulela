$ErrorActionPreference = "Stop"

Write-Host "Applying automatic Ruff lint fixes..."
python -m ruff check --fix src tests
$lintFixExit = $LASTEXITCODE

Write-Host "Formatting Python files..."
python -m ruff format src tests
if ($LASTEXITCODE -ne 0) {
    throw "Ruff formatting failed."
}

Write-Host "Checking for remaining lint errors..."
python -m ruff check src tests
if ($LASTEXITCODE -ne 0) {
    throw "Some lint errors need manual correction. Review the Ruff output above."
}

Write-Host "Running the test suite..."
python -m pytest -q
if ($LASTEXITCODE -ne 0) {
    throw "Tests failed. Review the pytest output above."
}

Write-Host "TULELA lint, formatting and tests passed."
