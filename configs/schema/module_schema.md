# Configuration reference

CubeSatTestbed uses two validated configuration files:

- a testbed setup in TOML;
- a scenario in YAML.

Unknown fields are rejected. Identifiers (node, packet, field, command, request,
and rule names) start with a letter and contain only letters, digits, `_`, or `-`.

## Setup TOML

### Protocol version

`csp_protocol_version` selects one CSP version for the entire setup. It defaults to
`2`; every node and every link packet in a run uses the selected version.

```toml
csp_protocol_version = 1 # 1 or 2; default 2
```

| Setting | CSP v1 | CSP v2 |
| --- | --- | --- |
| Node `address` | `0`-`30`; `31` is broadcast and cannot identify a node | `0`-`16383` |
| Ports | `0`-`63` | `0`-`63` |
| Priority | `0`-`3` | `0`-`3` |
| Flags | `0`-`255` | `0`-`255` |
| CAN framing | CFP1: 29-bit extended CAN ID, first fragment carries the 4-byte CSP v1 header and packet length | CFP2: 29-bit extended CAN ID, first fragment carries the 6-byte CSP v2 header extension |
| KISS / ZeroMQ | Whole CSP v1 packet; no CAN framing or CFP | Whole CSP v2 packet; no CAN framing or CFP |

CAN packet fragmentation and reassembly are therefore version-specific: CSP v1
uses CFP1 and CSP v2 uses CFP2. KISS and ZeroMQ carry a complete CSP packet and
never pass through either CAN codec.

### Transport

Exactly one `[transport]` table is required. The `type` discriminates its fields.

#### In-memory

```toml
[transport]
type = "in-memory"
```

The deterministic CI/default transport. It carries extended classic-CAN frames
and uses CFP1 or CFP2 according to `csp_protocol_version`. It is the only transport
that accepts bus-fault rules. A node with `mode = "hardware"` is not allowed on
this transport.

#### SocketCAN

```toml
[transport]
type = "socketcan"
interface = "vcan0"          # default
receive_own_messages = false # default
```

Linux classic CAN 2.0 with extended 29-bit identifiers. `interface` must be a
non-empty identifier such as `vcan0` or `can0`. Use `--realtime` for a paced HIL
run. `receive_own_messages` controls kernel echo; frames addressed to simulated
nodes are still delivered internally when echo is off.

#### Serial KISS

```toml
[transport]
type = "kiss"
device = "/dev/ttyUSB0" # required; tty or pty path
baudrate = 115200        # default; integer >= 1
```

KISS carries a whole CSP v1 or CSP v2 packet over a serial device; it does not
use CAN identifiers, CFP1, or CFP2. KISS framing adds its link CRC32. That
4-byte CRC shares the libcsp packet buffer for packets that leave on the serial
line.

#### ZeroMQ

```toml
[transport]
type = "zmq"
publish_endpoint = "tcp://127.0.0.1:6000"  # default
subscribe_endpoint = "tcp://127.0.0.1:7000" # default
settle_seconds = 0.5                         # default; >= 0
```

The testbed is a client of a libcsp `zmqproxy` hub: it publishes to the hub's
subscribe endpoint and listens on the hub's publish endpoint. Endpoints must use
`tcp://` or `ipc://`. ZeroMQ carries a whole CSP packet, with no CAN framing,
CFP, or KISS link CRC. This transport requires the optional `zmq` package extra.

### Nodes

```toml
[nodes.eps]
mode = "simulated"       # simulated | software | hardware
module_type = "generic_eps"
address = 2
max_packet_bytes = 256   # default
```

Each node has a unique CSP `address` within the selected protocol's range.
`max_packet_bytes` is an integer of at least 1 and defaults to 256. It is the
largest CSP payload, including any CSP trailer, that the node can send or
reassemble. A sender that cannot build a configured packet is rejected; a
packet larger than a receiving node's limit is dropped and reported at run
time. For KISS traffic leaving on the serial line, its 4-byte link CRC also
shares this buffer.

A `simulated` node requires a registered `module_type`. Shipped types are
`generic_eps`, `obc_peer`, `simple_payload`, and `thermal_rc`; third-party types
can register themselves and be loaded with `--module-import`. A `software` or
`hardware` node must not declare `module_type`. Module-specific overrides belong
under `[nodes.<node>.params]` and are validated by that module's config class;
`params` is valid only for simulated nodes.

### Commands

```toml
[nodes.obc.commands.payload_power_off]
target = "payload"
destination_port = 10
source_port = 10
priority = 2      # default
flags = 0         # default
payload_hex = "00" # default is empty
```

`target` names a configured node. Ports, priority, flags, and addresses use the
selected CSP ranges. On CAN, long command packets are fragmented with CFP1 for
CSP v1 or CFP2 for CSP v2; on KISS and ZeroMQ they remain whole packets.

### Telemetry shorthand

