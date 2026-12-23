# CubeSatTestbed

[![CI](https://github.com/glocker/CubeSatTestbed/actions/workflows/ci.yml/badge.svg)](https://github.com/glocker/CubeSatTestbed/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/cubesat-testbed)](https://pypi.org/project/cubesat-testbed/)
[![Python](https://img.shields.io/pypi/pyversions/cubesat-testbed)](https://pypi.org/project/cubesat-testbed/)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)

A modular CubeSat subsystem emulation and hardware-in-the-loop test framework.

![Project scheme](https://raw.githubusercontent.com/glocker/CubeSatTestbed/main/docs/images/scheme.png)

**Status:** 1.2.0 is the current product version. See the
[1.2.0 release notes](docs/releases/1.2.0/README.md),
[`CHANGELOG.md`](CHANGELOG.md), and [`docs/roadmap.md`](docs/roadmap.md).

**See the result first:** open the permanent [stale-EPS failure report](https://glocker.github.io/CubeSatTestbed/reports/stale-eps-housekeeping/failure.html), follow the dropped CSP fragment to the failed shutdown invariant, then compare the [fixed report](https://glocker.github.io/CubeSatTestbed/reports/stale-eps-housekeeping/fixed.html). No install or GitHub sign-in is required.

## What this is

The framework is built around a **Device Under Test (DUT)** concept: any
subsystem (OBC, EPS, ADCS, payload, ...) can be connected as real hardware,
while every other subsystem it talks to is replaced by a configurable
software peer. Switching which node is real and which is simulated is a
config change, not a code change.

## Why

- Commercial subsystem simulators are proprietary and tied to specific
  hardware.
- Full mission simulators are often too heavy for focused subsystem
  verification.
- Hardcoded stubs inside flight code do not exercise the real bus and do not
  produce scenario-level PASS/FAIL results.

## Core ideas

1. **Universal engine, not universal subsystem models.** No single "generic
   EPS" can faithfully stand in for every real EPS board. The universal part
   is the engine: DUT/peer selection, protocol and transport adapters,
   deterministic scenario execution, fault injection and assertions. Concrete
   subsystem behavior lives in modules — including yours: a module registered
   from your own package is nameable in setup TOML, tunable, ticked and
   observed over the bus exactly like the built-in ones. See
   [`docs/write-your-module.md`](docs/write-your-module.md).
2. **DUT + switchable node modes.** Every node is `simulated` (a module
   inside `cubesat_testbed` emulates the subsystem), `software` (an external
   implementation runs as a peer), or `hardware` (a real board through a bus
   adapter).
3. **Deterministic scenarios with PASS/FAIL reports.** Scenarios are
   declarative YAML scripts: inject a fault, wait in virtual time, send a
   command, assert telemetry. The runner is built on virtual time and
   produces a PASS/FAIL report per assertion.

See [`docs/architecture.md`](docs/architecture.md) for the full layer
breakdown. The [public documentation site](https://glocker.github.io/CubeSatTestbed/)
includes permanent [passing and deliberately failing HTML reports](https://glocker.github.io/CubeSatTestbed/reports/), including the frame behind each assertion. CI regenerates the published files; they are never hand-edited.

## Quickstart

![Demo of a full run](https://raw.githubusercontent.com/glocker/CubeSatTestbed/main/docs/images/demo.gif)

One run end to end: install, a PASS with its exit code, the wire trace proving
assertions read frames off the bus, a thermal module closing a heater loop, and
a deliberate failure exiting 1. The scripted commands match 1.2.0; the cast
itself is re-recordable from [`docs/demo/`](docs/demo/).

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

## Reproduce an investigation (unreleased)

One lost CAN fragment leaves the OBC reading 8 V when the simulated EPS is sending
5 V. Reproduce the intact, failing and fixed runs from the current checkout:

```sh
uv run cubesat-testbed case list
uv run cubesat-testbed case show stale-eps-housekeeping
uv run cubesat-testbed case run stale-eps-housekeeping --html-dir reports
```

Open the public [failure report](https://glocker.github.io/CubeSatTestbed/reports/stale-eps-housekeeping/failure.html) and follow the dropped fragment to the stale sample and late command. The linked [fixed report](https://glocker.github.io/CubeSatTestbed/reports/stale-eps-housekeeping/fixed.html) shows the same loss with a freshness policy. The [CI workflow](https://github.com/glocker/CubeSatTestbed/actions/workflows/ci.yml) also keeps a short-lived downloadable artifact. The complete case returns 0 only
when the expected PASS / FAIL / PASS is reproduced. This is a synthetic case,
not a mission incident. Its machine-validated [evidence provenance](docs/evidence-provenance.md)
classifies protocol evidence separately from synthetic models and assumptions.
[Copy it and adapt it for CI](docs/case-studies.md).

To keep evidence from any run and find its first observable difference later:

```sh
uv run cubesat-testbed run --config setup.toml --scenario scenario.yaml --record run.json
uv run cubesat-testbed compare baseline.json run.json --html comparison.html
```

Comparison reports chronology and explicit frame provenance, not inferred root
cause. See [run records and deterministic comparison](docs/run-comparison.md).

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

- `mode = "simulated"` — this node runs entirely inside the testbed. Switch to
  `"hardware"` later to point the same setup at a real board over SocketCAN —
  no code changes.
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

## Hardware in the loop

Point the same scenario at a real bus: switch the node under test to
`mode = "hardware"`, declare a SocketCAN transport, and run with `--realtime`.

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

`--realtime` is what makes a HIL run work: without it the engine jumps
straight through virtual time and a real board never gets wall-clock time to
answer. A `socketcan` setup run without the flag therefore warns on `stderr`.
Under `--realtime`, a scenario that waits `30s` really does take 30 seconds.

Who a frame is addressed to matters on a real bus, because a real node only receives frames
carrying its own CSP address. For the telemetry of a *simulated* node that a real OBC (or any
other real node) has to receive, name the receiver in the mapping with `to = "obc"`; a *real*
board's telemetry is matched whatever it is addressed to unless you name a node. Details in
[`docs/product-guide.md`](docs/product-guide.md#who-a-telemetry-frame-is-addressed-to).

Add `--trace` when a HIL run misbehaves: on SocketCAN the adapter never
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
- Transports: in-memory (CI/tests), SocketCAN (Linux HIL), serial KISS (UART,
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
- [1.2.0 release notes](docs/releases/1.2.0/README.md)
- [Changelog](CHANGELOG.md)

## Stack

Python `>=3.11`, Pydantic, PyYAML, python-can, `uv` for dependency/environment
management, pytest + ruff + mypy for development.

## License

Apache License 2.0. See [`LICENSE`](LICENSE).
