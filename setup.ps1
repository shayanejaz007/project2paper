# One-command setup for project2paper on Windows (the counterpart of setup.sh).
#
#   powershell -ExecutionPolicy Bypass -File setup.ps1            create .venv, install, run the tests and doctor
#   powershell -ExecutionPolicy Bypass -File setup.ps1 -NoTests   skip the test suite
#
# Needs Python 3.10+ and Git for Windows (its Git Bash runs the workflows' shell steps).
param([switch]$NoTests)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

$py = $null
foreach ($c in @('py -3.12', 'py -3.11', 'py -3.10', 'python')) {
    $exe, $arg = $c.Split(' ', 2)
    if (Get-Command $exe -ErrorAction SilentlyContinue) {
        & $exe $arg -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" 2>$null
        if ($LASTEXITCODE -eq 0) { $py = $c; break }
    }
}
if (-not $py) { throw 'Python 3.10+ is required: https://www.python.org/downloads/' }
if (-not (Get-Command git -ErrorAction SilentlyContinue)) { throw 'Git for Windows is required: https://git-scm.com/download/win' }
Write-Host "==> Python: $py"

if (-not (Test-Path .venv\Scripts\python.exe)) {
    Write-Host '==> creating .venv'
    $exe, $arg = $py.Split(' ', 2)
    if ($arg) { & $exe $arg -m venv .venv } else { & $exe -m venv .venv }
}
$env:PYTHONUTF8 = '1'
Write-Host '==> installing project2paper + Claude Agent SDK + uv + test tools'
.\.venv\Scripts\python -m pip install -q --upgrade pip
.\.venv\Scripts\python -m pip install -q -e '.[dev]'
if ($LASTEXITCODE -ne 0) { throw 'pip install failed' }
# Pin every package to uv.lock now. Otherwise the first `uv run` (the workflows' builders use it) re-syncs
# .venv to the lock in the middle of a run or test, replacing packages such as PyYAML while they are in use.
Write-Host '==> pinning packages to the versions in uv.lock'
.\.venv\Scripts\uv sync --all-extras --inexact --quiet
if ($LASTEXITCODE -ne 0) { throw 'uv sync failed' }

if (-not (Test-Path .env)) { Copy-Item .env.example .env; Write-Host '==> created .env (optional: keys can live there instead of project2paper login)' }

# LaTeX engine for the PDF: p2p.ps1 puts tools\tectonic on PATH. Skipped if LaTeX or Tectonic is already there.
if (-not (Test-Path tools\tectonic\tectonic.exe) -and -not (Get-Command pdflatex -ErrorAction SilentlyContinue) `
        -and -not (Get-Command tectonic -ErrorAction SilentlyContinue)) {
    Write-Host '==> downloading Tectonic 0.15.0 (LaTeX engine, about 20 MB) into tools\tectonic'
    try {
        $url = 'https://github.com/tectonic-typesetting/tectonic/releases/download/tectonic%400.15.0/tectonic-0.15.0-x86_64-pc-windows-msvc.zip'
        $zip = Join-Path $env:TEMP 'tectonic-0.15.0.zip'
        Invoke-WebRequest -Uri $url -OutFile $zip -UseBasicParsing
        New-Item -ItemType Directory -Force tools\tectonic | Out-Null
        Expand-Archive -Path $zip -DestinationPath tools\tectonic -Force
        Remove-Item $zip
    } catch {
        Write-Host "    could not download Tectonic ($_); papers are still written as main.tex, without the PDF"
    }
}

if (-not $NoTests) {
    Write-Host '==> running the test suite (no API calls)'
    .\.venv\Scripts\python -m pytest -q
}
Write-Host '==> doctor'
.\p2p.ps1 doctor
Write-Host ''
Write-Host 'Done. Use .\p2p.ps1 in place of the project2paper command, for example:  .\p2p.ps1 login'
