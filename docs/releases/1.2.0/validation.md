# Changed: earlier and clearer validation

More configuration errors are rejected before a scenario starts:

- overlapping fields, packets larger than `max_packet_bytes`, and invalid array indexes;
- OBC rules that target a whole array rather than one element;
- telemetry or command routes that cannot be distinguished;
- CSP v1 addresses outside its supported range;
- unsupported request flags and bus faults on real-time transports; and
- payloads that exceed the selected transport's usable limit.

Messages name the affected packet, field, route, or node where possible. If a received telemetry
payload cannot be decoded—such as after intentional corruption—it is now reported as an
`undecodable` dropped packet and the run continues instead of aborting.
