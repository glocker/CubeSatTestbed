# Reproducing an integration case

A case is a small investigation with an expected failure, not three unrelated examples.
The first one is **synthetic**. It does not claim a flight incident.

```sh
cubesat-testbed case list
cubesat-testbed case show stale-eps-housekeeping
cubesat-testbed case run stale-eps-housekeeping --html-dir reports
```

Open `reports/failure.html`. At 2 s the EPS sends a 5 V sample. One lost fragment
makes the OBC discard the packet, so `observed_voltage` still reads 8 V. At the 3 s
`shutdown_deadline` the payload reports `online`. In `fixed.html` the exact same
packet is lost, but a 1.5 s maximum age triggers a power-off command at 2.5 s.
`baseline.html` shows the intact packet and the normal command at 2 s.
See the [case narrative and architecture](../src/cubesat_testbed/cases/stale-eps-housekeeping/README.md)
and [sources and assumptions](../src/cubesat_testbed/cases/stale-eps-housekeeping/SOURCES.md).

## Exit codes and evidence

- With no `--variant`, each run gets a fresh runtime. Exit **0** means all three
  summaries match, including the intended failure; **1** means a mismatch. Even
  an unexpected pass, different failed assertion or different drop reason counts.
- `--variant baseline|failure|fixed` preserves `run` semantics: **0** for passing
  assertions, **1** for failing assertions. Reproducing `failure` alone returns **1**.
- Execution errors return **2**. `--quiet` suppresses normal text. `--trace` goes
  to stderr. `--json` writes one document with `case`, `exit_code`, `reproduced`
  and `runs` keyed by variant. Each contains the usual run result, `expected`
  and `matches_expected`. `--html-dir` writes one self-contained report for each
  selected variant, including the failing run. Generated HTML is not case input.

## Make a regression of your own

Copy to a **new** directory. The copied inputs use ordinary `run`, not a new runtime:

```sh
cubesat-testbed case show stale-eps-housekeeping --copy-to my-eps
cd my-eps
cubesat-testbed run --config setup.toml --scenario baseline.yaml
cubesat-testbed run --config setup.toml --scenario lost-fragment.yaml --rules fixed.toml --trace
```

Replace the EPS model via `module_type` and `params` in `setup.toml`. For an external
module, use the normal [`--module-import` workflow](write-your-module.md). Replace
`housekeeping.csv` or use a [Kaitai/XTCE source](import-layouts.md). Generate a
**section**, review it and replace the existing packet section, not the whole setup:

```sh
cubesat-testbed import-layout csv housekeeping.csv --node eps --packet housekeeping \
  --source-port 20 --destination-port 20 --to obc --output packet.toml
```

Map the fields to the model's telemetry names, update both rule sets and the scenario
assertions, then check the fragment number in `--trace`. Keep the edited sources,
setup, scenarios and rules in version control. Use the following as a CI step; a
missed deadline fails the job and leaves a JUnit file and an HTML report:

```sh
cubesat-testbed run --config setup.toml --scenario lost-fragment.yaml --rules fixed.toml \
  --junit-xml regression.xml --html regression.html
```

## Packaged contract, schema version 1

Each name in `cases.CASE_NAMES` identifies one directory in the package. Required
files: `README.md` (finding, architecture and limitations), `SOURCES.md` (origins and
assumptions), `setup.toml` (in-memory, simulated nodes only), and
[`case.toml`](../src/cubesat_testbed/cases/stale-eps-housekeeping/case.toml). The
manifest specifies `schema_version = 1`, a `summary`, extra input filenames in
`sources`, and exactly three `variants`: `baseline`, `failure`, `fixed`.
Each specifies `scenario`, optional replacement `rules`, a distinct `.html` report
filename and `expected`: total `assertions`, ordered `failed` assertion names,
ordered `drops` reasons and count of `bus_faults`. Only `failure` has failed
assertions. Names are local filenames, not paths. Variants may share inputs.
The case command only resolves packaged names; copying does not register a case.
CI builds a wheel and verifies discovery, copy, execution and reports outside the
checkout. The same check gates publication of the actual release wheel.
