"""In-memory CSP bus adapter for deterministic tests and CI.

This adapter does not require Linux SocketCAN, root privileges, or background
threads. Delivery is synchronous: a call to ``send`` immediately appends the
frame to deterministic in-process queues. Nothing here ever produces a frame
asynchronously (there is no separate thread or process that could), so a
``receive(timeout=...)`` call with an empty queue only ever sleeps out the
full timeout before giving up -- but doing so is still correct and meaningful:
it is what makes ``RealTimeClock``-paced real-time waits (see
``cubesat_testbed.clock``) behave the same way against this adapter as they
would against a real bus with no traffic, letting a scenario's real-time
pacing be rehearsed without CAN hardware.
"""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Iterable

from cubesat_testbed.transport.base import (
    EndpointId,
    Frame,
    TransportAdapter,
    TransportEndpointError,
    TransportEnvelope,
)
from cubesat_testbed.transport.can_protocol import can_protocol_for


class InMemoryBusAdapter(TransportAdapter):
    """Deterministic in-process CAN-like broadcast bus.

    The default receive stream (``endpoint=None``) acts as a bus monitor and sees
    every sent frame in send order. Connected endpoints receive frames sent after
    they connect; a sender does not receive its own frame on its endpoint queue.
    """

    def __init__(
        self, *, endpoints: Iterable[EndpointId] = (), csp_protocol_version: int = 2
    ) -> None:
        self._can_protocol = can_protocol_for(csp_protocol_version)
        self._monitor_queue: deque[TransportEnvelope] = deque()
        self._endpoint_queues: dict[EndpointId, deque[TransportEnvelope]] = {}
        self._next_sequence = 0

        for endpoint in endpoints:
            self.connect(endpoint)

    @property
    def endpoints(self) -> tuple[EndpointId, ...]:
        """Connected endpoint identifiers in deterministic connection order."""

        return tuple(self._endpoint_queues.keys())

    def connect(self, endpoint: EndpointId) -> None:
        """Create an endpoint-specific receive queue.

        Endpoint queues only receive frames sent after the endpoint is connected;
        historical bus-monitor backlog is not replayed.
        """

        endpoint = _validate_endpoint(endpoint)
        if endpoint in self._endpoint_queues:
            raise TransportEndpointError(f"endpoint {endpoint!r} is already connected")
        self._endpoint_queues[endpoint] = deque()

    def connect_endpoint(self, endpoint: EndpointId) -> None:
        """Alias for ``connect`` for call sites that prefer explicit naming."""

        self.connect(endpoint)

    def disconnect(self, endpoint: EndpointId) -> None:
        """Remove an endpoint-specific receive queue."""

        endpoint = _validate_endpoint(endpoint)
        if endpoint not in self._endpoint_queues:
            raise TransportEndpointError(f"endpoint {endpoint!r} is not connected")
        del self._endpoint_queues[endpoint]

    def disconnect_endpoint(self, endpoint: EndpointId) -> None:
        """Alias for ``disconnect`` for call sites that prefer explicit naming."""

        self.disconnect(endpoint)

    def send(
        self,
        frame: Frame,
        *,
        source: EndpointId | None = None,
    ) -> TransportEnvelope:
        """Synchronously broadcast one frame (CAN or whole packet) to receive queues."""

        if source is not None:
            source = _validate_endpoint(source)

        envelope = TransportEnvelope(frame=frame, sequence=self._next_sequence, source=source)
        self._next_sequence += 1

        self._monitor_queue.append(envelope)
        for endpoint, queue in self._endpoint_queues.items():
            if endpoint != source:
                queue.append(envelope)

        return envelope

    def receive(
        self,
        *,
        endpoint: EndpointId | None = None,
        timeout: float | None = None,
    ) -> TransportEnvelope | None:
        """Return the next queued frame for a stream, or ``None`` when empty.

        A non-empty queue always returns immediately, matching a real bus
        that already has a frame buffered. An empty queue with a positive
        ``timeout`` sleeps out the full timeout before returning ``None``:
        nothing can add to this adapter's queues from outside the call that's
        currently blocked (there is no producer thread), so re-checking
        early would never find anything -- but a caller pacing real-time
        waits against a :class:`~cubesat_testbed.clock.RealTimeClock` still
        needs that wall-clock time to genuinely pass, the same as it would
        waiting on a real, silent bus.
        """

        queue = self._queue_for(endpoint)
        if queue:
            return queue.popleft()
        if timeout is not None and timeout > 0:
            time.sleep(timeout)
        return None

    def pending_count(self, *, endpoint: EndpointId | None = None) -> int:
        """Return the number of frames currently queued for a stream."""

        return len(self._queue_for(endpoint))

    def clear(self, *, endpoint: EndpointId | None = None) -> None:
        """Drop currently queued frames from one stream without changing endpoints."""

        self._queue_for(endpoint).clear()

    def _queue_for(self, endpoint: EndpointId | None) -> deque[TransportEnvelope]:
        if endpoint is None:
            return self._monitor_queue

        endpoint = _validate_endpoint(endpoint)
        try:
            return self._endpoint_queues[endpoint]
        except KeyError as exc:
            raise TransportEndpointError(f"endpoint {endpoint!r} is not connected") from exc


def _validate_endpoint(endpoint: EndpointId) -> EndpointId:
    if isinstance(endpoint, bool):
        raise TransportEndpointError("endpoint id must be a non-bool string or integer")
    if isinstance(endpoint, str):
        if endpoint == "":
            raise TransportEndpointError("endpoint id must not be an empty string")
        return endpoint
    if isinstance(endpoint, int):
        if endpoint < 0:
            raise TransportEndpointError("integer endpoint id must be non-negative")
        return endpoint
    raise TransportEndpointError("endpoint id must be a string or integer")


__all__ = ["InMemoryBusAdapter"]
