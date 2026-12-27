#!/usr/bin/env python3
"""Reproduce the SUCHAI CSP v1/ZMQ integration finding and its explicit adapter.

This is a repository-owned external interoperability check, not a packaged deterministic case.
It runs pinned SUCHAI binaries in Docker and the current CubeSatTestbed checkout on the host.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import platform
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Self

import zmq

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
INPUTS = HERE / "inputs"
DEFAULT_OUTPUT = ROOT / "build/suchai-interop"
IMAGE = "cubesat-testbed-suchai-interop:0112c75d"
SUCHAI_REVISION = "0112c75dbe3329065805a36fc9f4a56d30cc13cd"
LIBCSP_REVISION = "8665766a9ff2e362a423d9dd4e978c12a5d8bfb1"
SUCHAI_URL = "https://gitlab.com/spel-uchile/flight-software/suchai-flight-software-v2"
OFFICIAL_LIBCSP_REVISION = "v2.1 commit 48f7fb0"
CLI = Path(sys.executable).with_name("cubesat-testbed")


class CheckError(RuntimeError):
    """Infrastructure or orchestration failure, distinct from an expected mismatch."""


@dataclass(frozen=True, slots=True)
class Header:
    priority: int
    source: int
    destination: int
    destination_port: int
    source_port: int
    flags: int


@dataclass(slots=True)
class Check:
    name: str
    phase: str
    expected: str
    actual: str
    passed: bool
    evidence: list[str]

    def as_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "phase": self.phase,
            "expected": self.expected,
            "actual": self.actual,
            "passed": self.passed,
            "evidence": self.evidence,
        }


def decode_header(message: bytes, byteorder: str) -> Header:
    if len(message) < 5:
        raise ValueError(f"message has {len(message)} bytes; CSP v1/ZMQ needs at least 5")
    value = int.from_bytes(message[1:5], byteorder)
    return Header(
        priority=(value >> 30) & 0x03,
        source=(value >> 25) & 0x1F,
        destination=(value >> 20) & 0x1F,
        destination_port=(value >> 14) & 0x3F,
        source_port=(value >> 8) & 0x3F,
        flags=value & 0xFF,
    )


def payload(message: bytes) -> bytes:
    return message[5:]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(
    command: list[str],
    *,
    cwd: Path = ROOT,
    timeout: float = 300,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(
        command,
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if check and completed.returncode != 0:
        raise CheckError(
            f"command failed ({completed.returncode}): {' '.join(command)}\n"
            f"stdout:\n{completed.stdout}\nstderr:\n{completed.stderr}"
        )
    return completed


class Capture:
    def __init__(self, endpoint: str) -> None:
        self.endpoint = endpoint
        self.messages: list[bytes] = []
        self._stop = threading.Event()
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._receive, daemon=True)

    def _receive(self) -> None:
        context = zmq.Context()
        socket = context.socket(zmq.SUB)
        socket.setsockopt(zmq.SUBSCRIBE, b"")
        socket.setsockopt(zmq.RCVTIMEO, 100)
        socket.connect(self.endpoint)
        self._ready.set()
        try:
            while not self._stop.is_set():
                try:
                    self.messages.append(socket.recv())
                except zmq.Again:
                    pass
        finally:
            socket.close(linger=0)
            context.term()

    def start(self) -> None:
        self._thread.start()
        if not self._ready.wait(timeout=2):
            raise CheckError(f"capture did not connect to {self.endpoint}")
        time.sleep(0.5)

    def close(self) -> None:
        self._stop.set()
        self._thread.join(timeout=2)
        if self._thread.is_alive():
            raise CheckError(f"capture did not stop on {self.endpoint}")


class Process:
    def __init__(
        self,
        command: list[str],
        log_path: Path,
        *,
        cwd: Path = ROOT,
        stdin: bool = False,
        container_name: str | None = None,
    ) -> None:
        self.log_path = log_path
        self.container_name = container_name
        self._log = log_path.open("w", encoding="utf-8")
        self.process = subprocess.Popen(
            command,
            cwd=cwd,
            stdin=subprocess.PIPE if stdin else subprocess.DEVNULL,
            stdout=self._log,
            stderr=subprocess.STDOUT,
            text=True,
        )

    def ensure_running(self) -> None:
        if self.process.poll() is not None:
            self._log.flush()
            raise CheckError(
                f"process exited with {self.process.returncode}; inspect {self.log_path}"
            )

    def send(self, line: str) -> None:
        if self.process.stdin is None:
            raise CheckError("process has no stdin")
        self.process.stdin.write(line + "\n")
        self.process.stdin.flush()

    def wait(self, timeout: float) -> int:
        return self.process.wait(timeout=timeout)

    def close(self) -> None:
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)
        if self.container_name:
            run(["docker", "rm", "-f", self.container_name], timeout=20, check=False)
        self._log.close()


class Session:
    def __init__(self) -> None:
        self.processes: list[Process] = []
        self.captures: list[Capture] = []

    def process(self, *args: Any, **kwargs: Any) -> Process:
        process = Process(*args, **kwargs)
        self.processes.append(process)
        return process

    def capture(self, endpoint: str) -> Capture:
        capture = Capture(endpoint)
        capture.start()
        self.captures.append(capture)
        return capture

    def close(self) -> None:
        for capture in reversed(self.captures):
            capture.close()
        for process in reversed(self.processes):
            process.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()


def start_hub(session: Session, logs: Path, name: str, incoming: int, outgoing: int) -> Process:
    process = session.process(
        [
            sys.executable,
            str(HERE / "zmq_hub.py"),
            "--input",
            str(incoming),
            "--output",
            str(outgoing),
        ],
        logs / f"{name}.log",
    )
    time.sleep(0.5)
    process.ensure_running()
    return process


def start_bridge(session: Session, logs: Path, bridge_log: Path) -> Process:
    process = session.process(
        [sys.executable, str(HERE / "endian_bridge.py"), "--log", str(bridge_log)],
        logs / "endian-bridge-process.log",
    )
    time.sleep(0.5)
    process.ensure_running()
    return process


def start_node(session: Session, logs: Path, address: int, label: str) -> Process:
    container_name = f"cubesat-suchai-{os.getpid()}-{label}"
    process = session.process(
        [
            "docker",
            "run",
            "--rm",
            "-i",
            "--network",
            "host",
            "--name",
            container_name,
            IMAGE,
            f"/opt/suchai-node{address}",
        ],
        logs / f"{label}.log",
        stdin=True,
        container_name=container_name,
    )
    time.sleep(2.0)
    process.ensure_running()
    return process


def run_testbed(
    output: Path,
    name: str,
    setup: str,
    scenario: str,
    *,
    action: Callable[[], None] | None = None,
    action_delay: float = 0.0,
) -> tuple[int, str]:
    log_path = output / "logs" / f"{name}.log"
    html_path = output / "testbed" / f"{name}.html"
    record_path = output / "testbed" / f"{name}.run.json"
    log = log_path.open("w", encoding="utf-8")
    process = subprocess.Popen(
        [
            str(CLI),
            "run",
            "--config",
            str(INPUTS / setup),
            "--scenario",
            str(INPUTS / scenario),
            "--realtime",
            "--trace",
            "--quiet",
            "--html",
            str(html_path),
            "--record",
            str(record_path),
        ],
        cwd=ROOT,
        stdout=log,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        if action is not None:
            time.sleep(action_delay)
            action()
        code = process.wait(timeout=20)
    except subprocess.TimeoutExpired as exc:
        process.kill()
        process.wait(timeout=5)
        raise CheckError(f"CubeSatTestbed run {name} timed out") from exc
    finally:
        log.close()
    return code, log_path.read_text(encoding="utf-8", errors="replace")


def find_message(
    messages: list[bytes],
    byteorder: str,
    *,
    source: int,
    destination: int,
    destination_port: int,
    wanted_payload: bytes | None = None,
) -> bytes | None:
    for message in messages:
        try:
            header = decode_header(message, byteorder)
        except ValueError:
            continue
        if (
            header.source == source
            and header.destination == destination
            and header.destination_port == destination_port
            and (wanted_payload is None or payload(message) == wanted_payload)
        ):
            return message
    return None


def run_record_events(output: Path, name: str) -> list[dict[str, Any]]:
    record_path = output / "testbed" / f"{name}.run.json"
    record = json.loads(record_path.read_text(encoding="utf-8"))
    return record["events"]


def find_record_frame(
    events: list[dict[str, Any]],
    *,
    direction: str,
    source: int,
    destination: int,
    destination_port: int,
    wanted_payload: bytes | None = None,
) -> dict[str, Any] | None:
    for event in events:
        if event.get("kind") != "frame":
            continue
        body = event["body"]
        frame_payload = bytes.fromhex(body["payload"])
        if (
            body["direction"] == direction
            and body["source"] == source
            and body["destination"] == destination
            and body["destination_port"] == destination_port
            and (wanted_payload is None or frame_payload == wanted_payload)
        ):
            return body
    return None


def has_failed_assertion(events: list[dict[str, Any]], detail: str) -> bool:
    return any(
        event.get("kind") == "assertion"
        and not event["body"]["passed"]
        and detail in event["body"]["detail"]
        for event in events
    )


def add_check(
    checks: list[Check],
    name: str,
    phase: str,
    expected: str,
    condition: bool,
    actual: str,
    evidence: list[str],
) -> None:
    checks.append(Check(name, phase, expected, actual, condition, evidence))


def write_capture(
    output: Path,
    name: str,
    messages: list[bytes],
    *,
    description: str,
    command: str,
    cubesat_revision: str,
) -> str:
    path = output / "captures" / f"{name}.txt"
    path.write_text(
        "".join(message.hex(" ").upper() + "\n" for message in messages), encoding="utf-8"
    )
    metadata = path.with_suffix(".meta.toml")
    metadata.write_text(
        "\n".join(
            [
                'format = "ZeroMQ messages, uppercase space-separated hex, one per line"',
                f"description = {json.dumps(description)}",
                f"command = {json.dumps(command)}",
                f'capture = "{path.name}"',
                f'sha256 = "{sha256(path)}"',
                f'suchai_revision = "{SUCHAI_REVISION}"',
                f'suchai_libcsp_revision = "{LIBCSP_REVISION}"',
                f'cubesat_testbed_revision = "{cubesat_revision}"',
                "",
            ]
        ),
        encoding="utf-8",
    )
    return str(path.relative_to(output))


def baseline(output: Path, checks: list[Check], revision: str) -> None:
    with Session() as session:
        start_hub(session, output / "logs", "baseline-hub", 8002, 8001)
        capture = session.capture("tcp://127.0.0.1:8001")
        node1 = start_node(session, output / "logs", 1, "baseline-node1")
        node10 = start_node(session, output / "logs", 10, "baseline-node10")
        time.sleep(1.0)
        node10.send("com_ping 1")
        time.sleep(1.0)
        node10.send("com_send_cmd 1 help")
        time.sleep(1.0)
        node1.send("tm_send_status 10")
        time.sleep(2.0)
        capture.close()
        session.captures.remove(capture)
        messages = list(capture.messages)

    capture_path = write_capture(
        output,
        "baseline",
        messages,
        description="Untouched pinned SUCHAI node 10 and node 1 traffic",
        command="baseline: com_ping 1; com_send_cmd 1 help; tm_send_status 10",
        cubesat_revision=revision,
    )
    node1_log = (output / "logs/baseline-node1.log").read_text(errors="replace")
    node10_log = (output / "logs/baseline-node10.log").read_text(errors="replace")
    ping = find_message(messages, "little", source=10, destination=1, destination_port=1)
    command = find_message(
        messages, "little", source=10, destination=1, destination_port=11, wanted_payload=b"help"
    )
    acknowledgement = next(
        (
            message
            for message in messages
            if decode_header(message, "little").source == 1 and payload(message) == b"\xc8"
        ),
        None,
    )
    telemetry = find_message(messages, "little", source=1, destination=10, destination_port=16)
    telemetry_ok = bool(
        telemetry
        and len(payload(telemetry)) == 200
        and payload(telemetry)[2:4] == b"\x01\x01"
        and int.from_bytes(payload(telemetry)[4:8], "big") == 17
    )
    add_check(
        checks,
        "pinned SUCHAI ping",
        "baseline",
        "node 10 receives a successful ping reply from node 1",
        ping is not None
        and "Ping to 1 took -1" not in node10_log
        and "Ping to 1 took" in node10_log,
        "request captured and positive ping result logged" if ping else "request not captured",
        [capture_path, "logs/baseline-node10.log"],
    )
    add_check(
        checks,
        "pinned SUCHAI command port 11",
        "baseline",
        "node 1 executes help and returns 0xC8",
        command is not None
        and acknowledgement is not None
        and "Running the command: 25 help" in node1_log,
        "help execution and acknowledgement observed",
        [capture_path, "logs/baseline-node1.log"],
    )
    add_check(
        checks,
        "pinned SUCHAI telemetry port 16",
        "baseline",
        "node 10 parses one 200-byte type-1 status frame with 17 samples",
        telemetry_ok and "Received: 200 bytes" in node10_log and "Samples : 17" in node10_log,
        "200-byte frame and receiver parse observed"
        if telemetry_ok
        else "frame contract not observed",
        [capture_path, "logs/baseline-node10.log"],
    )


def direct_failure(output: Path, checks: list[Check], revision: str) -> None:
    # SUCHAI -> CubeSatTestbed.
    with Session() as session:
        start_hub(session, output / "logs", "direct-inbound-hub", 8002, 8001)
        capture = session.capture("tcp://127.0.0.1:8001")
        node10 = start_node(session, output / "logs", 10, "direct-node10")
        code, trace = run_testbed(
            output,
            "direct-suchai-to-testbed",
            "legacy-testbed-node1.toml",
            "wait-for-peer.yaml",
            action=lambda: node10.send("com_ping 1"),
            action_delay=2.5,
        )
        time.sleep(0.5)
        capture.close()
        session.captures.remove(capture)
        inbound_messages = list(capture.messages)
    inbound_path = write_capture(
        output,
        "direct-suchai-to-testbed",
        inbound_messages,
        description="Direct legacy host-order SUCHAI ping presented to CubeSatTestbed",
        command="SUCHAI node 10: com_ping 1",
        cubesat_revision=revision,
    )
    request = find_message(inbound_messages, "little", source=10, destination=1, destination_port=1)
    little = decode_header(request, "little") if request else None
    big = decode_header(request, "big") if request else None
    node10_log = (output / "logs/direct-node10.log").read_text(errors="replace")
    inbound_ok = bool(
        code == 0
        and request
        and little
        and big
        and little.source == 10
        and little.destination == 1
        and little.destination_port == 1
        and big != little
        and big.flags == 0x94
        and "CSP_FFRAG packets are not supported" in trace
        and "Ping to 1 took -1" in node10_log
    )
    add_check(
        checks,
        "direct SUCHAI to CubeSatTestbed mismatch",
        "failure",
        "captured host-order request is misdecoded and visibly dropped, then ping times out",
        inbound_ok,
        f"little={little}; big={big}; timeout={'Ping to 1 took -1' in node10_log}",
        [inbound_path, "logs/direct-suchai-to-testbed.log", "logs/direct-node10.log"],
    )

    # CubeSatTestbed -> SUCHAI.
    with Session() as session:
        start_hub(session, output / "logs", "direct-outbound-hub", 8002, 8001)
        capture = session.capture("tcp://127.0.0.1:8001")
        start_node(session, output / "logs", 1, "direct-node1")
        code, _trace = run_testbed(
            output,
            "direct-testbed-to-suchai",
            "legacy-testbed-node10.toml",
            "ping-suchai.yaml",
        )
        time.sleep(0.5)
        capture.close()
        session.captures.remove(capture)
        outbound_messages = list(capture.messages)
    outbound_path = write_capture(
        output,
        "direct-testbed-to-suchai",
        outbound_messages,
        description="Direct network-order CubeSatTestbed ping presented to legacy SUCHAI",
        command="CubeSatTestbed request service ping from node 10 to node 1",
        cubesat_revision=revision,
    )
    request = find_message(outbound_messages, "big", source=10, destination=1, destination_port=1)
    big = decode_header(request, "big") if request else None
    little = decode_header(request, "little") if request else None
    node1_log = (output / "logs/direct-node1.log").read_text(errors="replace")
    events = run_record_events(output, "direct-testbed-to-suchai")
    timed_out = has_failed_assertion(events, "no reply from suchai")
    outbound_ok = bool(
        code == 1
        and request
        and big
        and little
        and big.source == 10
        and big.destination == 1
        and big.destination_port == 1
        and little != big
        and little.flags == 0x94
        and timed_out
        and "INP: S 0, D 5, Dp 4, Sp 16" in node1_log
    )
    add_check(
        checks,
        "direct CubeSatTestbed to SUCHAI mismatch",
        "failure",
        "captured network-order request is misdecoded by SUCHAI and gets no reply",
        outbound_ok,
        f"big={big}; little={little}; testbed_exit={code}; timeout={timed_out}",
        [
            outbound_path,
            "logs/direct-testbed-to-suchai.log",
            "logs/direct-node1.log",
            "testbed/direct-testbed-to-suchai.run.json",
        ],
    )


def bridged(output: Path, checks: list[Check], revision: str) -> None:
    # SUCHAI -> CubeSatTestbed ping.
    with Session() as session:
        bridge_log = output / "logs/bridge-inbound.log"
        start_bridge(session, output / "logs", bridge_log)
        capture = session.capture("tcp://127.0.0.1:8001")
        node10 = start_node(session, output / "logs", 10, "bridged-node10")
        code, _trace = run_testbed(
            output,
            "bridged-suchai-to-testbed",
            "network-testbed-node1.toml",
            "wait-for-peer.yaml",
            action=lambda: node10.send("com_ping 1"),
            action_delay=2.5,
        )
        time.sleep(0.5)
        capture.close()
        session.captures.remove(capture)
        messages = list(capture.messages)
    path = write_capture(
        output,
        "bridged-suchai-to-testbed",
        messages,
        description="Legacy-side ping traffic translated to CubeSatTestbed network order",
        command="SUCHAI node 10: com_ping 1 through explicit endian bridge",
        cubesat_revision=revision,
    )
    node10_log = (output / "logs/bridged-node10.log").read_text(errors="replace")
    add_check(
        checks,
        "bridged SUCHAI to CubeSatTestbed ping",
        "fixed",
        "ping succeeds through a bridge that swaps only CSP ID bytes",
        code == 0 and "Ping to 1 took" in node10_log and "Ping to 1 took -1" not in node10_log,
        "positive SUCHAI ping result and clean CubeSatTestbed run",
        [path, "logs/bridge-inbound.log", "testbed/bridged-suchai-to-testbed.html"],
    )

    # CubeSatTestbed -> SUCHAI ping.
    with Session() as session:
        start_bridge(session, output / "logs", output / "logs/bridge-outbound.log")
        capture = session.capture("tcp://127.0.0.1:8001")
        start_node(session, output / "logs", 1, "bridged-node1-ping")
        code, _trace = run_testbed(
            output,
            "bridged-testbed-to-suchai",
            "network-testbed-node10.toml",
            "ping-suchai.yaml",
        )
        time.sleep(0.5)
        capture.close()
        session.captures.remove(capture)
        messages = list(capture.messages)
    path = write_capture(
        output,
        "bridged-testbed-to-suchai",
        messages,
        description="CubeSatTestbed ping translated to legacy SUCHAI host order",
        command="CubeSatTestbed request service ping through explicit endian bridge",
        cubesat_revision=revision,
    )
    add_check(
        checks,
        "bridged CubeSatTestbed to SUCHAI ping",
        "fixed",
        "CubeSatTestbed request receives SUCHAI's echoed payload",
        code == 0,
        f"CubeSatTestbed exit={code}",
        [path, "logs/bridge-outbound.log", "testbed/bridged-testbed-to-suchai.html"],
    )

    # Command port 11.
    with Session() as session:
        start_bridge(session, output / "logs", output / "logs/bridge-command.log")
        capture = session.capture("tcp://127.0.0.1:8001")
        start_node(session, output / "logs", 1, "bridged-node1-command")
        code, _trace = run_testbed(
            output,
            "bridged-command",
            "network-command.toml",
            "help-command.yaml",
        )
        time.sleep(0.5)
        capture.close()
        session.captures.remove(capture)
        messages = list(capture.messages)
    path = write_capture(
        output,
        "bridged-command",
        messages,
        description="CubeSatTestbed help command and SUCHAI acknowledgement on port 11",
        command="CubeSatTestbed send_command help through explicit endian bridge",
        cubesat_revision=revision,
    )
    node1_log = (output / "logs/bridged-node1-command.log").read_text(errors="replace")
    events = run_record_events(output, "bridged-command")
    request = find_record_frame(
        events,
        direction="TX",
        source=10,
        destination=1,
        destination_port=11,
        wanted_payload=b"help",
    )
    acknowledgement = find_record_frame(
        events,
        direction="RX",
        source=1,
        destination=10,
        destination_port=11,
        wanted_payload=b"\xc8",
    )
    add_check(
        checks,
        "bridged command port 11",
        "fixed",
        "SUCHAI executes help and returns acknowledgement 0xC8",
        code == 0
        and request is not None
        and acknowledgement is not None
        and "Running the command: 25 help" in node1_log,
        "help execution and 0xC8 observed",
        [
            path,
            "logs/bridged-node1-command.log",
            "testbed/bridged-command.html",
            "testbed/bridged-command.run.json",
        ],
    )

    # Telemetry port 16.
    with Session() as session:
        start_bridge(session, output / "logs", output / "logs/bridge-telemetry.log")
        capture = session.capture("tcp://127.0.0.1:8001")
        node1 = start_node(session, output / "logs", 1, "bridged-node1-telemetry")
        code, trace = run_testbed(
            output,
            "bridged-telemetry",
            "network-testbed-node10.toml",
            "wait-for-peer.yaml",
            action=lambda: node1.send("tm_send_status 10"),
            action_delay=2.5,
        )
        time.sleep(0.5)
        capture.close()
        session.captures.remove(capture)
        messages = list(capture.messages)
    path = write_capture(
        output,
        "bridged-telemetry",
        messages,
        description="SUCHAI 200-byte status telemetry translated to CubeSatTestbed",
        command="SUCHAI node 1: tm_send_status 10 through explicit endian bridge",
        cubesat_revision=revision,
    )
    events = run_record_events(output, "bridged-telemetry")
    telemetry = find_record_frame(
        events, direction="RX", source=1, destination=10, destination_port=16
    )
    frame = bytes.fromhex(telemetry["payload"]) if telemetry else b""
    intact = bool(
        len(frame) == 200 and frame[2:4] == b"\x01\x01" and int.from_bytes(frame[4:8], "big") == 17
    )
    add_check(
        checks,
        "bridged telemetry port 16",
        "fixed",
        "CubeSatTestbed receives the intact 200-byte status frame; exact-port routing limitation stays visible",
        code == 0
        and intact
        and "RX link=zmq" in trace
        and "dport=16" in trace
        and "unrouted" in trace,
        "CSP and application frame intact; dynamic source port remains unrouted",
        [
            path,
            "logs/bridge-telemetry.log",
            "testbed/bridged-telemetry.html",
            "testbed/bridged-telemetry.run.json",
        ],
    )


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# SUCHAI interoperability product check",
        "",
        f"**Result: {report['status']}**",
        "",
        (
            "CubeSatTestbed found a reproducible integration incompatibility in a real open "
            "CubeSat flight-software stack: pinned SUCHAI and official libcsp v2.1 disagree on "
            "CSP v1/ZMQ identifier byte order. An explicit four-byte adapter restores the "
            "measured paths."
        ),
        "",
        "| Phase | Check | Result | Actual |",
        "| --- | --- | --- | --- |",
    ]
    for check in report["checks"]:
        result = "PASS" if check["passed"] else "FAIL"
        lines.append(f"| {check['phase']} | {check['name']} | {result} | {check['actual']} |")
    lines.extend(
        [
            "",
            "## Product assessment",
            "",
            (
                "**Useful for:** executable cross-implementation protocol checks, retaining raw "
                "wire evidence, commands and telemetry as a CI regression, and distinguishing "
                "malformed, timeout and unrouted outcomes."
            ),
            "",
            (
                "**Not proved useful for:** flight hardware, radio links, physical timing, a "
                "flight-image claim, or automatic root-cause diagnosis. The endian conclusion "
                "still comes from comparing both byte interpretations. Telemetry signal decoding "
                "remains blocked by SUCHAI's random ephemeral source port and CubeSatTestbed's "
                "exact route contract."
            ),
            "",
            "## Claim boundary",
            "",
            *[f"- {item}" for item in report["limitations"]],
            "",
            (
                "See `report.json` for revisions, hashes and evidence paths. Individual "
                "CubeSatTestbed HTML reports and run records are under `testbed/`."
            ),
            "",
        ]
    )
    return "\n".join(lines)


def render_html(report: dict[str, Any]) -> str:
    rows = "".join(
        "<tr>"
        f"<td>{html.escape(check['phase'])}</td>"
        f"<td>{html.escape(check['name'])}</td>"
        f"<td>{'PASS' if check['passed'] else 'FAIL'}</td>"
        f"<td>{html.escape(check['actual'])}</td>"
        f"<td>{'<br>'.join(html.escape(path) for path in check['evidence'])}</td>"
        "</tr>"
        for check in report["checks"]
    )
    limitations = "".join(f"<li>{html.escape(item)}</li>" for item in report["limitations"])
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><title>SUCHAI interoperability product check</title>
<style>body{{font:16px system-ui;max-width:1100px;margin:2rem auto;padding:0 1rem}}table{{border-collapse:collapse;width:100%}}th,td{{border:1px solid #999;padding:.5rem;text-align:left}}code{{word-break:break-all}}.pass{{color:green}}.fail{{color:#b00}}</style>
<h1>SUCHAI interoperability product check</h1>
<h2 class="{"pass" if report["status"] == "PASS" else "fail"}">{html.escape(report["status"])}</h2>
<p>CubeSatTestbed found a reproducible CSP v1/ZMQ integration incompatibility in pinned open SUCHAI flight software. Direct traffic fails because the two implementations use different byte order for the four CSP identifier bytes; an explicit adapter restores the measured ping, command and telemetry paths.</p>
<table><thead><tr><th>Phase</th><th>Check</th><th>Result</th><th>Actual</th><th>Evidence</th></tr></thead><tbody>{rows}</tbody></table>
<h2>Product assessment</h2>
<p><strong>Useful for:</strong> executable cross-implementation checks, raw wire evidence and CI regression across ping, command and telemetry paths.</p>
<p><strong>Not proved useful for:</strong> flight hardware/radio validation or automatic root-cause diagnosis. The dynamic SUCHAI source port also prevents configured telemetry signal routing.</p>
<h2>Claim boundary</h2><ul>{limitations}</ul>
<p>Machine-readable provenance: <code>report.json</code>. CubeSatTestbed reports and run records: <code>testbed/</code>.</p>
</html>"""


