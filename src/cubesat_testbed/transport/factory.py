"""Transport adapter factory for validated testbed setup configs."""

from __future__ import annotations

from collections.abc import Iterable

from cubesat_testbed.config import (
    InMemoryTransportConfig,
    KissTransportConfig,
    SocketCanTransportConfig,
    TransportConfig,
    ZmqTransportConfig,
)
from cubesat_testbed.transport.base import EndpointId, TransportAdapter
from cubesat_testbed.transport.in_memory import InMemoryBusAdapter
from cubesat_testbed.transport.kiss import KissAdapter
from cubesat_testbed.transport.socketcan import CanBusLike, SocketCanAdapter
from cubesat_testbed.transport.zmq import ZmqAdapter


def build_transport_adapter(
    config: TransportConfig,
    *,
    endpoints: Iterable[EndpointId] = (),
    socketcan_bus: CanBusLike | None = None,
    socketcan_send_timeout: float | None = 0.0,
    local_addresses: Iterable[int] = (),
    max_packet_bytes: int = 256,
    csp_protocol_version: int = 2,
) -> TransportAdapter:
    """Build the concrete transport adapter described by ``config``.

    ``endpoints`` applies only to ``in-memory`` transports. For ``socketcan``
    configs, ``interface`` and ``receive_own_messages`` are taken from the
    validated config; ``socketcan_bus`` exists for tests or advanced callers that
    already own a ``python-can`` bus object.

    ``local_addresses`` are the CSP addresses of the nodes the testbed simulates. On the
    whole-packet links (``kiss``, ``zmq``) a packet for one of them is delivered locally and
    never put on the link; on ``socketcan`` it goes on the bus and is also handed back
    locally (unless ``receive_own_messages`` already returns it). ``max_packet_bytes``
    applies only to the whole-packet links: the receive buffer applied to what is read.

    ``csp_protocol_version`` is the CSP version the link speaks: v1 or v2 on every transport.
    """

    if isinstance(config, InMemoryTransportConfig):
        return InMemoryBusAdapter(endpoints=endpoints, csp_protocol_version=csp_protocol_version)
    if isinstance(config, SocketCanTransportConfig):
        return SocketCanAdapter(
            interface=config.interface,
            receive_own_messages=config.receive_own_messages,
            send_timeout=socketcan_send_timeout,
            bus=socketcan_bus,
            csp_protocol_version=csp_protocol_version,
            local_addresses=local_addresses,
        )
    if isinstance(config, KissTransportConfig):
        return KissAdapter.open(
            config.device,
            baudrate=config.baudrate,
            local_addresses=local_addresses,
            max_packet_bytes=max_packet_bytes,
            csp_protocol_version=csp_protocol_version,
        )
    if isinstance(config, ZmqTransportConfig):
        return ZmqAdapter.open(
            config.publish_endpoint,
            config.subscribe_endpoint,
            settle_seconds=config.settle_seconds,
            local_addresses=local_addresses,
            max_packet_bytes=max_packet_bytes,
            csp_protocol_version=csp_protocol_version,
        )
    raise TypeError(f"unsupported transport config type {type(config).__name__}")


__all__ = ["build_transport_adapter"]
