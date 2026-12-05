# Windows launcher for project2paper: applies the Windows fixes, then passes all arguments through.
#   .\p2p.ps1 run -p runs/sample --set project=examples/sample-project ...
$root = $PSScriptRoot
$env:PYTHONUTF8 = "1"                       # console can print the check marks
$env:ENABLE_CLAUDEAI_MCP_SERVERS = "false"  # agents skip claude.ai connectors (cuts per-call cost a lot)
$env:PATH = "$root\.venv\Scripts;$env:PATH" # venv python + python3 alias first
if (Test-Path "$root\tools\tectonic\tectonic.exe") {   # bundled LaTeX engine: the typesetter builds the PDF
    $env:PATH = "$root\tools\tectonic;$env:PATH"
}
& "$root\.venv\Scripts\project2paper.exe" @args
exit $LASTEXITCODE
