# Added: requests and replies

Simulated nodes can opt into libcsp-compatible `ping`, `uptime`, `memfree`, and `buf_free`
services. They can also declare application requests and structured reply packets. Modules may
provide an `answer_request` hook; otherwise configured reply values come from module telemetry.

The `request` scenario step sends a service or configured request from a simulated node to any
real or simulated node, waits for a reply, and checks decoded fields with `expect`. Its result is
reported like an assertion in text, JSON, JUnit XML, and HTML, where it links to the reply frame.
Trace output names request and reply traffic.

Requests support configurable priority and CRC32 flags. CRC32 replies are verified, while
unsupported HMAC, XTEA, and RDP requests are refused or reported as unanswerable rather than
silently mishandled.

The packaged `requests` example demonstrates standard services and a housekeeping request.
Real-libcsp interoperability tests cover request/response in both directions over CAN, KISS, and
ZeroMQ with CSP v1 and v2.

See [requests and replies](../../product-guide.md#requests-and-replies).
