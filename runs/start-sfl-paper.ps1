# Writes a paper about the split federated learning repository with project2paper, with real experiments
# run on the local GPU. The tool clones the repository from its URL.
# Run from anywhere:  powershell -NoExit -ExecutionPolicy Bypass -File runs\start-sfl-paper.ps1
# Re-running the same script resumes a stopped run; finished work is kept.
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$host.UI.RawUI.WindowTitle = 'project2paper - split federated learning paper'
$notes = (Get-Content "$PSScriptRoot\sfl-paper-notes.txt" -Raw).Trim()
# Windows PowerShell 5.1 does not escape inner double quotes when it calls a program.
$notes = $notes.Replace('"', '\"')
.\p2p.ps1 run -p runs/sfl-paper `
    --set project=https://github.com/TIANGeng708/Convergence-Analysis-of-Split-Federated-Learning-on-Heterogeneous-Data `
    --set name=split-federated-learning `
    --set experiments=run `
    --set max_experiments=12 `
    --set experiment_minutes=30 `
    --set "authors=Muhammad Shayan Ejaz" `
    --set "venue=course project report, about 10 pages" `
    --set "notes=$notes" `
    --max-usd 40 -v `
    --retry-excluded   # the first attempt excluded 8 experiments (missing shared harness, broken torch); retry them
Write-Host ''
Write-Host 'Run finished - window stays open.' -ForegroundColor Green
