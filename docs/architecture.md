# Architecture

`cubesat_testbed` is organized as a deterministic event-driven testbed. The code
lives under `src/cubesat_testbed`.

## Package layout

```text
src/cubesat_testbed/
  engine.py               # Discrete-event simulation dispatcher
  clock.py                # VirtualClock / RealTimeClock: paces wait() for HIL
  fault_injection.py      # Passive fault executor
  config/parser.py        # TOML setup + YAML scenario parsing
  scenario/runner.py      # Scenario orchestration over virtual time
  scenario/assertions.py  # PASS/FAIL assertion primitives
  dut/manager.py          # Node mode -> DUT participant resolution
  protocol/csp_v2.py      # libcsp-compatible CSP v2 codec
  protocol/csp_v1.py      # libcsp-compatible CSP v1 codec over CAN (CFP1), independent of csp_v2
  protocol/csp_v1_packet.py # whole-packet frame shared by the v1 KISS and ZeroMQ codecs
  protocol/csp_v1_kiss.py # CSP v1 KISS framing, CRC-32C and receive state machine
  protocol/csp_v1_zmq.py  # CSP v1 ZeroMQ message layout (destination byte, header, payload)
  protocol/signal_codec.py    # Signal codec: byte and bit fields, arrays
  protocol/telemetry_codec.py # Bridges TelemetryMapping config to signal_codec
  transport/base.py       # Bus adapter interface
  transport/factory.py    # Config-to-adapter construction
  transport/in_memory.py  # CI/local in-memory bus
  transport/can_protocol.py # which CSP version a CAN link speaks: sender, reassembler, frame type
  transport/whole_packet_protocol.py # the same for KISS and ZeroMQ: codecs, sender, frame type
  transport/faults.py     # bus fault decorator: drop/delay/corrupt/duplicate/reorder frames
  transport/socketcan.py  # Linux SocketCAN adapter
  transport/kiss.py       # serial KISS adapter (whole CSP packets, local delivery)
  transport/serial_line.py # termios serial line (tty or pty), standard library only
  transport/whole_packet.py # routing shared by the whole-packet links (KISS, ZMQ)
  report/recorder.py      # observer that records a run for the HTML report
  report/html_report.py   # renders the recording as one self-contained HTML file
  transport/zmq.py        # ZeroMQ adapter: a client of a libcsp zmqproxy hub
  transport/zmq_link.py   # pyzmq PUB/SUB connection (optional `zmq` extra)
  protocol/csp_v2_packet.py # whole-packet frame and 6-byte header shared by KISS and ZMQ
  protocol/csp_v2_zmq.py  # ZeroMQ message layout (header + payload)
  protocol/csp_v2_kiss.py # KISS framing, CRC-32C and the receive state machine
  modules/base.py         # Module/FSM contract
  modules/registry.py     # module_type registry: factories, params, build order
  modules/eps.py          # Generic EPS model
  modules/payload.py      # Simple payload model
  modules/thermal.py      # RC thermal node with a commandable heater
  modules/obc_peer.py     # Stateless OBC rule engine
```

## Layers

1. **DES engine** (`cubesat_testbed.engine`)
   - Owns virtual time and event ordering.
   - Dispatches timer, bus, telemetry, command, scenario and fault events.
   - Does not use wall-clock `sleep()` as the model update mechanism; virtual
     time always jumps directly to the next scheduled event.

2. **DUT/node manager** (`cubesat_testbed.dut.manager`)
   - `resolve_participants(setup)` maps every configured node to one
     `NodeParticipant`: `simulated`, `software`, or `hardware`. This is the
     single place that decision is made; `build_runtime` (below) does not
     re-derive it from scattered `node.mode`/`node.module_type` checks.
   - Switching which node is real is a config change (`mode` in setup TOML),
     not a code change.
   - `software`/`hardware` participants are never simulated locally; they are
     reached and observed purely as CSP traffic over the configured transport.

3. **Protocol and transport adapters**
   - Protocol: CSP v2 and CSP v1, selected per setup by `csp_protocol_version`;
     `transport/can_protocol.py` (CAN) and `transport/whole_packet_protocol.py` (KISS, ZeroMQ) are
     the one place that knows both and hand the runtime what differs (sender, reassembler or
     codec, frame type).
   - Transport: product 1.x ships `InMemoryBusAdapter`, `SocketCanAdapter`,
     `KissAdapter` and `ZmqAdapter`, built from setup config by
     `transport.factory.build_transport_adapter`. What crosses the boundary is a
     `Frame`: a CAN frame (a packet may span several) or a whole-packet frame
     (KISS, ZMQ). How a packet becomes frames is asked of the adapter
     (`new_sender`), so the runner and OBC Peer do not know which link they are on.
     The CAN and whole-packet code paths share nothing but the CSP header fields.
   - `receive(timeout=...)` lets a caller block up to `timeout` real seconds
     for a frame, returning as soon as one arrives rather than only once the
     full timeout elapses; the in-memory adapter has no producer to wait for,
     so it sleeps out the full timeout on an empty queue.
   - Higher layers work with decoded packets/events instead of hardcoding CAN
     details.

