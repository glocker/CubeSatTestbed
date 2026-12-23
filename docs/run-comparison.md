# Deterministic run records and comparison

A run record is the stable, machine-readable counterpart of the trace and HTML
report. It contains effective setup, scenario and OBC rules; source hashes; virtual
timestamps; raw frames and decoded fields; drops, bus faults, scenario steps and
assertions. Packaged case records also carry the complete evidence provenance and
claim boundary, which comparison JSON/HTML preserves. Records contain no wall-clock
timestamp or random identifier.

```sh
cubesat-testbed run --config setup.toml --scenario scenario.yaml --record run.json
cubesat-testbed compare baseline.json candidate.json --html comparison.html
```

`run.json` uses `cubesat-testbed.run-record` schema version 1. Bytes are lowercase
hex, times are integer virtual microseconds and events have one total `sequence`.
`id` and `frame_id` are local references, not identities across runs. Effective
inputs are canonical JSON with SHA-256 hashes; source hashes also detect edits that
do not change parsed behavior. Writing is atomic and repeated deterministic runs
produce byte-identical files.

## Compare packaged case variants

No intermediate files are needed:

```sh
cubesat-testbed compare --case stale-eps-housekeeping baseline failure --html baseline-vs-failure.html
cubesat-testbed compare --case stale-eps-housekeeping failure fixed --json
```

`case run ... --record-dir records --html-dir reports` writes all three records,
three run reports and two linked comparisons. The EPS case reports link to
`baseline-vs-failure.html` and `failure-vs-fixed.html`.

## What is aligned

Comparison first reports pre-run input differences. It then aligns the total event
streams in order. Exact unchanged events are anchors. Within gaps:

- a frame uses direction plus deterministic envelope identity only when its semantic
  shape is compatible;
- after an insertion or loss, frames realign by direction, route, link and CFP
  packet/frame fields, excluding bytes and decoded values;
- signals align by signal name, steps by action/name, assertions by name/signal,
  and faults and drops by their declared identities and occurrence order.

This means a changed data byte is one modified frame, not deletion plus insertion;
a missing CFP fragment does not shift every later frame; and a delayed frame can be
reported as a timing change. `alignment` is `exact`, `primary`, `fallback` or
`unpaired`. Fallback means semantic ordered alignment and should be reviewed.

`first_observable_divergence` is the first non-equal runtime pair. `changes` keeps
all later differences, including decoded values, commands, drop/fault records and
assertion outcomes. Paths in `differences` are JSON Pointers. Input changes are
separate because they occur before virtual time begins.

## Interpretation and exit codes

The comparison establishes **input facts**, **chronological observations** and
explicit recorder links such as “decoded from frame”. It does not infer that the
first difference caused later ones and does not claim root cause. Domain evidence
and the scenario still establish the mechanism.

- exit `0`: inputs and runtime observations are identical;
- exit `1`: comparison completed and found differences;
- exit `2`: record, execution or report error.

`--json` emits `cubesat-testbed.run-comparison` schema version 1. `--quiet` emits
nothing while preserving exit status. `--html` writes an offline report and
composes with either mode. JSON takes precedence over quiet.

## Compatibility boundary

Schema version 1 is intentionally explicit rather than a dump of Python objects.
Consumers must reject unknown schema versions. Producer-version differences are
metadata; schema version controls compatibility. Records are evidence, not replay
fixtures, and comparison does not modify or rerun record files. Packaged case
comparison does run both variants through the existing scenario runtime.
