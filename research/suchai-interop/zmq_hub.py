#!/usr/bin/env python3
"""Small bounded-process ZeroMQ XSUB/XPUB hub for the SUCHAI research check."""

from __future__ import annotations

import argparse

import zmq


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=int, required=True, help="XSUB port used by publishers")
    parser.add_argument("--output", type=int, required=True, help="XPUB port used by subscribers")
    args = parser.parse_args()

    context = zmq.Context()
    incoming = context.socket(zmq.XSUB)
    outgoing = context.socket(zmq.XPUB)
    incoming.bind(f"tcp://127.0.0.1:{args.input}")
    outgoing.bind(f"tcp://127.0.0.1:{args.output}")
    try:
        zmq.proxy(incoming, outgoing)
    finally:
        incoming.close(linger=0)
        outgoing.close(linger=0)
        context.term()


if __name__ == "__main__":
    main()
