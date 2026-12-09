#!/bin/sh
set -eu

output_dir="${1:-build/sample-reports}"
mkdir -p "$output_dir"

uv run cubesat-testbed run \
  --example default \
  --html "$output_dir/pass.html"

status=0
uv run cubesat-testbed run \
  --config src/cubesat_testbed/examples/default/setup.toml \
  --scenario docs/sample-reports/failing-scenario.yaml \
  --html "$output_dir/fail.html" || status=$?

if [ "$status" -ne 1 ]; then
  echo "expected the deliberate-failure scenario to exit 1, got $status" >&2
  exit 1
fi

test -s "$output_dir/pass.html"
test -s "$output_dir/fail.html"
