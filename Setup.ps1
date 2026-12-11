$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
function Invoke-Checked {
    param([string]$Program, [string[]]$Arguments)
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program failed ($LASTEXITCODE)" }
}
if (!(Test-Path ".venv\Scripts\python.exe")) {
    Invoke-Checked python @("-m","venv",".venv")
}
$python = ".\.venv\Scripts\python.exe"
Invoke-Checked $python @("-m","pip","install","-r","requirements.txt")
Invoke-Checked npm.cmd @("ci","--prefix","frontend","--no-audit","--no-fund")
Invoke-Checked $python @("scripts/configure.py")
Invoke-Checked $python @("scripts/dependencies.py")
Write-Host "PitchLab setup complete."
