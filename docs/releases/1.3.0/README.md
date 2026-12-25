# 1.3.0 release notes

CubeSatTestbed 1.3.0 changes the first user experience from configuring a generic
framework to opening and reproducing a concrete integration finding. The primary
artifact is now a versioned executable case: source inputs, provenance, setup,
baseline, failure, fix and expected evidence packaged together and runnable from the
installed wheel.

## Start with the result

One deliberately lost CSP v2 CFP2 fragment leaves the modeled OBC using stale EPS
housekeeping. The payload misses its modeled shutdown deadline. A freshness policy
makes the same loss fail safe.

- [Open the failing report](https://glocker.github.io/CubeSatTestbed/reports/stale-eps-housekeeping/failure.html).
- [Open the fixed report](https://glocker.github.io/CubeSatTestbed/reports/stale-eps-housekeeping/fixed.html).
- [Inspect the first observable difference](https://glocker.github.io/CubeSatTestbed/reports/stale-eps-housekeeping/baseline-vs-failure.html).
- Follow the complete [1.3.0 walkthrough](walkthrough.md).

This is a **synthetic integration-risk case**, not a flight incident, battery model,
qualification result or claim about a real spacecraft. The reports distinguish the
pinned protocol evidence from synthetic layouts and behavior and from assumed values
and timing.

## Added

### Import existing telemetry layouts

`cubesat-testbed import-layout` converts the supported fixed subset of Kaitai Struct,
a documented ICD CSV contract or XTCE into ordinary editable packet TOML. Unsupported
source fields are reported individually and never omitted silently. Independent QUBE,
CSV and published XTCE vectors check the generated layouts.

### Versioned executable cases

`case list`, `case show` and `case run` discover, explain, copy and reproduce packaged
investigations without a repository checkout. A schema-v1 case contains its narrative,
sources, setup, scenarios, optional rules, expected summaries and evidence provenance.
The release wheel is tested in an isolated environment to prove these resources are
actually packaged.

### Baseline, failure and fixed stale-EPS evidence

The first case contains a 19-byte multi-field EPS housekeeping packet that spans three
classic-CAN CFP2 frames. It reproduces an intact baseline, a deterministic middle
fragment loss with a failed shutdown invariant, and the same loss with a freshness
policy that passes. Text, JSON and self-contained HTML link the assertion to the
relevant frame, stale sample, command and drop.

### Deterministic run comparison

Schema-v1 run records preserve effective inputs, source hashes, virtual timestamps,
frames, decoded values, faults, drops, steps and assertions. `compare` reports pre-run
input differences, aligns deterministic event streams and identifies the first
observable runtime divergence. It reports chronology and recorder provenance, not
automatic causality or root cause.

### Evidence provenance and claim boundaries

Every packaged case classifies material protocol, layout, packet-byte, model, threshold
and fault-timing inputs as measured, independently verified, public, synthetic or
assumed. CLI, JSON, run records and HTML carry the same manifest. Missing mandatory
evidence makes case validation fail.

### Permanent public evidence

GitHub Pages publishes the documentation and CI-regenerated baseline, failure, fixed
and comparison reports at permanent URLs that require neither installation nor GitHub
sign-in. Generated HTML is never hand-edited.

## Compatibility

The existing setup TOML, scenario YAML, module API and `run` workflows remain valid.
Layout import materializes TOML instead of introducing a second runtime configuration
system, and packaged cases execute through the existing deterministic scenario engine.
