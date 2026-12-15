# Added: serial KISS and ZeroMQ transports

`transport.type = "kiss"` connects the testbed to a UART, USB-serial adapter, or pseudoterminal
using libcsp-compatible KISS framing. Invalid CRCs, malformed frames, and oversized packets are
reported as drops.

`transport.type = "zmq"` connects as a client of a libcsp `zmqproxy` hub. It uses the optional
`zmq` extra (`pip install 'cubesat-testbed[zmq]'`); `pyzmq` is imported only when this transport
is selected.

Both transports support CSP v1 and v2, route packets for simulated nodes internally, and send
packets for software or hardware nodes over the external link. `--trace` records each
whole-packet transfer, and the CLI warns when either real link is run without `--realtime`.

The framing is checked against golden vectors from libcsp `v2.1`, and interoperability tests
cover both directions through real libcsp peers.
