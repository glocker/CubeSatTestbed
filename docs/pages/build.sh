#!/bin/sh
set -eu

site_dir="${1:-build/pages-site}"
rm -rf "$site_dir"

uv run mkdocs build --strict --site-dir "$site_dir"

docs/sample-reports/generate.sh "$site_dir/reports/sample"

mkdir -p "$site_dir/reports/stale-eps-housekeeping"
uv run cubesat-testbed case run stale-eps-housekeeping \
  --json \
  --html-dir "$site_dir/reports/stale-eps-housekeeping" \
  --record-dir "$site_dir/reports/stale-eps-housekeeping/records" \
  > "$site_dir/reports/stale-eps-housekeeping/results.json"

touch "$site_dir/.nojekyll"

test -s "$site_dir/index.html"
test -s "$site_dir/reports/sample/pass.html"
test -s "$site_dir/reports/sample/fail.html"
test -s "$site_dir/reports/stale-eps-housekeeping/baseline.html"
test -s "$site_dir/reports/stale-eps-housekeeping/failure.html"
test -s "$site_dir/reports/stale-eps-housekeeping/fixed.html"
test -s "$site_dir/reports/stale-eps-housekeeping/baseline-vs-failure.html"
test -s "$site_dir/reports/stale-eps-housekeeping/failure-vs-fixed.html"
test -s "$site_dir/reports/stale-eps-housekeeping/results.json"
