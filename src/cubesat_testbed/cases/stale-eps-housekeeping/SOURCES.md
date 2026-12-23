# Sources and assumptions

The `[provenance]` section of `case.toml` is the canonical machine-validated
manifest. This note explains it in prose; it does not upgrade any classification.

- Synthetic model and layout by CubeSatTestbed (Apache-2.0). No mission measurements,
  spacecraft software or captured frames. Built-in `generic_eps`, `obc_peer` and
  `simple_payload` models, not a battery chemistry model or a flight qualification.
- `housekeeping.csv` is the synthetic ICD. Bytes 0–15 hold big-endian binary32
  pack voltage, load current and two cell voltages. Bytes 16–17 hold signed
  big-endian whole degrees Celsius. Byte 18 (MSB first) holds two mode bits,
  undervoltage, dead cell, then four zero padding bits. An independent Python
  `struct.pack(">4fhB", ...)` oracle in `tests/test_cases.py` checks both codec
  directions and the actual TX bytes. Regenerate only the packet section:
  `cubesat-testbed import-layout csv housekeeping.csv --node eps --packet housekeeping --source-port 20 --destination-port 20 --to obc`.
- The CSP v2 CAN codec is tested separately against libcsp v2.1 (48f7fb0,
  https://github.com/libcsp/libcsp/tree/v2.1). All frames here are simulated.
- Load current is load power divided by pack voltage (zero with no supply), not
  net battery current. Temperature is held at 22 °C. The undervoltage bit means
  effective pack voltage below the configured 6 V empty-pack level. This is
  distinct from the OBC's 6.5 V protection threshold. The cell-dead bit follows
  the named cell fault. The automatic EPS mode follows state of charge, not voltage.
- A model override holds the voltage at 8 V for two seconds, masking a named
  undervoltage fault until the override expires. The 5 V fault, 6.5 V threshold,
  single fragment loss, seed 23, 1.5 s timeout and 3 s deadline are assumptions.
  Only complete decoded packets refresh the voltage. A conservative shutdown can
  interrupt useful work; the case does not evaluate that trade-off or recovery.
