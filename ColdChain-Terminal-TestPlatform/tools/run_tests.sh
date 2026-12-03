#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
export PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}"
pytest -q --junitxml=reports/junit.xml
cmake -S firmware/host_core -B firmware/host_core/build
cmake --build firmware/host_core/build --parallel
ctest --test-dir firmware/host_core/build --output-on-failure
