# SUCHAI interoperability product check

This repository-owned check answers a product question: can CubeSatTestbed expose and retain a real integration finding against open CubeSat flight software, rather than only demonstrate synthetic models?

## Outcome

Pinned SUCHAI Flight Software v2 and CubeSatTestbed both implement CSP v1 over ZeroMQ, but they do not interoperate directly:

- SUCHAI's pinned historical `libcsp-gs` publishes the 32-bit CSP identifier in little-endian host-memory order;
- CubeSatTestbed follows pinned official libcsp `v2.1`, whose CSP v1/ZMQ identifier is big-endian network order;
- direct ping fails in both directions even though both sides say “CSP v1 over ZMQ”.

CubeSatTestbed makes the failure observable as malformed fields/drop in one direction and a request timeout in the other. The check then runs an **explicit external adapter** that reverses only the four CSP identifier bytes. Through that adapter:

- ping passes in both directions;
- CubeSatTestbed sends `help` on port 11, SUCHAI executes it and returns `0xC8`;
- SUCHAI sends one intact 200-byte type-1 status frame on port 16.

The status packet remains `unrouted` at the signal layer because SUCHAI chooses a random ephemeral source port while CubeSatTestbed telemetry mappings require an exact source/destination-port route. That is a separate product constraint, not hidden by this check.

This is an **integration incompatibility in pinned public software**, not a claim about a flight image, spacecraft, radio link or published mission incident.

## Run

Requirements:

- Linux;
- Docker with host networking;
- `uv`;
- network access on the first image build to Ubuntu repositories and GitLab.

From the repository root:

```sh
research/suchai-interop/run.sh
```

Reuse the already-built pinned image:

```sh
research/suchai-interop/run.sh --skip-build
```

Generated evidence is written under the ignored directory `build/suchai-interop/`:

```text
report.json                 canonical result and provenance
report.md                   product-oriented summary
report.html                 self-contained browser report
captures/*.txt              raw ZeroMQ messages
captures/*.meta.toml        command, revisions and capture SHA-256
logs/*.log                  SUCHAI, bridge and CubeSatTestbed traces
testbed/*.html              native CubeSatTestbed run reports
testbed/*.run.json          native machine-readable run records
```

The command exits zero only when all of the following are reproduced:

1. untouched pinned SUCHAI↔SUCHAI ping, port-11 command and port-16 telemetry pass;
2. both direct SUCHAI↔CubeSatTestbed pings fail for the captured byte-order mismatch—not merely because a process or hub failed;
3. the explicit adapter restores ping in both directions, command execution/ACK and intact telemetry receipt.

## Pinned inputs

- SUCHAI FS v2: `0112c75dbe3329065805a36fc9f4a56d30cc13cd`
- SUCHAI `libcsp-gs`: `8665766a9ff2e362a423d9dd4e978c12a5d8bfb1`
- Ubuntu base image: `ubuntu:24.04@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09`
- CubeSatTestbed revision: recorded from the checkout at run time

The image verifies both upstream Git revisions during build and records SHA-256 for the node-1 and node-10 executables. Upstream source and binaries are not committed here.

## Why this is not a packaged `case`

Packaged cases are deterministic, offline, in-memory investigations made entirely from simulated nodes. This check deliberately runs external FSW in Docker, real-time pacing and live ZeroMQ. Folding it into the case runtime would weaken both contracts and create a second way to orchestrate external software.

The research runner reuses the normal CubeSatTestbed CLI, native HTML reports and run records, then adds one aggregate report for the external baseline and adapter evidence that the product recorder cannot own.

## Product boundary

**Good fit as CubeSatTestbed features:**

- first-divergence/root-cause hints derived from captured protocol alternatives;
- cheaper external-FSW adapters and reusable integration manifests;
- preserving a discovered incompatibility as a regression with reports and CI output;
- explicit route policies for real stacks, if more evidence supports dynamic source ports.

**Same product, but case content rather than engine features:**

- proving a functional consequence such as stale telemetry, a missed command or a safety invariant;
- baseline/failure/fixed investigations built over the current scenario, recorder and comparison runtime.

**Research/HIL boundary, not a separate general product:**

- flight-image builds, mission-specific topology, CAN/I²C/UART hardware, radio and physical timing;
- these should remain adapters and evidence sources around CubeSatTestbed until repeated users justify dedicated hardware tooling.

**Not a product:** a one-off ping checker. A script is cheaper. CubeSatTestbed earns its cost only when the finding becomes a repeatable multi-path regression with raw evidence, assertions/failures, comparison and CI reporting—which is what this check exercises.

## Limitations

- The endian adapter is evidence, not an automatic compatibility mode. The default CSP v1 codec remains aligned with official libcsp `v2.1` golden vectors.
- Root cause is verified by explicit little- and big-endian decoding; CubeSatTestbed does not yet infer and state that diagnosis automatically.
- Port-16 receipt is proven at CSP/application-frame level, not as configured telemetry signals.
- Port-11 success is proven by SUCHAI execution logs and captured `0xC8`; the current command primitive is fire-and-forget.
- The Docker build depends on upstream availability and must report build failure as infrastructure failure, never as protocol mismatch.
