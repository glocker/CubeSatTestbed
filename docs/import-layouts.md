# Importing telemetry layouts

`cubesat-testbed import-layout` converts an existing fixed telemetry layout into the same
`[nodes.<node>.packets.<name>]` TOML that can be written by hand. The output is ordinary text:
review it, add it to a setup, and edit it when the mission contract changes.

The source layout describes payload bytes, not CSP routing, so the command requires the node,
packet and CSP ports explicitly:

```sh
cubesat-testbed import-layout ksy telemetry.ksy \
  --type housekeeping --node eps --packet housekeeping \
  --source-port 10 --destination-port 10 --to obc \
  --output eps-housekeeping.toml
```

Use `csv` with an ICD table and `xtce --container NAME` with an XTCE database. Without
`--output`, the generated section is written to stdout. The command returns exit code 2 and
writes no TOML if any selected source field cannot be represented. Every rejected field is
listed separately; unsupported fields are never silently omitted.

## ICD CSV contract

CSV has no universal ICD column set, so CubeSatTestbed defines this explicit UTF-8 contract.
One row is one field. Required columns are `name`, `byte_offset`, and `type`; the header may use
any subset of the remaining columns, but unknown columns are rejected.

| Column | Meaning |
| --- | --- |
| `name` | Generated field name. |
| `byte_offset` | Zero-based byte offset. |
| `type` | `uint`, `int`, or `float`. |
| `byte_length` | Scalar width: 1, 2, 4, or 8 bytes. Mutually exclusive with `bit_length`. |
| `endian` | `big`/`be` or `little`/`le`; omitted for bit fields. |
| `bit_offset` | Zero-based offset from the byte's most significant bit. Required with `bit_length`. |
| `bit_length` | Width of an MSB-first bit field, 1–64. |
| `count` | Positive fixed array length. Only an absent or blank value defaults to 1; zero and negative counts are rejected. |
| `units` | Optional engineering unit. |
| `scale` | Raw-to-physical multiplier; default 1. |
| `offset` | Raw-to-physical additive offset; default 0. |
| `min`, `max` | Optional physical-value bounds. |
| `enum` | Optional integer labels as `0:off|1:on`. |

Example:

```csv
name,byte_offset,type,byte_length,endian,bit_offset,bit_length,count,units
voltage_mv,0,uint,2,little,,,,mV
state,2,uint,,,0,2,,
cell_mv,3,uint,2,little,,,3,mV
```

## Kaitai Struct subset

Select one entry under `types:` with `--type`. The importer supports:

- fixed `seq` fields using `u1/u2/u4/u8`, `s1/s2/s4/s8`, `f4/f8`, with `le`/`be` suffixes or
  inherited `endian`;
- `b1` through `b64`, using Kaitai's MSB-first bit order (default or `bit-endian: be`).
  `bit-endian: le` is rejected for each affected bit field, including nested fields. Byte order
  (`endian: le` or `be`) is independent of bit order;
- `repeat: expr` when `repeat-expr` is a positive integer constant;
- nested fixed types, recursively flattened with `_` in generated field names; repeated nested
  types are flattened with a numeric index;
- a simple `[unit]` field `doc`, carried into `units`.

Strings, byte blobs, `switch-on`, conditional fields, computed instances, variable repeats,
processed fields, field enums and validations are rejected. Computed instances do not consume
bytes, but are still reported as unsupported rather than silently ignored.

The committed `tests/layout_vectors/qube.ksy` fixture is the QUBE layout used by the independent
QUBE payload vector. Its imported `telemetry_payload` decodes that vector to the values produced
by the Kaitai-generated oracle.

## XTCE subset

Select one `SequenceContainer` with `--container`. The importer supports:

- `ParameterRefEntry` entries in a fixed `EntryList`;
- integer, enumerated and IEEE-754 float parameter types with fixed data encodings;
- `mostSignificantByteFirst` and `leastSignificantByteFirst` byte order;
- non-byte-aligned integer encodings as MSB-first bit fields;
- one-dimensional `ArrayParameterType` dimensions with fixed integer bounds;
- units, integer enumeration labels, and linear polynomial calibration (exponents 0 and 1);
- fixed `LocationInContainerInBits`, including `referenceLocation="containerStart"`.

`RepeatEntry` (even with a fixed count) and `IncludeCondition` on a `ParameterRefEntry` are
rejected rather than treating the entry as a single unconditional value. Use a fixed
`ArrayParameterType` for a contiguous array. Base-container restrictions, dynamic values,
aggregate types, strings, binary blobs, indirect parameter references, multi-dimensional/dynamic
arrays and nonlinear calibrations are also rejected.

## Safety properties

The importer validates duplicate names, overlaps, scalar widths, array counts, offsets and CSP
port ranges before writing output. It intentionally does not invent node addresses, module types,
packet destinations or physical limits: those facts are not present in a payload layout and must
come from the mission's setup and ICD.
