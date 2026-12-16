# Added: CSP v1

Set `csp_protocol_version = 1` at the top level of a setup to run the whole testbed as CSP v1;
CSP v2 remains the default. CSP v1 works over in-memory CAN, SocketCAN, serial KISS, and
ZeroMQ, with CFP1 fragmentation on CAN and protocol-appropriate whole-packet framing on KISS
and ZeroMQ.

The runner, OBC Peer, trace output, dropped-packet reporting, HTML reports, and deterministic
in-memory bus faults all understand v1 traffic. Validation enforces the v1 address range and
rejects broadcast address 31, whose delivery semantics are not modelled.

A packaged `csp-v1` example is available with `cubesat-testbed run --example csp-v1`.
Interoperability tests exchange traffic in both directions with libcsp `v2.1` across CAN, KISS,
and ZeroMQ for both CSP versions.

See [CSP v1](../../product-guide.md#csp-v1).
