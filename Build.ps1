param([switch]$LocalOnly,[switch]$ReuseTraining,[switch]$ReuseData,[switch]$VerifyReplay)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
function Invoke-Step {
    param([string]$Program, [string[]]$Arguments)
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program failed ($LASTEXITCODE)" }
}
$py = ".\.venv\Scripts\python.exe"
Invoke-Step $py @("scripts/configure.py")
if (!$ReuseData) {
    $clips = "F_20220220_1_0900_0930 F_20220220_1_1020_1050 F_20220220_1_1140_1170 F_20220220_1_1260_1290 F_20220220_1_1410_1440 F_20220220_1_1590_1620 F_20220220_1_1710_1740 F_20220220_1_1890_1920".Split(" ")
    Invoke-Step $py (@("crawler/fetch.py") + $clips)
    Invoke-Step $py @("crawler/prepare.py","--pilot")
    Invoke-Step $py @("crawler/prepare.py")
}
if (!$ReuseData -or !(Test-Path "data/run/auxiliary.json") -or !(Test-Path "data/raw/teamtrack-project.html")) {
    Invoke-Step $py @("-m","crawler.auxiliary")
}
$index = "data/run/local.parquet"
if (!$LocalOnly) {
    Invoke-Step $py @("scripts/dependencies.py")
    Invoke-Step docker @("compose","up","-d")
    Invoke-Step $py @("scripts/wait_stack.py")
    Invoke-Step docker @("compose","exec","-T","hdfs","bash","/jobs/ingest.sh")
    Invoke-Step docker @("compose","exec","-T","spark","bash","/jobs/run.sh","batch")
    $index = "data/run/features"
}
if (!$ReuseTraining) {
    Invoke-Step $py @("-m","model.train","--index",$index)
    Invoke-Step $py @("-m","model.side")
    Invoke-Step $py @("-m","model.video")
}
if ($LocalOnly) {
    Invoke-Step $py @("-m","producer.replay")
} else {
    Invoke-Step $py @("-m","backend.db")
    $passes = if ($VerifyReplay) { 2 } else { 1 }
    for ($i=0; $i -lt $passes; $i++) {
        Invoke-Step $py @("-m","producer.replay","--send")
        Invoke-Step docker @("compose","exec","-T","spark","bash","/jobs/run.sh","stream","--once")
        Invoke-Step $py @("-m","tests.integration")
    }
}
Invoke-Step $py @("-m","unittest","discover","-s","tests","-v")
Write-Host "PitchLab build complete. Run Start.cmd."
