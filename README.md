# CubeSatTestbed

[![CI](https://github.com/glocker/CubeSatTestbed/actions/workflows/ci.yml/badge.svg)](https://github.com/glocker/CubeSatTestbed/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/cubesat-testbed)](https://pypi.org/project/cubesat-testbed/)
[![Python](https://img.shields.io/pypi/pyversions/cubesat-testbed)](https://pypi.org/project/cubesat-testbed/)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)

A small deterministic CSP integration-case runner: turn one interface risk into a
reproducible baseline / failure / fixed regression with wire evidence and provenance.

**Status:** 1.3.0 is the current product version. See the
[1.3.0 release notes](docs/releases/1.3.0/README.md), the executable
[1.3.0 walkthrough](docs/releases/1.3.0/walkthrough.md),
[`CHANGELOG.md`](CHANGELOG.md), and [`docs/roadmap.md`](docs/roadmap.md).

## Start with the result

One lost CSP fragment leaves the modeled OBC using stale EPS housekeeping, so a
modeled payload-shutdown deadline fails. Open the permanent
[stale-EPS failure report](https://glocker.github.io/CubeSatTestbed/reports/stale-eps-housekeeping/failure.html),
follow **Dropped fragment** to CFP2 `fc=1`, then compare the
[fixed report](https://glocker.github.io/CubeSatTestbed/reports/stale-eps-housekeeping/fixed.html),
where a freshness policy shuts the payload down before the deadline.
No install or GitHub sign-in is required.

This is a **synthetic integration-risk case**, not a flight incident, qualification
result or claim about a real spacecraft. Its reports classify the pinned protocol
evidence separately from synthetic models and assumptions.

A separate repository-owned [SUCHAI interoperability check](research/suchai-interop/README.md)
runs pinned public CubeSat flight software over CSP v1/ZeroMQ. It reproduces the
[known legacy libcsp v1/ZMQ compatibility class](https://github.com/libcsp/libcsp/issues/724),
preserves the direct failure, and verifies an explicit adapter across ping, command and
telemetry paths. It is an external-FSW regression check, not a novel libcsp finding or a
claim about a flight image or spacecraft incident.

## Reproduce and adapt the executable case

```sh
pip install cubesat-testbed==1.3.0
cubesat-testbed case run stale-eps-housekeeping \
  --record-dir records --html-dir reports
```

The package contains the setup, scenarios, rules, source ICD CSV, provenance and
expected PASS / FAIL / PASS summaries. Find the first observable runtime difference
without claiming automatic causality:

```sh
cubesat-testbed compare --case stale-eps-housekeeping baseline failure \
  --html reports/baseline-vs-failure.html
```

A comparison that finds differences exits 1. Follow the
[1.3.0 walkthrough](docs/releases/1.3.0/walkthrough.md) to import a Kaitai, ICD CSV
or XTCE layout, inspect the failure, compare the fix and keep an editable copied case
as a normal CI regression.


## What this is

CubeSatTestbed runs small, versioned CSP integration cases. A case connects a subsystem or
software peer to protocol-accurate simulated peers, applies controlled inputs or bus faults,
and preserves the chain from raw frame to receiver-visible state, changed decision and
system invariant. The result is a reviewable baseline / failure / fixed artifact that can
run in CI before the full spacecraft stack or hardware exists.

Real software and a real SocketCAN bus can be attached to the same case as optional evidence
sources. They are deployment adapters, not a separate runtime and not a claim that
CubeSatTestbed is a full HIL laboratory platform.

## Why

- A throwaway `fake_eps.py` is fast to write but usually has one scenario, weak timing,
  little protocol evidence and no durable regression once its author leaves.
- Full mission simulators and HIL laboratories solve a broader problem and are too heavy for
  one focused subsystem-interface risk.
- Packet tools can show malformed bytes, but do not connect a controlled fault to the state
  seen by the receiver, its next command and a system-level assertion.

## Core ideas

1. **Case as evidence.** A useful case contains inputs, protocol/layout sources, scenarios,
   raw frames, assertions, provenance and an explicit claim boundary. HTML, JSON and JUnit
   are views of that evidence, not the product by themselves.
2. **Deterministic fault-to-invariant regression.** Virtual time, seeded faults, exact frame
   identity and first-observable-divergence comparison make repeated runs byte-reviewable.
   Reports preserve chronology; they do not claim automatic root-cause inference.
3. **Protocol-accurate peers, not universal spacecraft models.** No generic EPS can faithfully
   represent every board. Concrete behavior lives in small configurable modules, including
   modules from your own package. See [`docs/write-your-module.md`](docs/write-your-module.md).
4. **One case, bounded deployment adapters.** A node may be simulated, external software or a
   real board through SocketCAN. External process management and HIL remain thin adapters;
   mission control, lab equipment, dynamics and full-spacecraft orchestration are outside
   the product.

See [`docs/architecture.md`](docs/architecture.md) for the full layer
breakdown. The [public documentation site](https://glocker.github.io/CubeSatTestbed/)
includes permanent [passing and deliberately failing HTML reports](https://glocker.github.io/CubeSatTestbed/reports/), including the frame behind each assertion. CI regenerates the published files; they are never hand-edited.

## Quickstart

![Demo of a full run](https://raw.githubusercontent.com/glocker/CubeSatTestbed/main/docs/images/demo.gif)

The release demo starts from the synthetic stale-EPS finding, follows its wire
evidence and first divergence, and finishes with the fixed regression passing. The
scripted commands exercise the 1.3.0 wheel; the cast is reproducible from
[`docs/demo/`](docs/demo/).

```sh
pip install cubesat-testbed
cubesat-testbed run --example default
```

```text
PASS t=4000000 assert_3: payload.telemetry.power_status == 'offline'; actual='offline'
SUMMARY scenario='EPS Low Battery Protection Test' assertions=1 passed=1 failed=0 started_at=0 finished_at=4000000
```

The examples ship inside the package, so that is the whole install. To get an
editable copy of one to work from:

```sh
cubesat-testbed init my-testbed
cd my-testbed
cubesat-testbed run --config setup.toml --scenario scenario.yaml
```

`init` writes a `setup.toml`, a `scenario.yaml` and a `README.md` explaining
them, and refuses to overwrite existing files unless you pass `--force`.
`cubesat-testbed init --list` shows what else is available:

```text
default           in-memory three-node satellite; OBC sheds the payload on a low battery
socketcan-hil     the same run against a real bus: payload as hardware on SocketCAN vcan0
csp-v1            the same satellite as CSP v1: CFP1 framing, 5-bit addresses, telemetry sent to the OBC
eps-housekeeping  one EPS housekeeping packet with seven fields, an array and bit fields
requests          an EPS that answers ping, uptime and a housekeeping request; a scenario asking
module-params     retuning a built-in module through [nodes.<node>.params]
thermal-heater    an OBC heater loop closing over the bus; companion to docs/write-your-module.md
```

Working on the testbed itself instead of with it? See
[`CONTRIBUTING.md`](CONTRIBUTING.md) — the development flow is `uv sync --extra
dev` from a clone, and `uv run cubesat-testbed ...` for every command below.

## Walkthrough: your first scenario

Same run as Quickstart above, but step by step — what each config field means and
how to read the result. Run `cubesat-testbed init my-testbed` first, so the two
files being taken apart here are in front of you.

**1. The CubeSat setup (`setup.toml`)**

Three nodes:

```toml
[nodes.obc]
mode = "simulated"
module_type = "obc_peer"
address = 1

[nodes.eps]
mode = "simulated"
module_type = "generic_eps"
address = 2

[nodes.payload]
mode = "simulated"
module_type = "simple_payload"
address = 3
```

- `mode = "simulated"` — this node runs entirely inside the testbed. A mature case may later
  point the same interface at a real board over SocketCAN; that is an optional deployment
  mode, not a requirement for the first useful regression.
- `address` — the node's CSP address on the bus.

The behavior under test lives here:

```toml
[nodes.eps.telemetry.battery_percent]
offset = 0
length = 4
type = "float"
...

[nodes.obc.rules.low_battery_shed_payload]
signal = "eps.telemetry.battery_percent"
op = "<"
threshold = 30.0
for = "3s"

[[nodes.obc.rules.low_battery_shed_payload.actions]]
type = "send_command"
command = "payload_power_off"
```

EPS reports `battery_percent` as a 4-byte float, encoded onto the bus like a real
telemetry frame, not just held in memory. OBC has one rule: if battery stays below
30% for 3 virtual seconds, send `payload_power_off`.

**2. The scenario (`scenario.yaml`)**

```yaml
steps:
  - action: "inject_fault"
    type: "state_override"
    target: "eps.model.battery_percent"
    value: 25
    duration: "5s"

  - action: "wait"
    virtual_time: "3s"

  - action: "assert"
    signal: "payload.telemetry.power_status"
    op: "=="
    value: "offline"
    timeout: "1s"
```

1. `inject_fault` — force EPS's battery to 25% for 5 virtual seconds (bypasses the
   discharge model to test the *reaction*, not the physics).
2. `wait` — advance virtual time 3s, giving the rule's `for = "3s"` window a
   chance to elapse.
3. `assert` — check `payload.telemetry.power_status == "offline"`, retried
   against incoming telemetry for up to 1s.

**3. Run it**

```sh
cubesat-testbed run --config setup.toml --scenario scenario.yaml
```

```text
PASS t=4000000 assert_3: payload.telemetry.power_status == 'offline'; actual='offline'
SUMMARY scenario='EPS Low Battery Protection Test' assertions=1 passed=1 failed=0 started_at=0 finished_at=4000000
```

**4. Reading it**

- `t=4000000` — virtual microseconds (4s), not 3,000,000: telemetry is only
  re-encoded once per physical step, so the earliest honest chance to see
  "offline" is the beacon *after* the command actually lands. That one-step
  delay is expected, not a bug.
- `assert_3` — auto-generated name (3rd, unnamed step); add `name:` to a step
  for a readable label.
- `passed=1 failed=0` and exit code `0` — wire straight into CI.

**5. When it fails**

Drop the `inject_fault` step from `scenario.yaml` (battery never actually
drops) and rerun:

```text
FAIL t=4000000 assert_2: payload.telemetry.power_status == 'offline'; actual='online'
```

Exit code `1`. `actual='online'` is the real, decoded-from-the-bus value — not a
guess.

**6. Machine-readable output**

```sh
cubesat-testbed run --config ... --scenario ... --json --quiet
```

```json
{
  "scenario": "EPS Low Battery Protection Test",
  "passed": true,
  "exit_code": 0,
  "assertions": {
    "total": 1, "passed": 1, "failed": 0,
    "results": [{
      "name": "assert_3",
      "signal": "payload.telemetry.power_status",
      "expected": "offline", "actual": "offline",
      "passed": true, "evaluated_at": 4000000
    }]
  }
}
```

Or `--junit-xml PATH` for CI dashboards. Full config syntax:
[`configs/schema/module_schema.md`](configs/schema/module_schema.md).

**7. Seeing the actual bus**

Add `--trace` for a decoded frame-by-frame trace on `stderr`:

```text
trace t=4000000 TX can_id=0x10004103 dlc=8 pri=2 src=2 dst=2 dport=20 sport=20 flags=0x00 data=0009450041c80000 payload=41c80000 telemetry eps.telemetry.battery_percent=25.0
trace t=4000000 TX can_id=0x10006083 dlc=5 pri=2 src=1 dst=3 dport=10 sport=10 flags=0x00 data=0004a28000 payload=00 command obc.payload_power_off->payload
```

Virtual timestamp, direction, CSP v2 header fields, the raw bytes as `candump`
would show them, and the command route or telemetry value decoded out of the
frame. This is the same decode path assertions use — the trace is a window on
it, not a parallel report. It goes to `stderr`, so it composes with `--json`
and `--quiet`, and it works on SocketCAN too, where it is the only way to see
what your testbed actually put on the wire.

**8. A report you can attach to a CI run**

Add `--html report.html` and the run also writes one self-contained HTML file:

```sh
cubesat-testbed run --example default --html report.html
```

It needs nothing to open (no server, no network, no installed testbed) and shows what
`--trace` shows, in a form you can send to a colleague or keep as a CI artifact:

- the **assertions**, each linked to the frame its value was decoded from, so a failing
  assertion takes you straight to the frame that carried the wrong value;
- the **frame timeline**, decoded as in the trace, interleaved with the scenario steps
  and any dropped packets, with filters by direction, node, port and text;
- **plots** of every numeric signal over virtual time, with the assertions marked on them;
- the setup (transport and nodes) and, if the run aborted, the error and everything
  recorded up to it.

It is written even when assertions fail or the run aborts, and it composes with
`--json`, `--quiet` and `--trace`. The file contains no wall-clock time, so the same run
produces the same bytes.

**9. Break the bus itself**

`inject_fault` breaks a module. The bus can fail too: drop the Nth frame on a port,
delay a frame by a virtual duration, flip a byte, duplicate a frame or deliver it after
the next one, on send or on receive. Add the rule to the setup, or as a scenario step:

```yaml
- action: inject_bus_fault
  type: drop
  port: 10        # destination port; the 2nd frame addressed to it is lost
  nth: 2
```

The randomness (`probability`, the byte a `corrupt` rule picks) is seeded
(`[bus_faults] seed = 42`), delays are virtual time, so two runs with one seed give
byte-identical traces, and every fault is marked in `--trace`, the text and `--json`
output and the HTML report, never silent. In-memory transport only. See
[`docs/product-guide.md`](docs/product-guide.md#bus-faults).

## Optional real-bus deployment

CubeSatTestbed is not a general HIL or laboratory-automation platform. When a case is already
useful in deterministic simulation, you may deploy its CSP boundary against a real CAN bus:
switch the node under test to `mode = "hardware"`, declare a SocketCAN transport, and run
with `--realtime`.

```toml
[transport]
type = "socketcan"
interface = "vcan0" # or a physical interface such as "can0"
```

That is exactly what the `socketcan-hil` example does to the setup above —
one node's `mode`, one transport block, no code change:

```sh
cubesat-testbed init hil --example socketcan-hil
cubesat-testbed run --realtime --config hil/setup.toml --scenario hil/scenario.yaml
```

`--realtime` is what makes a real-bus run work: without it the engine jumps
straight through virtual time and a real board never gets wall-clock time to
answer. A `socketcan` setup run without the flag therefore warns on `stderr`.
Under `--realtime`, a scenario that waits `30s` really does take 30 seconds.

Who a frame is addressed to matters on a real bus, because a real node only receives frames
carrying its own CSP address. For the telemetry of a *simulated* node that a real OBC (or any
other real node) has to receive, name the receiver in the mapping with `to = "obc"`; a *real*
board's telemetry is matched whatever it is addressed to unless you name a node. Details in
[`docs/product-guide.md`](docs/product-guide.md#who-a-telemetry-frame-is-addressed-to).

Add `--trace` when a real-bus run misbehaves: on SocketCAN the adapter never
receives its own messages, so the trace is the only place both what the
testbed sent and what the board answered show up side by side.

For local loopback without hardware, bring up `vcan0` first:

```sh
sudo modprobe vcan
sudo ip link add dev vcan0 type vcan
sudo ip link set up vcan0
```

## Product capabilities at a glance

- Protocol: CSP v2 (CFP2 fragmentation for packets longer than one CAN frame) or CSP v1
  (`csp_protocol_version = 1` in the setup: CFP1 framing on CAN, 5-bit addresses), over CAN,
  a KISS serial line or a ZeroMQ hub; classic CAN 2.0, extended 29-bit IDs. See
  [`docs/product-guide.md`](docs/product-guide.md#csp-v1).
- Telemetry: several signals per CSP packet (`[nodes.<node>.packets.<name>]`), as a real
  housekeeping struct; byte-aligned integers and floats of either byte order, bit fields
  (most significant bit first) and fixed-length arrays, with `scale`/`offset`. See
  [`docs/product-guide.md`](docs/product-guide.md#telemetry-wire-encoding).
- Layout import: `cubesat-testbed import-layout` converts fixed Kaitai Struct, documented ICD
  CSV and XTCE layouts into editable packet TOML, rejecting unsupported fields explicitly. See
  [`docs/import-layouts.md`](docs/import-layouts.md).
- Requests and replies: simulated nodes answer libcsp's ping, uptime, memfree and buf_free
  and requests of their own, and a `request` scenario step asks any node, real or simulated,
  and checks the reply. See [`docs/product-guide.md`](docs/product-guide.md#requests-and-replies).
- Modules: Generic EPS, OBC Peer (rule engine), Simple Payload, RC thermal
  node -- plus your own, registered the same way the built-ins are
  ([`docs/write-your-module.md`](docs/write-your-module.md)).
- Transports: in-memory (CI/tests), SocketCAN (optional Linux real-bus deployment), serial KISS (UART,
  USB-serial or a pty) and ZeroMQ (a libcsp `zmqproxy` hub; needs the `zmq`
  extra: `pip install 'cubesat-testbed[zmq]'`).
- Deterministic virtual-time engine, TOML setup + YAML scenarios, PASS/FAIL
  CLI report with CI-friendly exit codes, JUnit XML output, a decoded
  wire-level frame trace (`--trace`) and a self-contained HTML report
  (`--html`).

Full detail, constraints, and what's deliberately out of scope for v1:
[`docs/product-guide.md`](docs/product-guide.md).

## Feedback and ideas

Found a bug, need support for a setup the testbed cannot describe, or have an idea for a
feature? Open a [GitHub issue](https://github.com/glocker/CubeSatTestbed/issues). Include the
setup and scenario when they are relevant, remove credentials or mission-sensitive data, and
attach `--trace` output or an HTML report when it helps reproduce the behavior.

Development notes for the maintainer, and the commands used by CI, are in
[`CONTRIBUTING.md`](CONTRIBUTING.md). External contributions are welcome but not required;
an issue describing the use case is useful on its own.

## Documentation

- [Architecture](docs/architecture.md)
- [Write your own module](docs/write-your-module.md)
- [Product guide](docs/product-guide.md)
- [Config schema reference](configs/schema/module_schema.md)
- [CSP golden vectors](tests/golden_vectors/README.md)
- [Roadmap](docs/roadmap.md)
- [Contributing](CONTRIBUTING.md)
- [1.3.0 release notes](docs/releases/1.3.0/README.md)
- [1.3.0 walkthrough](docs/releases/1.3.0/walkthrough.md)
- [1.2.0 release notes](docs/releases/1.2.0/README.md)
- [Changelog](CHANGELOG.md)

## Stack

Python `>=3.11`, Pydantic, PyYAML, python-can, `uv` for dependency/environment
management, pytest + ruff + mypy for development.

## License

Apache License 2.0. See [`LICENSE`](LICENSE).
