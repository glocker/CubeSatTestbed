from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
RESEARCH = ROOT / "research/suchai-interop"


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, RESEARCH / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def test_endian_bridge_changes_only_the_csp_identifier() -> None:
    bridge = _load("endian_bridge")
    legacy = bytes.fromhex("01 00 70 10 94 00 01 02 03")

    network = bridge.swap_csp_id(legacy)

    assert network == bytes.fromhex("01 94 10 70 00 00 01 02 03")
    assert network[0] == legacy[0]
    assert network[5:] == legacy[5:]
    assert bridge.swap_csp_id(network) == legacy


def test_endian_bridge_rejects_a_message_without_a_complete_header() -> None:
    bridge = _load("endian_bridge")

    with pytest.raises(ValueError, match="need 5"):
        bridge.swap_csp_id(b"\x01\x02\x03\x04")


def test_research_runner_decodes_both_interpretations_explicitly() -> None:
    runner = _load("runner")
    legacy = bytes.fromhex("01 00 70 10 94 00 01 02 03")

    correct = runner.decode_header(legacy, "little")
    mismatch = runner.decode_header(legacy, "big")

    assert (correct.source, correct.destination, correct.destination_port, correct.flags) == (
        10,
        1,
        1,
        0,
    )
    assert mismatch != correct
    assert mismatch.flags == 0x94


def test_research_runner_finds_frames_and_timeouts_in_run_records() -> None:
    runner = _load("runner")
    events = [
        {
            "kind": "frame",
            "body": {
                "direction": "RX",
                "source": 1,
                "destination": 10,
                "destination_port": 11,
                "payload": "c8",
            },
        },
        {
            "kind": "assertion",
            "body": {
                "passed": False,
                "detail": "suchai.services.ping: no reply from suchai within 3.000000 s",
            },
        },
    ]

    frame = runner.find_record_frame(
        events,
        direction="RX",
        source=1,
        destination=10,
        destination_port=11,
        wanted_payload=b"\xc8",
    )

    assert frame is not None
    assert runner.has_failed_assertion(events, "no reply from suchai")
