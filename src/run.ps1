$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
if (-not (Test-Path ".venv")) { python -m venv .venv }
$py = Resolve-Path ".venv\Scripts\python.exe"
& $py -m pip install -q -r src\requirements.txt
$port = if ($env:PORT) { $env:PORT } else { "8000" }
Set-Location src
Write-Host "Hotel Twin: http://127.0.0.1:$port  (database is seeded on first start)"
& $py -m uvicorn backend.main:app --host 127.0.0.1 --port $port
