# Sources and assumptions

- Synthetic model and layout by CubeSatTestbed (Apache-2.0). No mission measurements,
  spacecraft software or captured frames. Built-in `generic_eps`, `obc_peer` and
  `simple_payload` models, not a battery chemistry model or a flight qualification.
- `housekeeping.csv` defines four big-endian binary32 values: pack voltage, load
  power, then two cell voltages. Regenerate the packet section (not the whole setup):
  `cubesat-testbed import-layout csv housekeeping.csv --node eps --packet housekeeping --source-port 20 --destination-port 20 --to obc`.
- The CSP v2 CAN codec is tested separately against libcsp v2.1 (48f7fb0,
  https://github.com/libcsp/libcsp/tree/v2.1). All frames here are simulated.
- A model override holds the voltage at 8 V for two seconds, masking a named
  undervoltage fault until the override expires. The 5 V fault, 6.5 V threshold,
  single fragment loss, seed 23, 1.5 s timeout and 3 s deadline are assumptions.
  Only complete decoded packets refresh the voltage. A conservative shutdown can
  interrupt useful work; the case does not evaluate that trade-off or recovery.
