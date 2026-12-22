from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from cubesat_testbed.main import main
from cubesat_testbed.report import compare_run_records, load_run_record, write_run_record

CASE = "stale-eps-housekeeping"
Record = dict[str, Any]


@pytest.fixture
def records(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> dict[str, Record]:
    directory = tmp_path / "records"
    assert main(["case", "run", CASE, "--record-dir", str(directory), "--quiet"]) == 0
    assert capsys.readouterr().out == ""
    return {
        name: load_run_record(directory / f"{name}.run.json")
        for name in ("baseline", "failure", "fixed")
    }


def _first_event(record: Record, kind: str) -> dict[str, Any]:
    return next(event for event in record["events"] if event["kind"] == kind)  # type: ignore[union-attr]


def test_record_contains_inputs_and_every_observation_kind(
    records: dict[str, Record],
) -> None:
    record = records["failure"]
    assert record["schema"] == {"name": "cubesat-testbed.run-record", "version": 1}
    inputs = record["inputs"]
    assert set(inputs["source_sha256"]) == {"case_manifest", "setup", "scenario"}  # type: ignore[index]
    assert inputs["setup"]["effective"]["bus_faults"]["seed"] == 23  # type: ignore[index]
    assert inputs["rules"]["effective"]["obc"][0]["condition"]["signal"] == (  # type: ignore[index]
        "eps.telemetry.battery_voltage_v"
    )
    events = record["events"]  # type: ignore[assignment]
    assert {event["kind"] for event in events} >= {
        "scenario_step",
        "frame",
        "decoded_signal",
        "bus_fault",
        "drop",
        "assertion",
    }
    assert [event["sequence"] for event in events] == list(range(1, len(events) + 1))
    signal = _first_event(record, "decoded_signal")
    assertion = _first_event(record, "assertion")
    assert signal["relations"][0]["type"] == "observed_from"
    assert assertion["relations"][0]["type"] == "evaluated_from"


def test_identical_records_have_no_divergence(records: dict[str, Record]) -> None:
    result = compare_run_records(records["baseline"], copy.deepcopy(records["baseline"]))
    assert result["identical"]
    assert result["input_differences"] == []
    assert result["first_observable_divergence"] is None
    assert result["changes"] == []


def test_one_byte_frame_change_aligns_as_modified(records: dict[str, Record]) -> None:
    right = copy.deepcopy(records["baseline"])
    frame = _first_event(right, "frame")
    old = frame["body"]["data"]  # type: ignore[index]
    frame["body"]["data"] = old[:-2] + ("00" if old[-2:] != "00" else "01")  # type: ignore[index]

    result = compare_run_records(records["baseline"], right)
    first = result["first_observable_divergence"]
    assert result["first_divergence"]["kind"] == "runtime"  # type: ignore[index]
    assert first["change"] == "modified" and first["alignment"] == "primary"  # type: ignore[index]
    assert first["differences"] == [  # type: ignore[index]
        {"path": "/body/data", "change": "changed", "left": old, "right": frame["body"]["data"]}  # type: ignore[index]
    ]


def test_lost_fragment_realigns_at_the_following_frame(
    records: dict[str, Record],
) -> None:
    left = records["baseline"]
    right = copy.deepcopy(left)
    events = right["events"]  # type: ignore[assignment]
    index = next(
        i
        for i, event in enumerate(events)
        if event["kind"] == "frame"
        and event["body"]["direction"] == "RX"
        and event["body"]["time"] == 2_000_000
        and event["body"]["frame_count"] == 1
    )
    lost = events.pop(index)

    result = compare_run_records(left, right)
    first = result["first_observable_divergence"]
    assert first["change"] == "missing_on_right" and first["left"]["id"] == lost["id"]  # type: ignore[index]
    assert len(result["changes"]) == 1  # type: ignore[arg-type]


def test_frame_delay_aligns_as_a_timing_change(records: dict[str, Record]) -> None:
    right = copy.deepcopy(records["baseline"])
    frame = _first_event(right, "frame")
    frame["time_us"] += 200_000
    frame["body"]["time"] += 200_000
    first = compare_run_records(records["baseline"], right)["first_observable_divergence"]
    assert first["alignment"] == "primary"  # type: ignore[index]
    assert {item["path"] for item in first["differences"]} == {"/body/time", "/time_us"}  # type: ignore[index]


def test_decoded_value_change_is_reported_separately(records: dict[str, Record]) -> None:
    right = copy.deepcopy(records["baseline"])
    signal = next(
        event
        for event in right["events"]  # type: ignore[union-attr]
        if event["kind"] == "decoded_signal"
        and event["body"]["signal"] == "eps.telemetry.battery_voltage_v"
    )
    signal["body"]["value"] = 7.75
    first = compare_run_records(records["baseline"], right)["first_observable_divergence"]
    assert first["right"]["kind"] == "decoded_signal"  # type: ignore[index]
    assert first["differences"][0]["path"] == "/body/value"  # type: ignore[index]


def test_input_difference_can_exist_without_runtime_divergence(
    records: dict[str, Record],
) -> None:
    right = copy.deepcopy(records["baseline"])
    right["inputs"]["setup"]["effective"]["nodes"]["eps"]["params"]["temperature_c"] = 99  # type: ignore[index]
    result = compare_run_records(records["baseline"], right)
    assert not result["identical"]
    assert result["first_observable_divergence"] is None
    assert any(
        item["path"].endswith("/temperature_c")
        for item in result["input_differences"]  # type: ignore[union-attr]
    )


def test_case_comparison_reports_loss_and_downstream_assertion(
    records: dict[str, Record],
) -> None:
    result = compare_run_records(records["baseline"], records["failure"])
    first = result["first_observable_divergence"]
    assert result["first_divergence"]["kind"] == "input"  # type: ignore[index]
    assert first is not None and first["right"]["kind"] == "scenario_step"  # type: ignore[index]
    changes: Any = result["changes"]
    assert any(
        change["change"] == "missing_on_right"
        and change["left"]["kind"] == "frame"
        and change["left"]["body"]["direction"] == "RX"
        and change["left"]["body"]["frame_count"] == 1
        for change in changes
    )
    assert any((change.get("right") or change.get("left"))["kind"] == "drop" for change in changes)
    assertion = next(
        change
        for change in changes
        if (change.get("right") or change.get("left"))["kind"] == "assertion"
        and (change.get("right") or change.get("left"))["body"]["name"] == "shutdown_deadline"
    )
    assert {item["path"] for item in assertion["differences"]} >= {"/body/actual", "/body/passed"}
    assert "does not infer causality" in result["causality_note"]  # type: ignore[operator]


def test_fixed_comparison_finds_early_command_then_changed_outcome(
    records: dict[str, Record],
) -> None:
    result = compare_run_records(records["failure"], records["fixed"])
    first = result["first_observable_divergence"]
    assert first["change"] == "added_on_right"  # type: ignore[index]
    assert first["right"]["time_us"] == 2_500_000  # type: ignore[index]
    assert first["right"]["body"]["annotation"] == "command obc.payload_power_off->payload"  # type: ignore[index]
    assert result["summary"]["assertion"] == 1  # type: ignore[index]
    assert any(
        item["path"].endswith("/stale_after")
        for item in result["input_differences"]  # type: ignore[union-attr]
    )


def test_cli_writes_records_and_comparison_outputs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    first = tmp_path / "first.json"
    second = tmp_path / "second.json"
    for path in (first, second):
        assert main(["run", "--example", "default", "--record", str(path), "--quiet"]) == 0
        capsys.readouterr()
    assert first.read_bytes() == second.read_bytes()
    assert main(["compare", str(first), str(second), "--quiet"]) == 0
    assert capsys.readouterr().out == ""

    html = tmp_path / "comparison.html"
    assert (
        main(["compare", "--case", CASE, "baseline", "failure", "--json", "--html", str(html)]) == 1
    )
    comparison = json.loads(capsys.readouterr().out)
    assert comparison["first_observable_divergence"]
    page = html.read_text(encoding="utf-8")
    assert "Pre-run input differences" in page
    assert "First observable runtime divergence" in page
    assert "not infer causality" in page
    assert 'href="#change-1"' in page and 'id="change-1"' in page
    embedded = page.split('<script type="application/json" id="comparison-data">', 1)[1].split(
        "</script>", 1
    )[0]
    assert json.loads(embedded) == comparison


def test_cli_rejects_unknown_variant_and_invalid_record(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["compare", "--case", CASE, "missing", "fixed", "--json"]) == 2
    assert "unknown variant" in json.loads(capsys.readouterr().out)["error"]["message"]
    invalid = tmp_path / "invalid.json"
    invalid.write_text("{}", encoding="utf-8")
    assert main(["compare", str(invalid), str(invalid), "--json"]) == 2
    assert "not a supported" in json.loads(capsys.readouterr().out)["error"]["message"]


def test_record_writer_is_canonical_and_atomic(records: dict[str, Record], tmp_path: Path) -> None:
    path = tmp_path / "nested" / "record.json"
    write_run_record(path, records["baseline"])
    assert path.read_text(encoding="utf-8").endswith("\n")
    assert load_run_record(path) == records["baseline"]
    assert not list(path.parent.glob("tmp*"))
