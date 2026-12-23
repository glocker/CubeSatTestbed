"""Stable run records and deterministic comparison of recorded observations."""

from __future__ import annotations

import hashlib
import json
import math
import os
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, is_dataclass
from difflib import SequenceMatcher
from enum import Enum
from importlib import metadata
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import TYPE_CHECKING, Any, cast

from pydantic import BaseModel

from cubesat_testbed.report.recorder import RecordedEvent, RunRecorder

if TYPE_CHECKING:
    from cubesat_testbed.scenario import ScenarioRunResult

_SCHEMA = "cubesat-testbed.run-record"
_SCHEMA_VERSION = 1
_CAUSALITY_NOTE = (
    "This comparison establishes input differences, chronology and explicit recorder provenance; "
    "it does not infer causality or root cause."
)


def _normalize(value: object) -> Any:
    if isinstance(value, BaseModel):
        return _normalize(value.model_dump(mode="python", by_alias=True, exclude_none=False))
    if is_dataclass(value) and not isinstance(value, type):
        return _normalize(asdict(value))
    if isinstance(value, Enum):
        return _normalize(value.value)
    if isinstance(value, bytes):
        return value.hex()
    if isinstance(value, Mapping):
        return {
            str(key): _normalize(item)
            for key, item in sorted(value.items(), key=lambda x: str(x[0]))
        }
    if isinstance(value, (list, tuple)):
        return [_normalize(item) for item in value]
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("run records do not support NaN or infinity")
        return 0.0 if value == 0.0 else value
    if value is None or isinstance(value, (str, int, bool)):
        return value
    raise TypeError(f"cannot put {type(value).__name__} in a run record")


