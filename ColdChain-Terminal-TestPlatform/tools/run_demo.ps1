$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$env:PYTHONPATH = "$Root/src;$env:PYTHONPATH"
python -m coldchain_testkit.server @args
