# See the integration failure before installing the tool

CubeSatTestbed turns CubeSat subsystem interactions into deterministic executable
cases. Start with the result: one lost CSP fragment leaves an OBC using stale EPS
housekeeping and causes a modeled payload-shutdown deadline to fail.

[**Open the failing run report**](https://glocker.github.io/CubeSatTestbed/reports/stale-eps-housekeeping/failure.html)

In the report, follow **Dropped fragment** to CFP2 frame `fc=1`, then follow the
last complete OBC sample. The EPS attempted to send 5 V, but the OBC still has the
8 V sample from one second earlier. At the 3 s deadline the payload reports
`online`; the power-off command follows too late.

## Compare the result

| Evidence | What it demonstrates |
| --- | --- |
| [Baseline report](https://glocker.github.io/CubeSatTestbed/reports/stale-eps-housekeeping/baseline.html) | With an intact packet, the OBC observes 5 V and shuts the payload down in time. |
| [Failure report](https://glocker.github.io/CubeSatTestbed/reports/stale-eps-housekeeping/failure.html) | The lost middle fragment is reported, telemetry remains stale and the invariant fails. |
| [Fixed report](https://glocker.github.io/CubeSatTestbed/reports/stale-eps-housekeeping/fixed.html) | The same fragment is lost, but a freshness policy shuts the payload down conservatively. |
| [Baseline → failure comparison](https://glocker.github.io/CubeSatTestbed/reports/stale-eps-housekeeping/baseline-vs-failure.html) | The first input/runtime differences and later command/assertion differences. |
| [Failure → fixed comparison](https://glocker.github.io/CubeSatTestbed/reports/stale-eps-housekeeping/failure-vs-fixed.html) | The fixed run sends power-off at 2.5 s instead of after the deadline status. |

This is a **synthetic integration-risk case**, not a flight incident or a claim
about a real spacecraft. The reports include the [evidence provenance and model
assumptions](evidence-provenance.md).

## Reproduce it

```sh
pip install cubesat-testbed==1.3.0
cubesat-testbed case run stale-eps-housekeeping --html-dir reports
```

The package contains the setup, scenarios, rules, ICD CSV and expected summaries.
No repository checkout or hardware is needed. The run uses virtual time and a fixed
fault seed, so repeated runs produce byte-identical evidence.

Follow the [1.3.0 walkthrough](releases/1.3.0/walkthrough.md) for the complete
import → case run → first divergence → fixed regression path. To adapt the case,
[copy it, replace the model and layout, and keep it as a CI regression](case-studies.md).
Existing Kaitai Struct, ICD CSV and XTCE layouts can be converted with
[`import-layout`](import-layouts.md).

## What the tool is for

The primary use is subsystem and payload development before the real OBC, EPS,
bus or complete flight stack exists. It replaces a one-off `fake_eps.py` with:

- real CSP v1/v2 packet and transport paths;
- deterministic virtual-time scenarios;
- explicit module and bus faults;
- assertions over values actually decoded from the bus;
- baseline / failure / fixed comparison with first observable divergence;
- text, JSON, JUnit, run-record and self-contained HTML evidence;
- provenance that separates measured protocol facts from model assumptions.

Real software peers and SocketCAN can be attached to a mature case as optional deployment
adapters. CubeSatTestbed is not a mission-control system, packet-analysis GUI,
full-spacecraft simulator, HIL laboratory platform or qualification environment.