`[nodes.<node>.telemetry.<name>]` defines a one-field periodic packet. It combines
packet addressing and the field layout in one table:

```toml
[nodes.eps.telemetry.battery_percent]
source_port = 20
destination_port = 20
to = "obc"         # optional destination node
priority = 2       # default
flags = 0          # default
units = "percent" # optional metadata
min = 0            # optional metadata
max = 100          # optional metadata
offset = 0
length = 4
type = "float"
```

If `to` is omitted, simulated telemetry is addressed to its own sender. For
received telemetry, omitting `to` matches the sender and ports regardless of
destination; setting it additionally requires that destination. If `signal` is
omitted, the signal path is derived as
`<node>.telemetry.<mapping-name>`.

### Packets and fields

Use `[nodes.<node>.packets.<name>]` when several fields share one packet:

```toml
[nodes.eps.packets.housekeeping]
source_port = 20
destination_port = 20
to = "obc"     # optional
priority = 2   # default
flags = 0      # default
periodic = true # default

[nodes.eps.packets.housekeeping.fields.battery_voltage_v]
offset = 0
length = 4
type = "float"
endian = "big" # default

[nodes.eps.packets.housekeeping.fields.cell_voltages_v]
offset = 4
length = 4
count = 2
type = "float"

[nodes.eps.packets.housekeeping.fields.power_mode]
offset = 12
bit_offset = 0
bit_length = 2
type = "uint"

[nodes.eps.packets.housekeeping.fields.power_mode.enum]
0 = "nominal"
1 = "low_power"
2 = "safe"
3 = "off"
```

A periodic packet requires `source_port` and `destination_port`. `to`,
`priority`, and `flags` have the same meaning as in telemetry shorthand. Fields
must not overlap; gaps are encoded as zero. If a field omits `signal`, its path
is `<node>.telemetry.<field-name>`.

Set `periodic = false` for a reply-only layout. Such a packet is never beaconed,
has no telemetry signals, and must not set `source_port`, `destination_port`,
`to`, `priority`, or `flags`; a reply inherits those header values from the
request.

```toml
[nodes.eps.packets.housekeeping_reply]
periodic = false

[nodes.eps.packets.housekeeping_reply.fields.battery_voltage_v]
offset = 0
length = 4
type = "float"
```

#### Field layout

| Field | Meaning |
| --- | --- |
| `offset` | Required byte offset. For a bit field, the byte containing its first bit. |
| `length` | Byte length of a byte-aligned element. Required unless this is a bit field. Floats use 4 or 8 bytes. |
| `bit_offset`, `bit_length` | Both define a bit field. `bit_offset` is `0`-`7` from the byte's most significant bit; `bit_length` is `1`-`64`, read MSB first across bytes. `endian` must not be specified. Bit fields support `uint` and two's-complement `int`. |
| `count` | Fixed array length, integer >= 1; default `1`. Elements are contiguous. Refer to one as `signal[i]`. |
| `type` | Required: `uint`, `int`, or `float`. |
| `endian` | `big` (default) or `little`, for byte-aligned fields only. |
| `scale`, `offset_value` | Defaults `1.0` and `0.0`; `physical = raw * scale + offset_value`. A physical integer value must map to an exact raw integer. |
| `enum` | Optional non-empty mapping from integer raw values (TOML string keys) to unique labels; integer fields only. |
| `signal` | Optional explicit signal path of at least three segments. |
| `units`, `min`, `max` | Optional passive metadata. |

Nested structs, variable-length arrays, variant records, custom field plugins,
and little-endian bit numbering are not supported.

### Services, requests, and replies

Standard libcsp services are opt-in and valid only on simulated nodes:

```toml
[nodes.eps.services]
ping = true      # default false; port 1, echoes payload
uptime = true    # default false; port 6, uint32 virtual seconds
memfree = 131072 # optional uint32 value; port 3
buf_free = 10    # optional uint32 value; port 5
```

`memfree` and `buf_free` accept integers from `0` through `4294967295`. Their
values, and uptime, are returned as 4-byte big-endian unsigned integers.

A named request describes traffic accepted by a node and the packet layout of
its reply:

```toml
[nodes.eps.requests.get_housekeeping]
port = 8
payload_hex = "01" # default is empty; distinguishes requests sharing a port
reply = "housekeeping_reply"
```

`port` is `7`-`63`; ports `0`-`6` are reserved for libcsp services. `reply` must
name a packet of the same node. The reply uses the request's reversed ports,
priority, and flags. For a simulated node, its module supplies reply values (or
falls back to telemetry values); for a software/hardware node, this mapping lets
a scenario decode the real reply.

Request/service ports must not conflict with that node's command destination
ports or telemetry source ports. Two named requests cannot have both the same
port and the same `payload_hex`.

### Bus faults

Bus faults are deterministic and accepted only with `transport.type =
"in-memory"`.

