# Changed: JSON output and Python API

Machine-readable run results now include dropped packets, deterministic bus-fault events and
their seed, and request results alongside assertions. This is an additive JSON contract: existing
fields retain their meaning, but consumers must ignore fields they do not recognize rather than
requiring an exact top-level key set. Successful results always include `dropped_packets`,
`bus_fault_seed`, and `bus_faults`, using an empty list or `null` when there is nothing to report.

A request and each of its `expect` checks are reported through the existing `assertions` collection,
so its totals now mean scenario checks rather than only explicit `action: assert` steps. Request
results also carry the frame that satisfied them; real-time requests report measured wall-clock
round-trip time without changing virtual timestamps or deterministic traces.

The transport API now owns packet framing and link-level drops, allowing the runner and OBC Peer
to work across CAN, KISS, and ZeroMQ without assuming one CAN frame per packet. Sending a command
may therefore produce multiple frame envelopes; the Python result exposes both the final envelope
and the complete sequence.

JUnit output contains one testcase per scenario check and a failure element for a failed check. Dropped packets and injected bus faults are observable events, not implicit test
failures, so they do not add JUnit testcases by themselves; a scenario should assert the effect it
expects from them. A request check does produce a testcase because it is a scenario result.

Machine-readable errors remain a separate JSON shape with `passed`, `exit_code`, and `error`.
Report-writing failures use `error.kind = "report_error"`. If a run has already failed or been
interrupted, a JUnit write failure is only a warning and does not hide the original outcome.
