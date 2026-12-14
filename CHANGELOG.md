# Changelog

All notable changes to this project are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versioning follows [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Requests and replies. A simulated node answers libcsp's standard services when
  `[nodes.<node>.services]` switches them on (`ping` echoes, `uptime`, `memfree` and `buf_free`
  reply with a 4-byte big-endian number, as `csp_service_handler` does), and requests of its own
  declared under `[nodes.<node>.requests.<name>]` (a port, an optional payload, and the packet the
  reply is laid out like). A module answers through an optional `answer_request` hook, or from its
  `telemetry()` without one. Replies go back as libcsp's `csp_sendto_reply` sends them; a CRC32
  request gets a CRC32 reply, and an HMAC/XTEA/RDP request is a reported drop
  (`reason=unanswerable`). A packet with `periodic = false` is only a reply layout, never
  beaconed. See [`docs/v1-scope.md`](docs/v1-scope.md#requests-and-replies).
- A `request` scenario step: send a service or a configured request from a simulated node to any
  node, real or simulated, wait up to `timeout` for the reply on the bus and check decoded reply
  fields with `expect`. Each result counts like an assertion (text, `--json`, JUnit, HTML report
  linked to the reply frame), and `--trace` names request and reply frames.
- A packaged `requests` example, and `csp_ping` (libcsp's own `csp_ping()`) plus a `services`
  mode of `csp_rx` (libcsp's `csp_service_handler`) as repository-built helpers. Twelve more
  `libcsp`-marked interop cases: a real libcsp node pings a simulated node and gets the echo, and
  a scenario pings a real libcsp node and reads its reply, over CAN, KISS and ZeroMQ, CSP v1 and
  v2.
- Telemetry packets carrying several signals. `[nodes.<node>.packets.<name>]` declares the
  addressing once (ports, `to`, priority, flags) and each `.fields.<field>` one signal's place in
  the payload, so a housekeeping struct is sent as one CSP packet and decoded field by field, the
  way a real board sends it. The single-signal `[nodes.<node>.telemetry.<name>]` form is the
  shorthand for a one-field packet; existing setups run unchanged. The trace names every field
  of a packet on one line. See [`docs/v1-scope.md`](docs/v1-scope.md#telemetry-wire-encoding).
- Bit fields and fixed-length arrays in the signal codec. A bit field gives `bit_offset` (0-7,
  from the byte's most significant bit) and `bit_length` (1-64) instead of `length` and is read
  most significant bit first, across byte boundaries, as Kaitai Struct and CCSDS do; signed bit
  fields are two's complement. `count = N` makes any field an array of N back-to-back elements;
  its value is a tuple, and `<signal>[i]` names one element in assertions and OBC rules (each
  element is also plotted in the HTML report). A `bool` packs as 1/0 into an integer field.
- A packaged `eps-housekeeping` example: seven EPS signals in one 25-byte packet, including an
  array of cell voltages and two bit fields, with an OBC rule on one element of the array.
  `generic_eps` reports the new `cell_voltages_v` (two series cells; the `battery_cell_dead`
  fault drops the last one).
- Layout vectors (`tests/layout_vectors/`): the codec is checked against bytes it did not
  produce, a QUBE beacon decoded by the Kaitai Struct parser of `satnogs-decoders` and the CSP
  v1/v2 headers libcsp wrote into the golden vectors, read as cross-byte bit fields.
- A packaged `csp-v1` example (`cubesat-testbed run --example csp-v1`): the default satellite as
  CSP v1, with its `--trace` showing the CFP1 frames and the telemetry addressed to the OBC.
- `csp_rx`, a repository-built libcsp node that only listens (CAN, KISS or ZeroMQ, CSP v1 or v2),
  and `tests/test_libcsp_interop.py`: twelve cases (three links, two protocol versions, both
  directions) in which a real libcsp node exchanges packets with the CLI. They run in the vector
  container behind the `libcsp` pytest marker; see `tests/README.md`.
- CSP v1, selected from the setup with `protocol_version = 1` (default 2) and carried by every
  transport: CFP1 frames over `in-memory` and `socketcan`, and one frame or message per packet
  over `kiss` and `zmq`, with a separate codec for each (`protocol/csp_v1_kiss.py`,
  `protocol/csp_v1_zmq.py`; the KISS CRC-32C is still always appended, the ZeroMQ message starts
  with the destination address). The whole run is then CSP v1: the runner, the
  OBC Peer, `--trace` (`cfp=begin|more|end rem=N id=I`), dropped packets, the HTML report and
  bus faults (in-memory) all work on v1 frames. Setup validation refuses what v1 cannot carry:
  addresses above 30 and the broadcast address 31. A packet
  longer than the receiving node's `max_packet_bytes` is reported once, at its first frame. A
  SocketCAN adapter refuses a frame of the other protocol version. See
  [`docs/v1-scope.md`](docs/v1-scope.md#csp-v1).
- `cubesat_testbed.protocol.csp_v1`: a libcsp-compatible CSP v1 codec for CAN. The 4-byte
  big-endian header (5-bit addresses, 6-bit ports, 8 flag bits), CFP1 fragmentation
  (`fragment_packet`, `CspV1Fragmenter`, whose 10-bit packet identification counts per node and
  wraps) and reassembly in virtual time (`CspV1Reassembler`: remaining-frames countdown, length
  field, one-second timeout, every drop reported with a reason). A separate code path that
  shares nothing with the v2 codec, and is verified frame for frame against the CSP v1 golden
  vectors.
- CFP2 fragmentation and reassembly for CSP v2 over CAN. A packet longer than
  one CAN frame -- more than 4 payload bytes, or any payload with a CRC32/HMAC
  trailer -- is now sent as several frames and rebuilt at the receiver, as
  libcsp `v2.1` does, instead of being rejected. Layout, counters and the
  `frame_count` wrap are fixed by eleven new multi-frame golden vectors
  captured from libcsp on `vcan0`.
- `max_packet_bytes` per node (default 256, libcsp's `CSP_BUFFER_SIZE`): the
  largest payload a node can send or reassemble. A receiving node drops an
  over-long packet.
- Dropped packets are reported, never silent: `DROP` lines and a
  `dropped_packets=N` summary field in text output, a `dropped_packets` list in
  `--json`, and `DROP` lines in `--trace` (which also traces each fragment).
  Reasons: `overflow`, `frame_lost`, `orphan_fragment`, `restarted`, `malformed`,
  `timeout` (one virtual second).
- `csp_client -n` (back-to-back packets) and payloads up to 200 bytes, for
  generating multi-frame vectors.

- Serial KISS transport (`transport.type = "kiss"`): CSP v2 over a UART,
  USB-serial adapter or pty, framed as libcsp `v2.1` frames it. Layout, escaping
  and the CRC32 (CRC-32C over the payload, appended to every frame whether or not
  `CSP_FLAG_CRC32` is set) are fixed by fourteen KISS golden vectors captured from
  libcsp. Packets for simulated nodes are delivered inside the testbed; packets for
  `software`/`hardware` nodes go out on the line. Frames the line rejects (bad
  CRC32, too short, oversized) are reported as dropped packets. The serial port is
  opened with the standard library's `termios`; no new dependency. See
  [`docs/v1-scope.md`](docs/v1-scope.md#serial-kiss-transport).
- ZeroMQ transport (`transport.type = "zmq"`): the testbed as a client of a libcsp
  `zmqproxy` hub, so an unmodified libcsp process can exchange CSP v2 packets with a
  simulated node. A message is the 6-byte header plus the payload with no CRC32,
  framing or topic, as fixed by twelve ZeroMQ golden vectors captured from libcsp
  through its own hub. Needs the optional extra: `pip install 'cubesat-testbed[zmq]'`
  (`pyzmq` is imported only when the transport is used). Packets for simulated nodes
  stay inside the testbed; the hub's echo of the testbed's own publications is
  ignored; messages the link rejects are reported as dropped packets. See
  [`docs/v1-scope.md`](docs/v1-scope.md#zeromq-transport).
- The whole-packet links (KISS, ZMQ) share one routing and delivery implementation
  (`transport/whole_packet.py`); KISS behaviour is unchanged.
- `run --html PATH`: a self-contained HTML report of the run, as one offline file for a CI
  artifact or a colleague. It links each assertion to the frame its value was decoded
  from (a failing assertion leads straight to the frame that carried the wrong value),
  shows the decoded frame timeline with the scenario steps and dropped packets and filters
  by direction, node, port and text, and plots every numeric signal over virtual time with
  the assertions marked. It needs no server and no network, is readable with scripting
  off, is written even when assertions fail or the run aborts, composes with `--json`,
  `--quiet` and `--trace`, and is byte-identical for the same run. See
  [`docs/v1-scope.md`](docs/v1-scope.md#html-report).
- `--trace` shows a whole-packet frame as one line (`link=serial|zmq|local`).
- `run` warns on stderr, as for SocketCAN, when a `kiss` or `zmq` transport is used
  without `--realtime`.
- `TransportAdapter.new_sender()` and `take_drops()`: how a packet becomes frames, and
  what a link discarded, are now the transport's business, so the runner and OBC
  Peer work unchanged over CAN and serial.
- Bus fault injection. Faults used to stop at the module boundary; now the in-memory
  bus can fail too. `[bus_faults]` in the setup (a `seed` and `[[bus_faults.rules]]`) and
  `inject_bus_fault` scenario steps apply `drop`, `delay`, `corrupt`, `duplicate` and
  `reorder` rules to CAN frames, on send (`direction = "tx"`) or on receive (`"rx"`),
  selected by `port`, `source_port`, `source`, `destination` and the `nth` matching
  frame (with `count`) or a `probability`. A rule on a port reaches every fragment of a
  multi-frame packet, so `nth` can drop exactly one fragment and the receiver reports
  the loss as `frame_lost`/`timeout`. Delays are virtual-time events; every random
  choice comes from a generator seeded from `seed` and the rule's position, so the same
  seed gives a byte-identical `--trace`. Every injected fault is reported: `FAULT`
  lines in `--trace` (right after the `TX` line of the frame concerned) and in the text
  output, `bus_faults` and `bus_fault_seed` in `--json` and on the run result, rows in
  the HTML report. In-memory transport only: the setup is rejected on `socketcan`, `kiss`
  and `zmq`, which run on wall-clock time. See
  [`docs/v1-scope.md`](docs/v1-scope.md#bus-faults).

### Changed (internal)

- CSP v1 golden vectors: twenty captures over CAN under `tests/golden_vectors/csp_v1/can/`,
  thirteen over KISS and eleven over ZeroMQ, taken from the pinned libcsp `v2.1` (which speaks
  both protocol versions at run time) through the new `csp_client -v 1`. They are regenerated and diffed in CI and verified
  against the CFP1 layout by `tests/test_golden_vectors_csp_v1.py`.
- The `--trace` line is now rendered from a structured `FrameRecord`
  (`transport.tracing.describe_frame` / `format_frame_record`) instead of being built as
  text directly; the output is unchanged. `TracingTransportAdapter` takes an optional
  `observer`, and its `stream` is now optional.

### Fixed

- `SignalLayout` now rejects a non-`SignalField` element with an indexed `SignalLayoutError`
  instead of leaking an `AttributeError` while validating field names.
- `SignalField.pack_into()` now rejects a destination buffer that is too short before writing.
  Python slice assignment previously let a byte-aligned field silently append its bytes at the
  wrong offset; bit fields could likewise operate on an incomplete span.
- An unwritable `--junit-xml` path now produces a normal CLI report error and exit code 2
  instead of an uncaught traceback. If the run already failed or was interrupted, a JUnit write
  failure is only a warning and no longer hides the original error or interrupt.
- The CLI warns when a simulated node's periodic telemetry has no `to` destination on
  SocketCAN, KISS or ZeroMQ: the packet is addressed to its sender, so a real peer cannot
  receive it. In-memory runs, external-node telemetry and explicitly addressed packets are
  unchanged.
- On a real-time run a `request` step ends as soon as its reply arrives instead of waiting out
  the physical step (up to a second per request against a real peer), and its result adds the
  measured round trip in wall-clock milliseconds. Virtual-time runs and `--trace` are unchanged.
- A reply that no longer fits the answering node's `max_packet_bytes` once a CRC32 request's
  trailer is added is reported as a dropped packet (`reason=overflow`) instead of aborting the
  run with a raw codec error.
- `--trace` says why a service request to a simulated node gets no answer: `request ping to eps
  (not answered: [nodes.eps.services] ping is off)`.
- A `request` step takes `priority` and `flags` (CRC32 only; HMAC, XTEA and RDP are refused when
  the scenario loads). With CRC32 the request carries a trailer and the reply's trailer is
  checked over the payload, as libcsp `v2.1` computes it; a wrong one fails the step with
  "CRC32 mismatch". Before, every request went out at priority 2 with no flags.
- A configured request sent with the CRC32 flag is matched on its payload without the 4-byte
  trailer, and `answer_request` gets the payload without it. Before, two requests on one port told
  apart by `payload_hex` were not recognised at all with CRC32, and the node never answered.
- A packet that matches no route and uses port 1, 3, 5 or 6 is warned about and traced as
  `unrouted` again, unless it really is a service request or reply (its other port is ephemeral,
  17-63). The request/reply support briefly took every such packet for service traffic, so a
  board's unmapped telemetry on port 1 was silently swallowed and traced as `request ping`.
  Configured requests follow the same rule.
- On SocketCAN, a frame addressed to a simulated node now reaches it: Linux does not return a
  socket's own frames unless `receive_own_messages` is set, so a command, a `request` step or a
  reply between two simulated nodes used to vanish (a request failed with "no reply"), and an
  OBC rule never saw a simulated EPS's self-addressed telemetry. The adapter now hands such
  frames back itself, still sending them on the bus; with `receive_own_messages = true` the
  kernel's echo is used as before.
- Two telemetry signals of one node on the same source and destination ports (the shape of a real
  housekeeping packet, which each signal being its own packet cannot describe) passed validation
  and then aborted the run at the first telemetry frame with "matches multiple configured
  routes". The setup is now refused when it loads, naming both mappings and the ports. A mapping
  without `to` overlaps every other mapping on the same ports, since it matches whatever the
  destination is; mappings that name different nodes with `to` stay distinct. Commands get the
  same check where it can be decided from the setup: two commands from one node that send the
  same bytes (same target, ports and `payload_hex`) are refused, while commands that share ports
  and differ in payload (power on, power off) remain fine.
- Telemetry was addressed to its own sender, so on a real bus it could not travel in either
  direction. A real EPS that sends its housekeeping to the OBC (`src=2 dst=1`) matched no
  telemetry route, was dropped as an unknown frame and left the assertion "never observed on
  the bus"; and a simulated node's telemetry (`src=2 dst=2`) was filtered out by the CAN driver
  of any real OBC. A telemetry mapping now takes `to = "<node>"`, which addresses a simulated
  node's frames to that node, and a signal sent by a real node is matched on the sender's
  address and the ports whatever the frame is addressed to (only a mapping that names `to`
  also requires the destination). Without `to` a simulated node's telemetry is still sent to
  itself, so existing setups behave as before. Reproduced and fixed on a real `vcan0` against
  libcsp `v2.1` as both CSP v1 and v2, with new `socketcan` tests. See
  [`docs/v1-scope.md`](docs/v1-scope.md#who-a-telemetry-frame-is-addressed-to).
- A configured command whose target is a `software`/`hardware` node no longer aborts
  the run with `simulated module '<node>' is not available`. Two situations triggered it:
  the testbed overhearing a real peer send that command to another real peer (on
  SocketCAN, on a ZeroMQ hub, which shows every peer's traffic, or on the in-memory
  bus), and `send_command` towards an external node on the in-memory bus, which hands
  the testbed's own frame back to it. Such a command is now only observed: `--trace`
  still names its route, and nothing is delivered because no model of ours owns the
  target. A command to a simulated node is delivered exactly as before, and an ambiguous
  route is still a hard error. The semantic payload of a command sent to an external
  node is no longer kept in memory for the life of the runner.
- KISS: a payload of 253-256 bytes passed config validation and the sender's size
  check, then failed mid-run with a raw `TransportError`, because the 4-byte CRC32
  shares the packet buffer with the payload. The limit is now `max_packet_bytes − 4`
  everywhere it is checked: a command that can leave on the line is rejected when the
  config loads (a command to a simulated node is unaffected), the sender refuses it
  with a clear message, and the receiving node's limit agrees. New
  `TransportAdapter.payload_limit()` is the one place that answer lives.

### Changed

- Fields of one telemetry packet that overlap, a packet longer than its node's
  `max_packet_bytes`, an index past the end of an array (or on a scalar signal) in a scenario,
  and an OBC rule naming a whole array are refused when the setup or scenario loads; a rule
  from a rules file is checked when the run is built. A module that reports no value for a
  configured field now fails with a message naming the field and the packet instead of a bare
  `KeyError`.
- A telemetry payload the signal's codec cannot read (an enum value with no label, say a
  byte a bus fault corrupted) is now a reported dropped packet (`reason=undecodable`,
  in `--trace`, the text output, `--json` and the HTML report) and the run goes on, instead
  of ending with an execution error.
- A command `payload_hex` or telemetry layout longer than 4 bytes is accepted;
  the former 4-byte limit is replaced by the sending node's `max_packet_bytes`.
- `ObcPeerNamedCommand.encode()` returns the tuple of frames carrying the command
  rather than one frame; `ObcPeerActionResult.command_envelope` is the last
  frame and `command_envelopes` lists them all.

## [1.1.0] - 2026-08-03

Two things changed shape in this release. The CLI became a tool you can
actually use on its own: install it, run a packaged example, drive real
hardware over SocketCAN, and read the decoded frames it exchanged. And modules
became a real extension point rather than a documented intention -- the module
types that ship here are registered through the same public call your own
module uses.

### Added

- Runnable examples inside the package. `pip install cubesat-testbed` used to
  install a CLI with nothing to feed it, because every setup and scenario
  lived in the repository. They now ship in the wheel as
  `cubesat_testbed.examples`: `default`, `socketcan-hil`, `module-params` and
  `thermal-heater`. See
  [`docs/v1-scope.md`](docs/v1-scope.md#packaged-examples).
- `cubesat-testbed run --example NAME`: runs a packaged example in place,
  without naming any paths, so a fresh install is one command away from a
  PASS. It replaces `--config`/`--scenario`, which are no longer required
  flags; combining the two is rejected.
- `cubesat-testbed init [DIR]`: copies an example -- setup, scenario and a
  README explaining them -- into `DIR` to edit, and prints the exact command
  to run it, including any flags that example needs. `--example NAME` selects
  one, `--list` shows the catalogue, and existing files are never overwritten
  without `--force`. The check happens before any file is written, so a
  refused `init` leaves the directory untouched.
- `cubesat-testbed run --realtime`: runs the scenario on a `RealTimeClock`
  instead of the default `VirtualClock`, pacing virtual time against
  wall-clock time so a real `software`/`hardware` peer gets a window to
  answer. Hardware-in-the-loop runs no longer require Python glue -- a
  `socketcan` setup config plus this flag is the whole path. See
  [`docs/v1-scope.md`](docs/v1-scope.md#hardware-in-the-loop-from-the-cli).
- A `stderr` warning when the setup config declares a `socketcan` transport
  but `--realtime` was not passed: the run would otherwise jump straight
  through virtual time and never hear a real peer. It stays a warning, not an
  error, because a SocketCAN setup whose nodes are all `simulated` runs
  correctly unpaced.
- `cubesat-testbed run --trace`: writes one decoded line per CAN frame to
  `stderr` -- virtual timestamp, direction, CSP v2 header fields, the raw CAN
  data and CSP payload bytes, and the configured command route or decoded
  telemetry signal the frame carries. A failing scenario can now be diagnosed
  from CLI output alone. See
  [`docs/v1-scope.md`](docs/v1-scope.md#wire-level-frame-trace).
- `TracingTransportAdapter`, a transport wrapper that traces every frame in
  both directions. It sits at the transport boundary, so it also sees frames an
  OBC Peer module sends straight to the bus, and outgoing frames on SocketCAN,
  which the adapter never receives back. `build_runtime`/`run_scenario`/
  `run_scenario_files` take a `trace` stream to enable it from the Python API.
- A documented, tested path to writing your own subsystem module:
  [`docs/writing-a-module.md`](docs/writing-a-module.md). It covers the
  module/FSM contract, the config dataclass that doubles as the
  `[nodes.<node>.params]` schema, the model/telemetry split that makes fault
  injection work, telemetry wire layouts, registration, and closing a control
  loop over the bus.
- `cubesat-testbed run --module-import MODULE`: imports a Python module before
  the setup config is parsed, so the module types it registers can be named as
  `module_type` values. Repeatable, and the working directory is importable, so
  a plain `my_modules.py` next to `setup.toml` works without packaging
  anything.
- `thermal_rc`, a lumped-capacitance (RC) thermal module with a commandable
  heater, three named faults (`heater_stuck_off`, `heater_stuck_on`,
  `radiator_degraded`) and a config that refuses an integration step long
  enough to make explicit Euler oscillate. It is the worked example behind the
  document above and the fourth built-in module.
- The `thermal-heater` packaged example: an OBC heater loop that closes
  entirely over the CSP bus -- telemetry out, rule, command back in -- with no
  Python wiring between the two modules.
- A recorded demo in the README: one run showing the install, a PASS with its
  exit code, the `--trace` wire output including the OBC's own command frame, a
  thermal module closing a heater loop, and a deliberate failure exiting 1. The
  session is scripted rather than hand-recorded, so it can be reproduced when
  the CLI's output changes -- see [`docs/demo/`](docs/demo/).
- `tests/test_hil_demo.py` now drives the `socketcan-hil` example
  end to end through the CLI itself, with an external peer answering on
  `vcan0` in real time, and pins the unpaced run's miss-plus-warning
  behaviour alongside it.

### Changed

- `cubesat_testbed.modules.registry` is now a real extension point rather than
  a params-validation table. `register_module(module_type, factory, ...)`
  registers a module type's factory, its `params` config class and its build
  order; `build_runtime` constructs every module through it. The modules that
  ship in the package are registered through the same public call, so a
  third-party module type is nameable in setup TOML, tunable through `params`,
  built, ticked and observed over the bus with no change to this package.
  Previously `module_type` was a closed enum with hardcoded construction in
  `build_runtime`, which made the documented third-party path unreachable.
- `NodeConfig.module_type` and `NodeParticipant.module_type` are now `str`
  rather than `ModuleType`. `ModuleType` remains as the constants for the
  module types that ship here; because it is a `str` enum, existing
  comparisons against it keep working.
- `ObcRule`-to-`ObcPeerRule` conversion moved from `scenario/runner.py` to
  `modules/obc_peer.py` as `obc_peer_rules_from_config`, next to the runtime
  type it produces.
- A module now only needs `telemetry()` for the runner to encode its values
  onto the bus; `emit_telemetry()` is no longer also required. It is never
  called by the runner, and requiring it silently excluded otherwise correct
  modules from publishing anything.
- The README quickstart leads with `pip install cubesat-testbed` and
  `cubesat-testbed run --example default`; the clone-and-`uv sync` flow is now
  the contributor route, documented in `CONTRIBUTING.md`.
- The top-level `configs/` example files moved into
  `src/cubesat_testbed/examples/`, each example a directory of `setup.toml`,
  `scenario.yaml` and `README.md`. `configs/schema/module_schema.md` stays put.
  The test suite addresses the examples through the package instead of through
  `configs/` path literals, and so no longer depends on the directory pytest
  is invoked from.
- The README status line, the changelog's versioning note and the
  `Development Status` trove classifier no longer disagree about what has
  shipped; `pre-v1, under active development` is gone, and the classifier
  reaches PyPI with this release.
- CI, PyPI, supported-Python and license badges on the README.

### Fixed

- `build_runtime` attaches the runtime's `FaultInjectionEngine` to a module
  whose factory did not pass one. Without it, every state override, signal
  override and named fault against that node silently did nothing, so a
  scenario would pass or fail for the wrong reason.
- `run_scenario`/`run_scenario_files` now close the transport they built when
  the scenario ends -- pass, fail or raise -- so a HIL run hands its CAN
  socket back instead of leaking it. `TransportAdapter.close()` is part of the
  transport interface, defaulting to a no-op for in-process adapters.
- The nightly golden-vector job now runs. It had never been green: the runner's
  kernel image carries no CAN modules, so the container could not create
  `vcan0` and exited during startup, which surfaced one step later as
  `service "libcsp-vectors" is not running`. The workflow installs the matching
  `linux-modules-extra`, checks the container survived startup, prints its
  entrypoint output, and runs when its own definition changes. Freshly built
  libcsp `v2.1` (`48f7fb0`) is once again verified byte-for-byte against the
  committed fixtures on a schedule.

## [1.0.0] - 2026-07-31

First versioned release. Everything below has landed on `main` and is
included in v1.

### Added

- Deterministic discrete-event simulation engine with virtual time.
- libcsp-compatible CSP v2 single-frame codec, validated against
  repository-owned golden vectors generated from official libcsp `v2.1`.
- Dockerized golden-vector generation workflow (`vcan0` + `candump`), with a
  committed vector matrix covering priority, address truncation, payload
  bounds, CRC32/HMAC flags, and reversed source/destination, plus a nightly
  CI job that rebuilds libcsp and fails on drift from the committed fixtures.
- In-memory transport adapter for CI/tests and a SocketCAN adapter for
  Linux/HIL.
- Pydantic schemas for TOML setup config and YAML scenario scripts.
- Byte-aligned scalar signal codec (offsets, endianness, scale/offset).
- Passive fault injection engine (state override, signal override, named
  faults).
- Generic EPS, Simple Payload, and OBC Peer (rule engine) simulated modules.
- Scenario runner with deterministic PASS/FAIL assertions.
- `cubesat-testbed run` CLI with `--json`, `--quiet`, and CI-friendly exit
  codes.
- `--junit-xml PATH` CLI flag: writes a JUnit XML report (one `<testcase>`
  per assertion, `<failure>`/`<error>` elements as appropriate) so CI systems
  render PASS/FAIL natively without a custom parser. Execution errors and
  interrupts still produce a report instead of leaving no file.
- Per-node `[nodes.<node>.params]` TOML table overriding a simulated module's
  own tunable parameters (e.g. EPS battery capacity, power-mode thresholds),
  validated against that module's configuration object. Third-party module
  types register in `cubesat_testbed.modules.registry.MODULE_PARAM_CONFIGS` to
  support the same mechanism.

### Changed

- **Breaking:** `VirtualTime`'s base unit changed from virtual seconds to
  microseconds, enabling sub-second scenario timing. Every non-zero duration
  (`duration`, `virtual_time`, `timeout`, `for`, `cooldown`) now requires an
  explicit unit (`s`, `ms`, or `us`); a bare non-zero integer is rejected with
  a validation error instead of being silently reinterpreted. See
  [`docs/v1-scope.md`](docs/v1-scope.md#virtual-time-duration-units).
- The scenario runner no longer drives module ticking, telemetry emission, and
  fault-cycle advancement through a per-second Python loop inside `wait()`.
  These now run on a recurring DES engine timer, so `wait()` jumps directly to
  its target virtual time instead of stepping through it one unit at a time.
- A received CSP frame with no configured route is now a `RuntimeWarning` and
  is dropped, not a scenario-ending error — real CAN buses routinely carry
  frames the testbed does not own.
- **Breaking:** telemetry mappings (`[nodes.<node>.telemetry.<name>]`) now
  require a byte-aligned wire layout (`offset`, `length`, `type`; optional
  `endian`/`scale`/`offset_value`/`enum`). Configured telemetry is encoded
  through `cubesat_testbed.protocol.signal_codec` into its own single-frame
  CSP payload and sent on the bus every physical step; assertions and the OBC
  rule engine only ever observe telemetry by decoding that frame back, the
  same path a real bus listener or hardware peer would use. Assertions no
  longer fall back to reading a module's Python state directly. See
  [`docs/v1-scope.md`](docs/v1-scope.md#telemetry-wire-encoding).
- A telemetry signal that has not yet been observed on the bus is treated as
  a retryable "not matching yet" condition within an assertion's timeout
  window (like a real bus listener that simply hasn't seen a frame yet),
  rather than an immediate error; it only becomes a failed assertion, with an
  explicit "was never observed" detail, once the timeout is reached.
- **Breaking:** OBC Peer rules are now configured, not hardcoded. An
  `obc_peer` node's threshold rules come from its own
  `[nodes.<node>.rules.*]` setup config; the built-in `low_battery_shed_payload`
  default rule and the `--no-default-obc-rules` / `install_default_obc_rules`
  flag are removed. `configs/default_satellite.toml` now declares that rule
  explicitly. `cubesat-testbed run --rules PATH` (or `obc_rules=`/
  `build_obc_rules_from_file()` for library callers) overrides a node's rules
  wholesale from a standalone rules file, for example to run the same
  satellite/testbed setup against several different FDIR rule sets. See
  [`configs/schema/module_schema.md`](configs/schema/module_schema.md#obc-peer-rules).
- `build_runtime` (a new, more general sibling of `build_in_memory_runtime`,
  which stays as a thin backward-compatible in-memory-only wrapper) builds a
  scenario runtime from either transport type, not just in-memory: which
  nodes get a locally simulated module now comes from the new
  `cubesat_testbed.dut.manager.resolve_participants`, the single place that
  decision is made, instead of scattered inline `node.mode`/`node.module_type`
  checks.
- `TransportAdapter.receive()` accepts an optional `timeout` (real seconds) to
  block for an incoming frame instead of only ever polling once;
  `SocketCanAdapter` passes it through to `python-can`'s own blocking
  `recv(timeout=...)`, and `InMemoryBusAdapter` sleeps out the full timeout on
  an empty queue (there is no producer to wait for, but the wall-clock time
  still needs to genuinely pass for real-time pacing to work when rehearsed
  against the in-memory bus).
- New `cubesat_testbed.clock`: `VirtualClock` (default; `wait()` jumps
  straight to its target virtual time, as always) and `RealTimeClock` (paces
  `wait()` against wall-clock time, so a HIL run against a real
  `software`/`hardware` peer gets a realistic window to respond instead of
  the run blasting through virtual time instantly). Pass `clock=` to
  `run_scenario`/`run_scenario_files`/`build_runtime`. See
  [`docs/v1-scope.md`](docs/v1-scope.md#dut-selection-and-hil).
- `tests/test_hil_demo.py`: an end-to-end demo (run with
  `CUBESAT_TESTBED_SOCKETCAN_INTERFACE=vcan0 uv run pytest -m socketcan`)
  replaying the project's committed golden-vector ping over `vcan0` and
  confirming `build_runtime`'s `SocketCanAdapter` receives and decodes real
  libcsp-produced bytes, and that a command frame arriving the same way
  reaches and mutates the correct simulated module through the full scenario
  runner delivery path -- no physical board required.
