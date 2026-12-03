$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$env:PYTHONPATH = "$Root/src;$env:PYTHONPATH"
pytest -q --junitxml=reports/junit.xml
if ($LASTEXITCODE -ne 0) { throw "Pytest failed" }
cmake -S firmware/host_core -B firmware/host_core/build
if ($LASTEXITCODE -ne 0) { throw "CMake configure failed" }
cmake --build firmware/host_core/build --parallel
if ($LASTEXITCODE -ne 0) { throw "CMake build failed" }
ctest --test-dir firmware/host_core/build --output-on-failure
if ($LASTEXITCODE -ne 0) { throw "C tests failed" }
