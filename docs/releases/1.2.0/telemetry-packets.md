# Added: telemetry packets and richer layouts

A node can declare `[nodes.<node>.packets.<name>]` and place several fields in one CSP payload.
This models normal housekeeping packets. The
`[nodes.<node>.telemetry.<name>]` form is shorthand for a one-field packet.

Layouts now support byte-aligned signed and unsigned integers, floating-point fields, scaling,
offsets, enum labels, fixed-length arrays, and MSB-first bit fields that may cross byte
boundaries. Array elements can be addressed as `<signal>[i]` in assertions and OBC rules and
are plotted separately in HTML reports.

The packaged `eps-housekeeping` example sends seven fields in one packet, including cell-voltage
arrays and bit fields. Independent layout vectors check decoding against a QUBE beacon parsed by
Kaitai Struct and against libcsp-produced CSP headers.

See [telemetry wire encoding](../../product-guide.md#telemetry-wire-encoding).