def image_provenance() -> dict[str, object]:
    inspected = run(["docker", "image", "inspect", IMAGE, "--format", "{{json .}}"])
    data = json.loads(inspected.stdout)
    hashes = run(["docker", "run", "--rm", IMAGE, "cat", "/opt/suchai-binaries.sha256"])
    binaries = {}
    for line in hashes.stdout.splitlines():
        digest, path = line.split(maxsplit=1)
        binaries[Path(path).name] = digest
    return {"image_id": data["Id"], "labels": data["Config"]["Labels"], "binaries": binaries}


def build_image() -> None:
    run(
        [
            "docker",
            "build",
            "--network",
            "host",
            "--file",
            str(HERE / "Dockerfile.suchai"),
            "--tag",
            IMAGE,
            str(HERE),
        ],
        timeout=900,
    )


def prepare_output(output: Path) -> None:
    if output.exists():
        shutil.rmtree(output)
    for name in ("captures", "logs", "testbed"):
        (output / name).mkdir(parents=True, exist_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--skip-build", action="store_true")
    args = parser.parse_args()

    if platform.system() != "Linux":
        raise SystemExit("SUCHAI interoperability check requires Linux Docker host networking")
    if not CLI.is_file():
        raise SystemExit(f"{CLI} is missing; run through research/suchai-interop/run.sh")

    output = args.output.resolve()
    prepare_output(output)
    started = time.monotonic()
    revision = run(["git", "rev-parse", "HEAD"]).stdout.strip()
    checks: list[Check] = []
    error: str | None = None
    image: dict[str, object] = {}
    try:
        if not args.skip_build:
            build_image()
        image = image_provenance()
        baseline(output, checks, revision)
        direct_failure(output, checks, revision)
        bridged(output, checks, revision)
    except (CheckError, OSError, subprocess.TimeoutExpired, ValueError) as exc:
        error = str(exc)

    status = "PASS" if error is None and checks and all(item.passed for item in checks) else "FAIL"
    report: dict[str, Any] = {
        "schema": "cubesat-testbed.suchai-interop-report",
        "schema_version": 1,
        "generated_at": datetime.now(UTC).isoformat(),
        "duration_seconds": round(time.monotonic() - started, 3),
        "status": status,
        "error": error,
        "revisions": {
            "cubesat_testbed": revision,
            "suchai": SUCHAI_REVISION,
            "suchai_source": SUCHAI_URL,
            "suchai_libcsp": LIBCSP_REVISION,
            "official_libcsp_control": OFFICIAL_LIBCSP_REVISION,
        },
        "environment": {"platform": platform.platform(), "python": sys.version},
        "image": image,
        "inputs": {
            str(path.relative_to(ROOT)): sha256(path)
            for path in sorted(INPUTS.iterdir())
            if path.is_file()
        },
        "checks": [item.as_dict() for item in checks],
        "limitations": [
            "This checks pinned public SUCHAI Linux/ZMQ flight software, not a flight image or a spacecraft physical link.",
            "The finding is an integration incompatibility, not a claim that either project violates its own documented contract.",
            "The endian bridge is explicit research adapter evidence; CubeSatTestbed's official-libcsp big-endian codec is unchanged.",
            "Port-16 telemetry is received intact but remains unrouted because SUCHAI chooses a random ephemeral source port.",
            "Command success is proven by SUCHAI execution log and captured 0xC8 acknowledgement; CubeSatTestbed commands are fire-and-forget.",
        ],
    }
    (output / "report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (output / "report.md").write_text(render_markdown(report), encoding="utf-8")
    (output / "report.html").write_text(render_html(report), encoding="utf-8")
    print(f"{status}: {output / 'report.html'}")
    if error:
        print(error, file=sys.stderr)
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
