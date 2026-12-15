# Fixed: user-facing issues

- Real-time `request` steps finish when the reply arrives instead of waiting for the next
  physical tick.
- CRC32 requests are matched without their trailer, replies are verified, and a reply that no
  longer fits after adding CRC32 is reported as an overflow drop instead of crashing the run.
- Trace output explains when a simulated node does not answer because a standard service is
  disabled.
- Unrouted traffic on CSP service-numbered ports is no longer silently misclassified as a
  request or reply.
- SocketCAN traffic addressed to another simulated node is delivered internally even when Linux
  own-message echo is disabled, without duplicating frames when it is enabled.
- Telemetry can be addressed to another node and real-peer telemetry is matched correctly,
  fixing HIL traffic in both directions.
- Commands aimed at software or hardware nodes are observed without attempting delivery to a
  nonexistent simulated module.
- KISS packet limits consistently reserve room for the mandatory link CRC, so oversized payloads
  fail during validation rather than during a run.
- Invalid signal-layout members, short destination buffers, and unwritable JUnit paths now
  produce explicit validation or CLI errors rather than uncaught exceptions or malformed data.