def _canonical(value: object) -> str:
    return json.dumps(
        _normalize(value),
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def _sha256(value: object) -> str:
    return "sha256:" + hashlib.sha256(_canonical(value).encode()).hexdigest()


def _version() -> str:
    try:
        return metadata.version("cubesat-testbed")
    except metadata.PackageNotFoundError:  # pragma: no cover - editable source without metadata
        return "unknown"


def source_hash(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def build_run_record(
    recorder: RunRecorder,
    result: ScenarioRunResult,
    *,
    exit_code: int,
    effective_rules: object = None,
    source_hashes: Mapping[str, str] | None = None,
) -> dict[str, object]:
    """Build schema-v1 data from the existing passive recorder."""
    if recorder.setup is None or recorder.scenario is None:
        raise ValueError("run recorder has no setup/scenario")
    setup = _normalize(recorder.setup)
    scenario = _normalize(recorder.scenario)
    rules = _normalize(effective_rules)
    provenance = _normalize(recorder.case_provenance)
    events = [_event_payload(event) for event in recorder.events]
    inputs = {
        "setup": {"effective_sha256": _sha256(setup), "effective": setup},
        "scenario": {"effective_sha256": _sha256(scenario), "effective": scenario},
        "rules": {"effective_sha256": _sha256(rules), "effective": rules},
        "case_provenance": {
            "effective_sha256": _sha256(provenance),
            "effective": provenance,
        },
        "source_sha256": dict(sorted((source_hashes or {}).items())),
    }
    failed = sum(not item.passed for item in result.assertions)
    return {
        "schema": {"name": _SCHEMA, "version": _SCHEMA_VERSION},
        "producer": {"name": "cubesat-testbed", "version": _version()},
        "inputs": inputs,
        "run": {
            "scenario_name": result.scenario_name,
            "started_at_us": result.started_at,
            "finished_at_us": result.finished_at,
            "passed": result.passed,
            "exit_code": exit_code,
            "bus_fault_seed": result.bus_fault_seed,
        },
        "events": events,
        "summary": {
            "assertions": {
                "total": len(result.assertions),
                "passed": len(result.assertions) - failed,
                "failed": failed,
            },
            "drops": len(result.dropped_packets),
            "bus_faults": len(result.bus_faults),
        },
    }


def _event_payload(event: RecordedEvent) -> dict[str, object]:
    return {
        "id": f"e{event.sequence:08d}",
        "sequence": event.sequence,
        "time_us": event.time,
        "kind": event.kind,
        "identity": _normalize(event.identity),
        "body": _normalize(event.body),
        "relations": _normalize(event.relations),
    }


def write_run_record(path: Path, record: Mapping[str, object]) -> None:
    """Write canonical, deterministic JSON atomically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = (
        json.dumps(
            _normalize(record), ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2
        )
        + "\n"
    )
    with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(text)
    os.replace(temporary, path)


def load_run_record(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read run record {path}: {exc}") from exc
    if not isinstance(value, dict) or value.get("schema") != {"name": _SCHEMA, "version": 1}:
        raise ValueError(f"{path} is not a supported {_SCHEMA} version 1 record")
    if not isinstance(value.get("events"), list) or not isinstance(value.get("inputs"), dict):
        raise ValueError(f"{path} has an incomplete run-record structure")  # noqa: TRY004
    return value


@dataclass(frozen=True, slots=True)
class _Pair:
    left: int | None
    right: int | None
    confidence: str


def compare_run_records(left: Mapping[str, Any], right: Mapping[str, Any]) -> dict[str, object]:
    """Compare inputs and align observations without claiming causality."""
    input_differences = _differences(left["inputs"], right["inputs"], path="/inputs")
    left_events = left["events"]
    right_events = right["events"]
    pairs = _align(left_events, right_events)
    changes: list[dict[str, object]] = []
    for pair in pairs:
        change = _pair_change(pair, left_events, right_events)
        if change is not None:
            changes.append(change)
    first = changes[0] if changes else None
    first_divergence: dict[str, object] | None
    if input_differences:
        first_divergence = {"kind": "input", "difference": input_differences[0]}
    elif first is not None:
        first_divergence = {"kind": "runtime", "difference": first}
    else:
        first_divergence = None
    identical = not input_differences and not changes
    return {
        "schema": {"name": "cubesat-testbed.run-comparison", "version": 1},
        "identical": identical,
        "causality_note": _CAUSALITY_NOTE,
        "left": _record_label(left),
        "right": _record_label(right),
        "provenance": {
            "left": left["inputs"].get("case_provenance", {}).get("effective"),
            "right": right["inputs"].get("case_provenance", {}).get("effective"),
        },
        "input_differences": input_differences,
        "first_divergence": first_divergence,
        "first_observable_divergence": first,
        "changes": changes,
        "summary": _change_summary(changes),
    }


def _record_label(record: Mapping[str, Any]) -> dict[str, object]:
    run = record.get("run", {})
    return {
        "scenario": run.get("scenario_name"),
        "passed": run.get("passed"),
        "finished_at_us": run.get("finished_at_us"),
        "event_count": len(record.get("events", [])),
    }


def _comparison_event(event: Mapping[str, Any]) -> dict[str, object]:
    body = dict(event["body"])
    body.pop("frame_id", None)
    body.pop("evidence_frame", None)
    return {
        "time_us": event["time_us"],
        "kind": event["kind"],
        "identity": event["identity"],
        "body": body,
    }


def _fingerprint(event: Mapping[str, Any]) -> str:
    return _canonical(_comparison_event(event))


def _primary(event: Mapping[str, Any]) -> str:
    return _canonical({"kind": event["kind"], "identity": event["identity"]})


def _shape(event: Mapping[str, Any]) -> str:
    """Semantic slot excluding bytes, values, local ids and time."""
    kind = event["kind"]
    body = event["body"]
    if kind == "frame":
        keys = (
            "direction",
            "kind",
            "link",
            "can_id",
            "cfp",
            "packet_count",
            "frame_count",
            "remaining",
            "identification",
            "source",
            "sender",
            "destination",
            "destination_port",
            "source_port",
        )
        identity = {key: body.get(key) for key in keys}
    elif kind == "decoded_signal":
        identity = {"signal": body.get("signal")}
    elif kind == "assertion":
        identity = {"name": body.get("name"), "signal": body.get("signal")}
    elif kind == "scenario_step":
        identity = {"action": body.get("action"), "name": body.get("name")}
    else:
        identity = event["identity"]
    return _canonical({"kind": kind, "identity": identity})


def _fallback(event: Mapping[str, Any]) -> str:
    return _shape(event)


def _align(left: Sequence[Mapping[str, Any]], right: Sequence[Mapping[str, Any]]) -> list[_Pair]:
    matcher = SequenceMatcher(
        None,
        [_fingerprint(event) for event in left],
        [_fingerprint(event) for event in right],
        autojunk=False,
    )
    pairs: list[_Pair] = []
    left_at = right_at = 0
    for block in matcher.get_matching_blocks():
        pairs.extend(
            _align_gap(left[left_at : block.a], right[right_at : block.b], left_at, right_at)
        )
        pairs.extend(
            _Pair(block.a + offset, block.b + offset, "exact") for offset in range(block.size)
        )
        left_at = block.a + block.size
        right_at = block.b + block.size
    return pairs


def _align_gap(
    left: Sequence[Mapping[str, Any]],
    right: Sequence[Mapping[str, Any]],
    left_offset: int,
    right_offset: int,
) -> list[_Pair]:
    rows, cols = len(left), len(right)
    cost = [[0] * (cols + 1) for _ in range(rows + 1)]
    action: list[list[str]] = [[""] * (cols + 1) for _ in range(rows + 1)]
    for i in range(1, rows + 1):
        cost[i][0], action[i][0] = i * 2, "delete"
    for j in range(1, cols + 1):
        cost[0][j], action[0][j] = j * 2, "insert"
    for i in range(1, rows + 1):
        for j in range(1, cols + 1):
            same_shape = _shape(left[i - 1]) == _shape(right[j - 1])
            if same_shape and _primary(left[i - 1]) == _primary(right[j - 1]):
                substitution, label, priority = 1, "primary", 0
            elif same_shape and _fallback(left[i - 1]) == _fallback(right[j - 1]):
                substitution, label, priority = 2, "fallback", 1
            else:
                substitution, label, priority = 5, "incompatible", 4
            options = [
                (cost[i - 1][j - 1] + substitution, priority, label),
                (cost[i - 1][j] + 2, 2, "delete"),
                (cost[i][j - 1] + 2, 3, "insert"),
            ]
            chosen = min(options)
            cost[i][j], action[i][j] = chosen[0], chosen[2]
    reversed_pairs: list[_Pair] = []
    i, j = rows, cols
    while i or j:
        choice = action[i][j]
        if choice in {"primary", "fallback"}:
            i -= 1
            j -= 1
            reversed_pairs.append(_Pair(left_offset + i, right_offset + j, choice))
        elif choice == "delete":
            i -= 1
            reversed_pairs.append(_Pair(left_offset + i, None, "unpaired"))
        else:
            j -= 1
            reversed_pairs.append(_Pair(None, right_offset + j, "unpaired"))
    return list(reversed(reversed_pairs))


def _pair_change(
    pair: _Pair, left: Sequence[Mapping[str, Any]], right: Sequence[Mapping[str, Any]]
) -> dict[str, object] | None:
    if pair.left is None:
        event = right[pair.right]  # type: ignore[index]
        return {
            "change": "added_on_right",
            "left": None,
            "right": event,
            "alignment": pair.confidence,
        }
    if pair.right is None:
        event = left[pair.left]
        return {
            "change": "missing_on_right",
            "left": event,
            "right": None,
            "alignment": pair.confidence,
        }
    left_event, right_event = left[pair.left], right[pair.right]
    differences = _differences(
        _comparison_event(left_event), _comparison_event(right_event), path=""
    )
    if not differences:
        return None
    return {
        "change": "modified",
        "left": left_event,
        "right": right_event,
        "alignment": pair.confidence,
        "differences": differences,
    }


def _differences(left: object, right: object, *, path: str) -> list[dict[str, object]]:
    if type(left) is not type(right):
        return [{"path": path or "/", "change": "type_changed", "left": left, "right": right}]
    if isinstance(left, dict):
        left_dict = cast("dict[str, object]", left)
        right_dict = cast("dict[str, object]", right)
        result: list[dict[str, object]] = []
        for key in sorted(set(left_dict) | set(right_dict)):
            child = f"{path}/{str(key).replace('~', '~0').replace('/', '~1')}"
            if key not in left_dict:
                result.append(
                    {"path": child, "change": "added", "left": None, "right": right_dict[key]}
                )
            elif key not in right_dict:
                result.append(
                    {"path": child, "change": "removed", "left": left_dict[key], "right": None}
                )
            else:
                result.extend(_differences(left_dict[key], right_dict[key], path=child))
        return result
    if isinstance(left, list):
        left_list = cast("list[object]", left)
        right_list = cast("list[object]", right)
        result = []
        for index in range(max(len(left_list), len(right_list))):
            child = f"{path}/{index}"
            if index >= len(left_list):
                result.append(
                    {"path": child, "change": "added", "left": None, "right": right_list[index]}
                )
            elif index >= len(right_list):
                result.append(
                    {"path": child, "change": "removed", "left": left_list[index], "right": None}
                )
            else:
                result.extend(_differences(left_list[index], right_list[index], path=child))
        return result
    return (
        []
        if left == right
        else [{"path": path or "/", "change": "changed", "left": left, "right": right}]
    )


def _change_summary(changes: Sequence[Mapping[str, object]]) -> dict[str, int]:
    summary: dict[str, int] = {}
    for change in changes:
        event = change.get("right") or change.get("left")
        kind = event.get("kind", "unknown") if isinstance(event, dict) else "unknown"
        summary[kind] = summary.get(kind, 0) + 1
    return dict(sorted(summary.items()))


__all__ = [
    "build_run_record",
    "compare_run_records",
    "load_run_record",
    "source_hash",
    "write_run_record",
]