```toml
[bus_faults]
seed = 42 # default 0; integer >= 0

[[bus_faults.rules]]
name = "lose_second_command_fragment" # optional
type = "drop"
direction = "tx" # tx (default) or rx
port = 10         # optional destination-port selector
nth = 2           # optional, 1-based
count = 1         # optional, >= 1
```

A rule has `type = "drop" | "delay" | "corrupt" | "duplicate" | "reorder"`.
It may select frames with `port` (destination port), `source_port`, `source`,
`destination`, and `direction`. Selection uses the CSP header associated with
each CAN fragment, so it works for CFP1 and CFP2 packets.

- `nth` and `probability` are mutually exclusive. `nth` is 1-based;
  `probability` is greater than 0 and at most 1.
- `count` limits firings and is at least 1. With `nth`, the rule fires on that
  matching frame and the next `count - 1` matching frames.
- `delay` is required and positive only for `type = "delay"`.
- `hold` is optional and positive only for `type = "reorder"`; if omitted, the
  runtime's reorder hold is one virtual second.
- `byte` (zero-based, >= 0) and `mask` (`1`-`255`) are optional only for
  `type = "corrupt"`; omitted values let the seeded engine choose.

## Scenario YAML

A scenario has optional `name` and `description` plus an ordered `steps` list.
The action kinds are `wait`, `inject_fault`, `inject_bus_fault`, `send_command`,
`assert`, and `request`.

Virtual durations require an explicit `s`, `ms`, or `us` spelling (long forms
are also accepted); bare `0` is the only unitless duration. Assertion operators
are `==`, `!=`, `>`, `>=`, `<`, and `<=`.

### Inject a bus fault

`inject_bus_fault` has the same fields and validation as a setup
`[[bus_faults.rules]]`; counting starts when the step executes:

```yaml
- action: inject_bus_fault
  type: delay
  direction: tx
  port: 20
  nth: 1
  delay: 300ms
```

It is rejected unless the setup uses the in-memory transport.

### Send and check a request

A request step names exactly one of `service` or `request`:

```yaml
- action: request
  source: obc
  target: eps
  request: get_housekeeping
  payload_hex: "01" # optional override
  priority: 2       # default
  flags: 1          # default 0; only CRC32 (0x01) is supported
  timeout: 500ms    # default 1s
  name: poll_eps    # optional result name
  expect:
    - {field: battery_voltage_v, op: ">", value: 7.0}
    - {field: cell_voltages_v[1], op: ">", value: 3.5}
```

`source` must be a simulated node. `target` may be simulated, software, or
hardware. A configured `request` is looked up on the target and decoded with its
reply packet. `payload_hex` overrides the configured request payload when given.
Each `expect` checks one reply field or array element.

For a standard service, use `service: ping | uptime | memfree | buf_free`.
`ping` verifies the echoed bytes and takes no `expect`. The value-returning
services expose one field: `uptime_s`, `memfree_bytes`, or `buf_free`.

### Other scenario actions

```yaml
- action: wait
  virtual_time: 3s

- action: inject_fault
  type: state_override # state_override | signal_override | named_fault
  target: eps.model.battery_percent
  value: 25
  duration: 5s         # optional; cycles is the alternative where applicable

- action: send_command
  command: payload_power_off
  source: obc   # optional disambiguation
  target: payload # optional disambiguation
  payload: null # optional semantic payload

- action: assert
  signal: eps.telemetry.battery_percent
  op: "<"
  value: 30
  timeout: 1s
```

Scenario references are cross-validated against the setup before execution.
Assertions and request expectations observe values decoded from packets that
crossed the configured transport; they do not read module state directly.

## OBC Peer rules

Only an `obc_peer` node accepts `rules`. A rule watches a numeric telemetry
signal (or one array element), supports `<`, `<=`, `>`, and `>=`, and runs one or
more `send_command` or `inject_fault` actions. `for` and `cooldown` are virtual
durations and default to `0`.

```toml
[nodes.obc.rules.low_battery]
signal = "eps.telemetry.battery_percent"
op = "<"
threshold = 30.0
for = "3s"
cooldown = 0

[[nodes.obc.rules.low_battery.actions]]
type = "send_command"
command = "payload_power_off"
```

Optional `stale_after = "1500ms"` adds a second trigger to the same actions. It
must be positive. The first decoded sample of the rule's signal starts a one-shot
virtual timer; subsequent samples replace it, even when the value is unchanged.
Expiry resets `for` and can fire without meeting the value threshold or waiting
for `for`. The same `cooldown` applies to both triggers; suppressed expirations
are not retried. Choose a deadline longer than the normal sampling interval.
Before the first sample and with no `stale_after`, there is no timer.

A CLI-supplied rules file uses the same rule schema, keyed directly by node and
rule name (`[obc.low_battery]`) rather than under `nodes`.

For module implementation details rather than config syntax, see
[`docs/write-your-module.md`](../../docs/write-your-module.md). For runtime and
protocol behavior, see [`docs/product-guide.md`](../../docs/product-guide.md).
