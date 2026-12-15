# Changed: behavior and APIs

CSP v2 is the default protocol. Commands and telemetry payloads may span multiple CAN frames;
their effective limit comes from the sending node's `max_packet_bytes` and the selected
transport. Single-signal telemetry mappings are one-field packet shorthand for the structured
packet model.

Telemetry mappings may name a destination with `to = "<node>"`, allowing simulated telemetry to
reach that peer. A mapping without `to` is self-addressed; real transports warn because an
external peer cannot receive that packet.

KISS reserves four bytes for its mandatory link CRC when enforcing packet-buffer limits. ZeroMQ
requires the optional `pyzmq` dependency only when that transport is selected.

The transport API owns packet framing, fragmentation, reassembly, and link-level drops. Sending
a command may therefore produce multiple frame envelopes. Python run results expose the full
envelope sequence as well as the final envelope, and request results include the frame that
satisfied the request. Invalid layouts, ambiguous routes, unsupported request flags, incompatible
bus faults, and transport packet-limit violations are rejected during validation before the run
starts; see [validation](validation.md).

The machine-readable result contract is additive and includes dropped packets, bus-fault events,
their seed, and request results. Consumers must ignore unknown fields; see the current
[JSON output and Python API contract](json-api.md).
