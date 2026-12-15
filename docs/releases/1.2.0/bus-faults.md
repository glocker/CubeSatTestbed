# Added: deterministic bus faults

The in-memory transport can inject `drop`, `delay`, `corrupt`, `duplicate`, and `reorder` faults
on transmit or receive. Rules may be declared under `[bus_faults]` or added during a scenario
with `inject_bus_fault`, and can select traffic by source, destination, ports, occurrence count,
or seeded probability.

Delays use virtual time and random choices derive from the configured seed, so repeating a run
with the same inputs produces the same trace. Every applied fault appears in text output,
`--trace`, `--json`, the Python run result, and HTML reports.

Bus faults are intentionally limited to the deterministic in-memory transport. Configurations
that request them on SocketCAN, KISS, or ZeroMQ are rejected.

See [bus faults](../../product-guide.md#bus-faults).
