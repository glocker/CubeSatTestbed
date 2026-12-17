from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

from cubesat_testbed.config import parse_testbed_config
from cubesat_testbed.layout_import import (
    ImportedLayout,
    LayoutImportError,
    import_icd_csv,
    import_kaitai,
    import_xtce,
    render_packet_toml,
)
from cubesat_testbed.main import main
from cubesat_testbed.protocol.telemetry_codec import TelemetryPacketCodec

TESTS = Path(__file__).resolve().parent
FIXTURES = TESTS / "layout_import"
LAYOUT_VECTORS = TESTS / "layout_vectors"


def _common_layouts() -> tuple[ImportedLayout, ImportedLayout, ImportedLayout]:
    return (
        import_kaitai(FIXTURES / "common.ksy", type_name="housekeeping"),
        import_icd_csv(FIXTURES / "common.csv"),
        import_xtce(FIXTURES / "common.xml", container_name="Housekeeping"),
    )


def _setup_with_packet(packet: str) -> str:
    return f"""
[transport]
type = "in-memory"

[nodes.obc]
mode = "simulated"
module_type = "obc_peer"
address = 1

[nodes.eps]
mode = "simulated"
module_type = "generic_eps"
address = 2

{packet}
"""


def test_kaitai_csv_and_xtce_import_the_same_fixed_layout() -> None:
    kaitai, csv_layout, xtce = _common_layouts()

    assert kaitai == csv_layout == xtce


def test_rendered_layout_is_an_ordinary_valid_packet_section() -> None:
    layout, _csv, _xtce = _common_layouts()
    packet = render_packet_toml(
        layout,
        node="eps",
        packet="housekeeping",
        source_port=10,
        destination_port=11,
        destination_node="obc",
    )

    setup = parse_testbed_config(_setup_with_packet(packet))
    definition = setup.nodes["eps"].telemetry_packets("eps")[0]

    assert definition.payload_length == 10
    assert [name for name, _signal, _layout in definition.fields] == [
        "voltage_mv",
        "temperature_c",
        "state",
        "reserved",
        "cell_mv",
    ]
    assert definition.fields[-1][2].count == 3


def test_cli_writes_the_generated_section_to_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = main(
        [
            "import-layout",
            "csv",
            str(FIXTURES / "common.csv"),
            "--node",
            "eps",
            "--packet",
            "housekeeping",
            "--source-port",
            "10",
            "--destination-port",
            "11",
            "--to",
            "obc",
        ]
    )

    assert exit_code == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert "[nodes.eps.packets.housekeeping]" in captured.out
    assert "[nodes.eps.packets.housekeeping.fields.cell_mv]" in captured.out
    assert "count = 3" in captured.out


def test_unsupported_kaitai_fields_are_all_reported(tmp_path: Path) -> None:
    source = tmp_path / "unsupported.ksy"
    source.write_text(
        """
meta:
  id: unsupported
types:
  packet:
    seq:
      - id: text
        type: str
        size: 4
      - id: choice
        type:
          switch-on: text
          cases: {A: u1}
""".lstrip(),
        encoding="utf-8",
    )

    with pytest.raises(LayoutImportError) as exc_info:
        import_kaitai(source, type_name="packet")

    assert [issue.field for issue in exc_info.value.issues] == ["text", "choice"]
    assert "unsupported type 'str'" in str(exc_info.value)
    assert "switch-on" in str(exc_info.value)


def test_qube_ksy_import_decodes_the_independent_qube_vector() -> None:
    layout = import_kaitai(LAYOUT_VECTORS / "qube.ksy", type_name="telemetry_payload")
    packet = render_packet_toml(
        layout,
        node="eps",
        packet="qube",
        source_port=10,
        destination_port=10,
        destination_node="obc",
    )
    setup = parse_testbed_config(_setup_with_packet(packet))
    definition = setup.nodes["eps"].telemetry_packets("eps")[0]
    codec = TelemetryPacketCodec.build(
        [(name, field_layout) for name, _signal, field_layout in definition.fields]
    )
    metadata = tomllib.loads(
        (LAYOUT_VECTORS / "qube_telemetry_payload.meta.toml").read_text(encoding="utf-8")
    )
    payload = bytes.fromhex((LAYOUT_VECTORS / metadata["capture"]).read_text(encoding="utf-8"))

    decoded = codec.decode(payload)

    assert decoded["beacon_rate"] == metadata["expected"]["beacon_rate"]
    assert decoded["status_flags_aocs_active"] == metadata["expected"]["aocs_active"]
    assert decoded["powerpath_a_iup_i"] == metadata["expected"]["powerpath_a_i"]
    assert decoded["temperature_panel_yneg"] == metadata["expected"]["temperature_panel"][3]
    assert decoded["frequency_radio"] == metadata["expected"]["frequency_radio"]


def test_published_xtce_ccsds_container_imports_as_fixed_bit_fields() -> None:
    layout = import_xtce(FIXTURES / "bogussat_ccsds.xml", container_name="CCSDSPacket")

    assert [
        (field.name, field.offset, field.bit_offset, field.bit_length) for field in layout.fields
    ] == [
        ("CCSDSVersion", 0, 0, 3),
        ("CCSDSType", 0, 3, 1),
        ("CCSDSSecH", 0, 4, 1),
        ("CCSDSAPID", 0, 5, 11),
        ("CCSDSGroupFlags", 2, 0, 2),
        ("CCSDSSourceSequenceCount", 2, 2, 14),
        ("CCSDSPacketLength", 4, None, None),
    ]
    assert layout.fields[-1].length == 2
    assert layout.fields[-1].units == "Octets"


def test_xtce_reports_each_unsupported_container_entry(tmp_path: Path) -> None:
    source = tmp_path / "unsupported.xml"
    source.write_text(
        """
<SpaceSystem>
  <TelemetryMetaData><ContainerSet><SequenceContainer name="Packet"><EntryList>
    <FixedValueEntry name="marker" binaryValue="ff" sizeInBits="8"/>
    <ContainerRefEntry containerRef="Nested"/>
  </EntryList></SequenceContainer></ContainerSet></TelemetryMetaData>
</SpaceSystem>
""".strip(),
        encoding="utf-8",
    )

    with pytest.raises(LayoutImportError) as exc_info:
        import_xtce(source, container_name="Packet")

    assert [issue.message for issue in exc_info.value.issues] == [
        "unsupported XTCE entry FixedValueEntry",
        "unsupported XTCE entry ContainerRefEntry",
    ]
