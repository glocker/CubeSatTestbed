"""Post-run evidence for the synthetic EPS investigation. Never drives the simulation."""

from __future__ import annotations

from cubesat_testbed.modules.obc_peer import ObcPeerRule, obc_peer_rules_from_config
from cubesat_testbed.protocol.telemetry_codec import TelemetryPacketCodec
from cubesat_testbed.report.recorder import EvidencePoint, RecordedFrame, RunRecorder
from cubesat_testbed.scenario import ScenarioRunResult


def _wire(frame: RecordedFrame) -> tuple[int | None, int | None, bytes]:
    record = frame.record
    return record.time, record.can_id, record.data


def _first_missing_rx(
    baseline: RunRecorder, run: RunRecorder, lost: RecordedFrame
) -> tuple[int, int] | None:
    """Check the single missing fragment in this case, not general event alignment."""
    before = [f for f in baseline.frames if f.record.direction == "RX"]
    after = [f for f in run.frames if f.record.direction == "RX"]
    for i, (expected, actual) in enumerate(zip(before, after, strict=False)):
        if _wire(expected) == _wire(actual):
            continue
        if (
            _wire(expected) == _wire(lost)
            and i + 1 < len(before)
            and _wire(before[i + 1]) == _wire(actual)
        ):
            return expected.frame_id, actual.frame_id
        break
    return None


def record_case_evidence(
    name: str,
    run: RunRecorder,
    result: ScenarioRunResult,
    baseline: RunRecorder | None,
    rules: dict[str, tuple[ObcPeerRule, ...]] | None,
) -> None:
    if name != "stale-eps-housekeeping":
        return
    assert run.setup is not None
    setup = run.setup
    checks = {item.result.name: item for item in run.assertions}
    required = {"observed_voltage", "decision_voltage", "shutdown_deadline"}
    if missing := required.difference(checks):
        raise ValueError(f"{name}: missing evidence checks: {', '.join(sorted(missing))}")
    observed = checks["observed_voltage"].result
    decision = checks["decision_voltage"]
    deadline = checks["shutdown_deadline"]
    eps, obc, payload = (setup.nodes[node].address for node in ("eps", "obc", "payload"))
    (packet,) = setup.nodes["eps"].telemetry_packets("eps")
    codec = TelemetryPacketCodec.build([(key, layout) for key, _, layout in packet.fields])
    # TX is what the EPS attempted to send. Only the assertion's RX frame tells
    # us which complete sample the OBC could actually use at the decision point.
    tx = [f for f in run.frames if f.record.direction == "TX"]
    for frame in tx:
        record = frame.record
        if (record.time, record.sender, record.destination) != (observed.evaluated_at, eps, obc):
            continue
        if record.payload is not None:
            values = codec.decode(record.payload)
            run.evidence["eps_tx"] = EvidencePoint(
                "EPS attempted packet",
                frame.frame_id,
                observed.evaluated_at,
                f"{values['battery_voltage_v']} V, undervoltage bit {values['undervoltage']} (TX, not reception)",
                {"voltage_v": values["battery_voltage_v"], "undervoltage": values["undervoltage"]},
            )

    for fault in result.bus_faults:
        if fault.type != "drop" or fault.rule != "lose_fragment":
            continue
        (lost,) = [f for f in tx if _wire(f) == (fault.time, fault.can_id, fault.data)]
        facts: dict[str, object] = {
            "can_id": f"0x{fault.can_id:08X}",
            "pc": lost.record.packet_count,
            "fc": lost.record.frame_count,
            "data": fault.data.hex(),
        }
        label = "Dropped CFP2 fragment"
        if baseline is not None:
            difference = _first_missing_rx(baseline, run, lost)
            if difference is not None:
                facts["baseline_rx_frame"], facts["next_rx_frame"] = difference
                label = "First RX difference from baseline: missing CFP2 fragment"
        detail = f"CAN {facts['can_id']}, pc={facts['pc']}, fc={facts['fc']}, data={facts['data']}"
        for drop in result.dropped_packets:
            if (drop.time, drop.sender, drop.destination) == (fault.time, eps, obc):
                facts["drop_reason"] = drop.reason
                detail += f"; OBC {drop.reason}: {drop.detail}"
                break
        run.evidence["lost_fragment"] = EvidencePoint(
            label, lost.frame_id, fault.time, detail, facts
        )

    if decision.evidence_frame is not None:
        sample = run.frames[decision.evidence_frame - 1]
        assert sample.record.time is not None
        age = decision.result.evaluated_at - sample.record.time
        active = (rules or {}).get("obc")
        if active is None:
            active = obc_peer_rules_from_config(setup.nodes["obc"].rules)
        (protect,) = active
        timeout = protect.stale_after
        policy = f"voltage threshold {protect.condition.threshold:g} V"
        policy += (
            ", no freshness timer"
            if timeout is None
            else f", stale_after={timeout / 1_000_000:g} s"
        )
        run.evidence["obc_sample"] = EvidencePoint(
            "Last complete OBC sample",
            sample.frame_id,
            sample.record.time,
            f"{decision.result.actual} V, {age / 1_000_000:g} s old at the "
            f"{decision.result.evaluated_at / 1_000_000:g} s checkpoint; {policy}",
            {
                "voltage_v": decision.result.actual,
                "checked_at_us": decision.result.evaluated_at,
                "age_us": age,
                "threshold_v": protect.condition.threshold,
                "stale_after_us": timeout,
            },
        )
    command = setup.nodes["obc"].commands["payload_power_off"]
    for frame in tx:
        record = frame.record
        if (record.source, record.destination, record.destination_port, record.payload) == (
            obc,
            payload,
            command.destination_port,
            command.payload_hex,
        ):
            assert record.time is not None
            before = (
                deadline.evidence_frame is not None and frame.frame_id < deadline.evidence_frame
            )
            order = "before" if before else "after"
            run.evidence["power_off"] = EvidencePoint(
                "OBC power-off command",
                frame.frame_id,
                record.time,
                f"sent {order} the deadline status was received"
                if deadline.evidence_frame
                else "no status received",
                {"before_status": before},
            )
            break
    if deadline.evidence_frame is not None:
        check = deadline.result
        run.evidence["shutdown_deadline"] = EvidencePoint(
            "Payload shutdown_deadline",
            deadline.evidence_frame,
            check.evaluated_at,
            f"expected {check.expected}, received {check.actual} ({'PASS' if check.passed else 'FAIL'})",
            {"expected": check.expected, "actual": check.actual, "passed": check.passed},
        )