4. **Modules** (`cubesat_testbed.modules`)
   - Subsystems are isolated finite state machines.
   - They react to events and scheduled timers.
   - They do not run independent polling loops.
   - Every module type -- built-in or third-party -- is registered in
     `modules/registry.py` through `register_module`, which supplies the
     factory `build_runtime` calls, the dataclass validating that type's
     `[nodes.<node>.params]`, and its build/tick order. The modules shipped
     here are registered from one place only so importing the registry
     resolves every shipped name; they have no privileged construction path.
     See [`docs/write-your-module.md`](write-your-module.md).

5. **Scenario runner** (`cubesat_testbed.scenario`)
   - `build_runtime` builds a runtime from any setup config, in-memory or
     SocketCAN, using the DUT manager to decide which nodes get a locally
     simulated module (`build_in_memory_runtime` is a thin backward-compatible
     wrapper that still rejects non-in-memory transports).
   - Executes YAML scenarios against the configured nodes.
   - With the default `VirtualClock`, `wait()` jumps straight to its target
     virtual time. Passed a `RealTimeClock`, `wait()` instead paces that jump
     against wall-clock time, delivering frames from a real
     `software`/`hardware` peer as soon as they arrive.
   - Emits deterministic PASS/FAIL assertion results.

6. **Fault Injection Engine** (`cubesat_testbed.fault_injection`)
   - Passive executor for direct overrides and named fault flags.
   - Does not evaluate thresholds.
   - Threshold-triggered behavior is owned by the OBC Peer rule engine.

## Event-driven model

The simulator is reactive. Components communicate through events:

- `TimerEvent` — scheduled model update or timeout.
- `BusFrameEvent` — encoded frame entering or leaving a transport adapter.
- `TelemetryEvent` — decoded signal value available to scenarios/rules.
- `CommandEvent` — named command resolved to a CSP packet.
- `FaultEvent` — state override, signal override or named fault activation.
- `AssertionEvent` — scenario assertion evaluation.

Virtual time is the source of truth. If nothing is scheduled, the engine jumps to
the next event time instead of spinning in idle loops.

## Fault responsibility split

`FaultInjectionEngine` only applies explicit requests:

- `state_override` targets `.model.` paths and changes internal model state.
- `signal_override` targets `.telemetry.` paths and spoofs outgoing telemetry.
- `named_fault` activates a module-defined fault flag.

`FaultInjectingTransport` (`transport/faults.py`) is the same kind of passive
executor one level down: it breaks the *bus* instead of a module, applying explicit
`[bus_faults]` rules and `inject_bus_fault` steps to the frames of the in-memory
transport (drop the Nth frame on a port, delay, corrupt, duplicate, reorder). Its
randomness is seeded and its delays are virtual-time events. See
[Bus faults](product-guide.md#bus-faults).

The OBC Peer is the active decision maker. It listens to telemetry and applies
rules such as:

```text
IF eps.temperature > 55C for 2s THEN inject_fault("battery_degradation")
IF eps.voltage < 6.5V for 1s THEN send_csp_cmd("reset_payload")
```

These are configured, not hardcoded: see
[`configs/schema/module_schema.md`](https://github.com/glocker/CubeSatTestbed/blob/main/configs/schema/module_schema.md#obc-peer-rules)
for the `[nodes.<obc-node>.rules.*]` TOML syntax these map to, and for
overriding a node's rules wholesale from a standalone rules file.

## Protocol golden-vector boundary

The CSP v1 and CSP v2 codecs are implemented against repository-owned golden
vectors generated by C helpers built from official libcsp `v2.1` at commit
`48f7fb0`; the actively changing `develop` branch is not a baseline. The matrix
covers both protocol versions on every supported wire format:

- CAN vectors contain the extended CAN ID and raw CAN payload bytes for each
  frame, including CFP1 or CFP2 multi-frame sequences, captured on `vcan0`;
- KISS vectors contain the complete escaped serial frame, including its link
  CRC-32C;
- ZeroMQ vectors contain the complete message published through libcsp's
  ZeroMQ interface.

Every traffic fixture has a sibling `*.meta.toml` recording its generation
command, interface and pinned libcsp revision. The codecs under
`src/cubesat_testbed/protocol/csp_v1*.py` and `csp_v2*.py` must match their
respective fixtures byte-for-byte; the two protocol versions remain separate
code paths.

## Product 1.x boundaries

- CSP packets over CAN are fragmented and reassembled with libcsp-compatible CFP1 for CSP v1 or CFP2 for CSP v2; no RDP.
- No raw CAN/DBC adapter.
- No custom protocol plugin.
- No ACK waiting in OBC Peer rules.
- No stateful on-enter/on-exit rule engine.
- No hardware traffic record/replay.
- No physical lab-equipment fault control via SCPI.
- Frontend/OpenMCT integration is later work.
