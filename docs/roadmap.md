# Roadmap

**Current status:** 1.3.0 is the current product version. See
[`CHANGELOG.md`](https://github.com/glocker/CubeSatTestbed/blob/main/CHANGELOG.md) for release contents and the
[`docs/product-guide.md`](product-guide.md) for the current scope.

## Shipped in v1.0.0

- [x] `src/cubesat_testbed` package layout.
- [x] `uv` workflow and committed `uv.lock`.
- [x] GitHub Actions baseline: Ruff format check, Ruff lint, mypy, pytest.
- [x] Pin official libcsp `v2.1` at commit `48f7fb0`.
- [x] Build `tests/golden_vectors/bin/csp_client` in Docker.
- [x] Generate and commit `vcan0` golden-vector fixtures plus sibling
      `*.meta.toml` files under `tests/golden_vectors/`.
- [x] Add pytest fixture loader for golden vectors.
- [x] Implement the initial single-frame CSP v2 CAN codec against the fixed vectors.
- [x] In-memory bus adapter for CI/integration tests.
- [x] Deterministic DES core loop with virtual timeline.
- [x] TOML setup parser and YAML scenario runner schemas.
- [x] Initial byte-aligned signal codec.
- [x] Fault Injection Engine: state override, signal override, named faults.
- [x] Generic EPS, OBC Peer and Simple Payload modules.
- [x] Console PASS/FAIL scenario report.
- [x] SocketCAN adapter for Linux/HIL.

## Shipped in v1.1.0

- [x] **HIL runs from the CLI.** `run --realtime` gives real peers wall-clock
      time to answer, and warns when a real transport is selected without pacing.
- [x] **Wire-level frame trace.** `run --trace` writes decoded frames to
      `stderr`, including timestamps, direction, CSP fields, raw bytes and
      configured routes, without changing scenario behavior.
- [x] **Installable examples.** Examples ship in the wheel; `run --example NAME`
      runs one directly and `init [DIR]` creates an editable setup and scenario.
- [x] **Custom module extension path.**
      [`docs/write-your-module.md`](write-your-module.md) documents module behavior,
      parameters, telemetry layouts and registration, with a thermal model as a
      worked example.
- [x] **Release presentation.** Published GitHub releases, a reproducible demo,
      and CI, PyPI, license and supported-Python badges.

## Shipped in v1.2.0

- [x] **CFP2 fragmentation and reassembly.** CSP v2 packets can span multiple
      classic CAN frames, with per-node packet limits and visible drop reasons.
- [x] **Serial KISS transport.** CSP over a UART, USB-serial adapter or pty.
- [x] **ZeroMQ transport.** The testbed can join a libcsp `zmqproxy` hub; this
      uses the optional `zmq` extra.
- [x] **Self-contained HTML reports.** `run --html OUT.html` writes an offline
      report with assertion-to-frame links, a filterable decoded frame timeline,
      signal plots, dropped packets and injected bus faults.
- [x] **Deterministic bus fault injection.** Scenarios can drop, delay, corrupt,
      duplicate or reorder in-memory frames using reproducible seeded rules.
- [x] **CSP v1 support.** A setup can select CSP v1 over in-memory CAN,
      SocketCAN, KISS or ZeroMQ, independently of the CSP v2 codec path.
- [x] **Structured telemetry packets.** Multiple fields can share a packet,
      including bit fields and fixed-length arrays, with indexed assertions and
      rules.
- [x] **Requests and replies.** Simulated nodes can answer standard libcsp
      services and custom requests, while scenarios can send requests and check
      replies observed on the bus.
- [x] **libcsp interoperability coverage.** CSP v1 and v2 exchanges over CAN,
      KISS and ZeroMQ are exercised against the pinned libcsp implementation.

## Shipped in v1.3.0

- [x] **Layout import.** Fixed Kaitai Struct, documented ICD CSV and XTCE layouts
      convert into editable packet TOML with explicit unsupported-field errors.
- [x] **Executable case contract.** Packaged investigations carry versioned
      narrative, source, setup, scenario, expected-summary and provenance resources
      and run from an installed wheel.
- [x] **Stale-EPS integration case.** A synthetic baseline/failure/fixed result links
      a lost CFP2 fragment, stale OBC sample, missed shutdown deadline and freshness fix.
- [x] **Deterministic run comparison.** Stable run records and aligned comparison
      identify input differences and the first observable runtime divergence without
      claiming automatic causality.
- [x] **Evidence provenance.** Cases classify protocol evidence, public inputs,
      synthetic models and assumptions and carry those boundaries into every report.
- [x] **Public documentation and reports.** GitHub Pages publishes the docs and
      CI-regenerated reports at permanent anonymous URLs.

## Future directions

These are candidate directions rather than commitments unless a target release
is stated.


### User research and pilot teams

Continue researching the protocol versions, transports and telemetry formats
used by active missions, and work with pilot teams to validate priorities and
usability against real development workflows.

### CSP v1 loopback and broadcast characterization

Measure libcsp's loopback and broadcast behavior across CAN, KISS and ZeroMQ
before modeling it. Any implementation must distinguish bytes seen on the wire
from local delivery and avoid duplicate delivery.

### Capture and deterministic replay

Turn recorded bus traffic, including standard `candump` captures, into
repeatable regression scenarios that can run in CI without hardware.

### Interactive sessions and optional live UI

If exploratory control proves useful, begin with an interactive session or
control interface using the same commands, faults and assertions as scenario
files, and make sessions exportable as deterministic regression scenarios. A
live web UI could later be a client of that interface rather than a separate
execution model.

### Per-node telemetry periods and tick rates

Allow subsystem models and telemetry packets to run at their own configured
rates instead of sharing one global physical-step period.
