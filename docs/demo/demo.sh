#!/usr/bin/env bash
# Scripted CubeSatTestbed demo -- the *content* of the recording.
#
# Run it through record.sh, which wraps it in asciinema and renders the GIF.
# Running it directly also works and is the fastest way to iterate on the
# script without recording anything.
#
# Expected failures are checked explicitly so an unexpected PASS or a broken
# fixed regression cannot be recorded as a successful demo.
set -uo pipefail

# By default this demonstrates the published package. Before a release, point
# INSTALL_SPEC at the locally built wheel so the recording exercises the exact
# artifact that will be uploaded rather than an older PyPI version.
INSTALL_SPEC="${INSTALL_SPEC:-cubesat-testbed}"

TYPE_DELAY="${TYPE_DELAY:-0.03}"   # seconds per typed character
PAUSE="${PAUSE:-1.2}"              # pause after a command's output

# A short prompt of our own: the recording must not show whatever host and
# username happen to be running it.
PROMPT_COLOR=$'\033[38;5;114m'
COMMENT_COLOR=$'\033[38;5;245m'
RESET=$'\033[0m'

say() {
    printf '%s# %s%s\n' "$COMMENT_COLOR" "$*" "$RESET"
    sleep 0.9
}

type_cmd() {
    printf '%s$%s ' "$PROMPT_COLOR" "$RESET"
    local i
    for ((i = 0; i < ${#1}; i++)); do
        printf '%s' "${1:i:1}"
        sleep "$TYPE_DELAY"
    done
    printf '\n'
    sleep 0.35
}

run_expect() {
    local expected="$1"
    local command="$2"
    local show_status="${3:-}"
    type_cmd "$command"
    eval "$command"
    local status="$?"
    if [[ "$expected" != "$status" ]]; then
        printf 'expected exit=%s, got exit=%s\n' "$expected" "$status" >&2
        exit 1
    fi
    if [[ "$expected" != "0" || "$show_status" == "show" ]]; then
        printf 'exit=%s\n' "$status"
    fi
    sleep "$PAUSE"
}

run() {
    run_expect 0 "$1"
}

WORKDIR="$(mktemp -d)"
cd "$WORKDIR"

say "Start with a synthetic integration finding, not framework configuration."
say "Install the exact 1.3.0 artifact into a clean virtualenv."
run "python3 -m venv .venv && . .venv/bin/activate && pip install -q $INSTALL_SPEC"
run "cubesat-testbed case list"

say "This is an integration-risk model, not a real mission incident."
say "Reproduce intact, failing and fixed runs from the installed wheel."
run "cubesat-testbed case run stale-eps-housekeeping --html-dir reports | grep -E 'CASE |SUMMARY |First RX difference|shutdown_deadline'"

say "The trace shows the attempted CFP2 fc=1 frame and the reported frame loss."
run_expect 1 "cubesat-testbed case run stale-eps-housekeeping --variant failure --trace --quiet 2>&1 | grep -E 't=2000000.*(cfp=more.*fc=1|action=drop|frame_lost)'"

say "Compare deterministic runs: chronology and frame provenance, not guessed cause."
run_expect 1 "cubesat-testbed compare --case stale-eps-housekeeping baseline failure | sed -n '1,8p'"

say "Copy ordinary inputs and keep the freshness policy as a CI regression."
run "cubesat-testbed case show stale-eps-housekeeping --copy-to regression >/dev/null"
run_expect 0 "cubesat-testbed run --config regression/setup.toml --scenario regression/lost-fragment.yaml --rules regression/fixed.toml | grep -E 'shutdown_deadline|SUMMARY'" show

say "The same lost fragment now ends in PASS. Replace the model and layout with yours."
sleep 2
