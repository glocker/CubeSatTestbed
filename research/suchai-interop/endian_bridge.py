#!/usr/bin/env python3
"""Explicit CSP v1/ZMQ legacy-host-order to network-order bridge.

The bridge is intentionally outside CubeSatTestbed's protocol codec. It translates only the
four CSP identifier bytes after libcsp's one-byte ZeroMQ destination topic and preserves the
topic, payload and message length byte-for-byte.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import zmq

MINIMUM_MESSAGE_BYTES = 5


def swap_csp_id(message: bytes) -> bytes:
    """Reverse the four CSP v1 identifier bytes and preserve everything else."""

    if len(message) < MINIMUM_MESSAGE_BYTES:
        raise ValueError(
            f"CSP v1/ZMQ message has {len(message)} bytes; destination topic plus header need 5"
        )
    return message[:1] + message[1:5][::-1] + message[5:]


def run_bridge(log_path: Path | None = None) -> None:
    """Run a bidirectional translating XSUB/XPUB proxy until the process is terminated."""

    context = zmq.Context()
    legacy_in = context.socket(zmq.XSUB)
    legacy_out = context.socket(zmq.XPUB)
    network_in = context.socket(zmq.XSUB)
    network_out = context.socket(zmq.XPUB)
    legacy_in.bind("tcp://127.0.0.1:8002")
    legacy_out.bind("tcp://127.0.0.1:8001")
    network_in.bind("tcp://127.0.0.1:6000")
    network_out.bind("tcp://127.0.0.1:7000")

    poller = zmq.Poller()
    for socket in (legacy_in, legacy_out, network_in, network_out):
        poller.register(socket, zmq.POLLIN)

    log = log_path.open("w", encoding="utf-8", buffering=1) if log_path else None
    try:
        while True:
            events = dict(poller.poll())
            if legacy_in in events:
                message = legacy_in.recv()
                converted = swap_csp_id(message)
                network_out.send(converted)
                if log:
                    log.write(
                        f"legacy->network {message.hex(' ').upper()} => "
                        f"{converted.hex(' ').upper()}\n"
                    )
            if network_in in events:
                message = network_in.recv()
                converted = swap_csp_id(message)
                legacy_out.send(converted)
                if log:
                    log.write(
                        f"network->legacy {message.hex(' ').upper()} => "
                        f"{converted.hex(' ').upper()}\n"
                    )
            # XPUB emits subscription messages. Forward them to the opposite XSUB so only
            # actual cross-network subscribers govern what each side's publishers emit.
            if legacy_out in events:
                network_in.send(legacy_out.recv())
            if network_out in events:
                legacy_in.send(network_out.recv())
    finally:
        if log:
            log.close()
        for socket in (legacy_in, legacy_out, network_in, network_out):
            socket.close(linger=0)
        context.term()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--log", type=Path)
    args = parser.parse_args()
    run_bridge(args.log)


if __name__ == "__main__":
    main()
