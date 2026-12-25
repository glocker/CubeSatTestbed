# 1.3.0 walkthrough: layout to fixed regression

This walkthrough starts from the release wheel, materializes an existing layout,
reproduces the stale-EPS finding, inspects the first observable divergence and keeps
the fixed behavior as an ordinary CI regression.

The case is synthetic. Its thresholds, subsystem behavior and fault timing are model
assumptions; only the stated CSP behavior has independent libcsp evidence.

## 1. Install and copy the executable case

```sh
python -m venv .venv
. .venv/bin/activate
pip install cubesat-testbed==1.3.0
mkdir cubesat-testbed-1.3-walkthrough
cd cubesat-testbed-1.3-walkthrough
cubesat-testbed case show stale-eps-housekeeping --copy-to eps-case
```

The copied directory contains `case.toml`, provenance and narrative files, the setup,
the baseline and loss scenarios, fixed OBC rules and the source ICD CSV. It is an
editable starting point, not a registered second copy of the packaged case.

## 2. Materialize the telemetry layout

The case already contains the reviewed generated packet section in `setup.toml`. Run
the importer again to see the adaptation boundary:

```sh
cubesat-testbed import-layout csv eps-case/housekeeping.csv \
  --node eps --packet housekeeping \
  --source-port 20 --destination-port 20 --to obc \
  --output eps-case/imported-housekeeping.toml
```

Verify that the reviewed packet section shipped in the copied setup is exactly the
materialized importer output:

```sh
python -c 'from pathlib import Path; generated = Path("eps-case/imported-housekeeping.toml").read_text(); setup = Path("eps-case/setup.toml").read_text(); assert setup.endswith(generated); print("imported layout matches copied setup")'
```

The copied regression below therefore executes the same materialized representation.
When adapting the case, review the output and replace the existing
`[nodes.eps.packets.housekeeping]` section. Kaitai and XTCE sources use the same
command with `ksy --type NAME` or `xtce --container NAME`. The importer does not invent
routing, node addresses, physical limits or model behavior because those facts are not
part of a payload layout.

## 3. Reproduce baseline, failure and fix

```sh
cubesat-testbed case run stale-eps-housekeeping \
  --record-dir records --html-dir reports
```

The complete case exits 0 only when it reproduces the expected PASS / FAIL / PASS
contract. Open `reports/failure.html`: `shutdown_deadline` links to the payload status,
and **Dropped fragment** links to the attempted CFP2 `fc=1` transmission. The report
also shows that the last complete OBC sample is still 8 V while the EPS attempted to
send 5 V.

Repeated runs produce byte-identical records and reports because time is virtual and
the bus-fault seed is fixed.

## 4. Find the first observable divergence

```sh
cubesat-testbed compare --case stale-eps-housekeeping baseline failure \
  --html reports/baseline-vs-failure.html
echo $?
```

Exit 1 means the comparison completed and found differences. It is expected here. The
report separates pre-run input differences from runtime observations. In the runtime
stream it shows the injected fault, the missing middle RX frame and the later stale
values, command timing and failed assertion.

This establishes chronology and explicit frame provenance. It does not, by itself,
prove that the first difference caused every later observation; the case narrative and
its stated model assumptions establish the intended mechanism.

Compare the failed and fixed policies in the same way:

```sh
cubesat-testbed compare --case stale-eps-housekeeping failure fixed \
  --html reports/failure-vs-fixed.html
echo $?
```

Both runs lose the same fragment. The fixed run adds a 1.5 s freshness policy and sends
the payload power-off command at 2.5 s, before the 3 s deadline status.

## 5. Keep the fix as a normal CI regression

Run the copied inputs through the ordinary scenario runtime, not a separate case engine:

```sh
cd eps-case
cubesat-testbed run --config setup.toml --scenario lost-fragment.yaml \
  --rules fixed.toml --junit-xml fixed-regression.xml \
  --html fixed-regression.html
```

The command exits 0 when `shutdown_deadline` passes. Commit the copied source layout,
setup, scenario, rules and provenance alongside the system under test; publish generated
reports as CI artifacts rather than editing them. Replace the synthetic module and
assumptions with your own evidence, and keep unsupported or unavailable mission facts
explicit instead of silently upgrading the case's claim level.
