from __future__ import annotations

import json
import struct
from pathlib import Path

import pytest

from cubesat_testbed import cases
from cubesat_testbed.cases import CASE_NAMES, VARIANTS, get_case
from cubesat_testbed.config import parse_obc_rules_file
from cubesat_testbed.layout_import import import_icd_csv, render_packet_toml
from cubesat_testbed.main import main
from cubesat_testbed.protocol.telemetry_codec import TelemetryPacketCodec

CASE = "stale-eps-housekeeping"


def test_case_discovery_and_copy(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["case", "list"]) == 0
    assert [line.split()[0] for line in capsys.readouterr().out.splitlines()] == list(CASE_NAMES)
    target = tmp_path / "editable"
    args = ["case", "show", CASE, "--copy-to", str(target)]
    assert main(args) == 0
    description = capsys.readouterr().out
    assert "Synthetic" in description and "Architecture" in description and "Sources" in description
    assert {path.name for path in target.iterdir()} == get_case(CASE).manifest.resources()
    assert (
        main(
            [
                "run",
                "--config",
                str(target / "setup.toml"),
                "--scenario",
                str(target / "lost-fragment.yaml"),
                "--rules",
                str(target / "fixed.toml"),
            ]
        )
        == 0
    )
    (target / "setup.toml").write_text("local edits", encoding="utf-8")
    assert main(args) == 2
    assert (target / "setup.toml").read_text(encoding="utf-8") == "local edits"


def test_all_packaged_cases_reproduce_their_contract(capsys: pytest.CaptureFixture[str]) -> None:
    root = Path(cases.__file__).parent
    assert {path.parent.name for path in root.glob("*/case.toml")} == set(CASE_NAMES)
    for name in CASE_NAMES:
        assert main(["case", "run", name]) == 0
        text = capsys.readouterr().out
        assert f"CASE {name}: REPRODUCED" in text
        assert text.count("SUMMARY scenario=") == 3


def test_case_reproduces_frame_loss_and_command_timing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = ["case", "run", CASE, "--json", "--trace", "--html-dir", str(tmp_path)]
    assert main(args) == 0
    first = capsys.readouterr()
    reports = {path.name: path.read_bytes() for path in tmp_path.glob("*.html")}
    assert set(reports) == {f"{name}.html" for name in VARIANTS}
    assert (
        b"shutdown_deadline" in reports["failure.html"] and b"frame_lost" in reports["failure.html"]
    )
    assert main(args) == 0
    assert capsys.readouterr() == first
    assert reports == {path.name: path.read_bytes() for path in tmp_path.glob("*.html")}
    result = json.loads(first.out)
    assert result["reproduced"] and result["exit_code"] == 0
    runs = result["runs"]
    assert [runs[name]["exit_code"] for name in VARIANTS] == [0, 1, 0]
    assert runs["baseline"]["bus_faults"] == []
    assert runs["failure"]["bus_faults"] == runs["fixed"]["bus_faults"]
    (fault,) = runs["failure"]["bus_faults"]
    assert (fault["time"], fault["match"], fault["destination_port"]) == (2_000_000, 2, 20)
    for name, voltage, power, command_time in (
        ("baseline", 5, "offline", 2_000_000),
        ("failure", 8, "online", 3_000_000),
        ("fixed", 8, "offline", 2_500_000),
    ):
        checks = {a["name"]: a for a in runs[name]["assertions"]["results"]}
        assert checks["observed_voltage"]["actual"] == voltage
        assert checks["shutdown_deadline"]["actual"] == power
        assert checks["shutdown_deadline"]["evaluated_at"] == 3_000_000
        trace = first.err.split(f"CASE {CASE} / {name}\n")[1].split("CASE ")[0]
        (command,) = [
            line for line in trace.splitlines() if " TX " in line and "command obc." in line
        ]
        assert f"t={command_time} TX" in command and "payload_power_off" in command


@pytest.mark.parametrize(("name", "code"), [("baseline", 0), ("failure", 1), ("fixed", 0)])
def test_single_variant_keeps_run_exit_code(
    name: str, code: int, capsys: pytest.CaptureFixture[str]
) -> None:
    args = ["case", "run", CASE, "--variant", name]
    assert main([*args, "--quiet"]) == code
    assert capsys.readouterr().out == ""
    assert main([*args, "--json"]) == code
    result = json.loads(capsys.readouterr().out)
    assert result["reproduced"] and result["exit_code"] == code
    assert list(result["runs"]) == [name]


def test_unknown_case_is_not_a_path(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["case", "run", f"../{CASE}", "--json"]) == 2
    assert "unknown case" in json.loads(capsys.readouterr().out)["error"]["message"]


@pytest.mark.parametrize(
    ("old", "new", "code"),
    [
        ("schema_version = 1", "schema_version = 2", 2),
        ("baseline.html", "../outside.html", 2),
        ("fixed.html", "baseline.html", 2),
        ("baseline.yaml", "missing.yaml", 2),
        ("[variants.fixed]", "[variants.unknown]", 2),
        ("shutdown_deadline", "unrelated_failure", 1),
        ("frame_lost", "timeout", 1),
    ],
)
def test_invalid_resources_and_unexpected_failures_do_not_pass(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    old: str,
    new: str,
    code: int,
) -> None:
    get_case(CASE).copy_to(tmp_path / CASE)
    monkeypatch.setattr(cases, "_ROOT", tmp_path)
    manifest = tmp_path / CASE / "case.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")
    assert main(["case", "run", CASE, "--json"]) == code
    result = json.loads(capsys.readouterr().out)
    if code == 1:
        assert not result["reproduced"] and not result["runs"]["failure"]["matches_expected"]
    else:
        assert result["error"]["kind"] == "execution_error"


def test_case_packet_matches_its_icd_and_independent_bytes() -> None:
    case = get_case(CASE)
    section = render_packet_toml(
        import_icd_csv(case.directory / "housekeeping.csv"),
        node="eps",
        packet="housekeeping",
        source_port=20,
        destination_port=20,
        destination_node="obc",
    )
    assert (case.directory / "setup.toml").read_text(encoding="utf-8").endswith(section)
    (packet,) = case.setup.nodes["eps"].telemetry_packets("eps")
    codec = TelemetryPacketCodec.build([(name, layout) for name, _, layout in packet.fields])
    assert codec.decode(struct.pack(">4f", 5, 1, 2.25, 2.75)) == {
        "battery_voltage_v": 5.0,
        "load_power_w": 1.0,
        "cell_voltages_v": (2.25, 2.75),
    }


def test_fixed_policy_changes_only_the_timeout() -> None:
    case = get_case(CASE)
    rules = (case.directory / "fixed.toml").read_text(encoding="utf-8")
    fixed = parse_obc_rules_file(rules)["obc"]["protect"]
    assert fixed == case.setup.nodes["obc"].rules["protect"].model_copy(
        update={"stale_after": 1_500_000}
    )
    with pytest.raises(ValueError, match="stale_after"):
        parse_obc_rules_file(rules.replace("1500ms", "0s"))
