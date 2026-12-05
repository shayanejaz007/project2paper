# Second TISSUE report run, with the rewritten role prompts. Writes to runs/tissue-report-v2.
# Same inputs as start-tissue-report.ps1: run 2's TISSUE checkout and paper2mcp output, plus validation/.
# Run from anywhere:  powershell -NoExit -ExecutionPolicy Bypass -File runs\start-tissue-report-v2.ps1
# Re-running the same script resumes a stopped run; finished work is kept.
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$host.UI.RawUI.WindowTitle = 'project2paper - TISSUE report v2'
$notes = (Get-Content "$PSScriptRoot\tissue-report-notes.txt" -Raw).Trim()
# Windows PowerShell 5.1 does not escape inner double quotes when it calls a program, so the notes
# would be split at "67% coverage". Escape them so they arrive as one argument.
$notes = $notes.Replace('"', '\"')
.\p2p.ps1 run -p runs/tissue-report-v2 `
    --set project=runs/tissue-run2/repo/TISSUE `
    --set name=tissue-reproduction `
    --set sources=runs/tissue-run2 `
    --set results_dir=validation `
    --set experiments=existing `
    --set "authors=Muhammad Shayan Ejaz" `
    --set "venue=course project report, about 8 pages" `
    --set "notes=$notes" `
    --max-usd 25 -v
Write-Host ''
Write-Host 'Run finished - window stays open.' -ForegroundColor Green
