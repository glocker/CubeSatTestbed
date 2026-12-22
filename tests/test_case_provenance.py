from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from cubesat_testbed import cases
from cubesat_testbed.cases import CASE_NAMES, ProvenanceManifest, get_case
from cubesat_testbed.main import main
from cubesat_testbed.report import load_run_record

CASE = "stale-eps-housekeeping"
REQUIRED = {
    "protocol_revision",
    "layout_source",
    "packet_bytes",
    "model_origin",
    "thresholds",
    "fault_timing",
}


def test_packaged_case_classifies_every_required_input() -> None:
    case = get_case(CASE)
    provenance = case.manifest.provenance
    assert provenance.claim_level == "integration_risk"
    assert {item.kind for item in provenance.inputs} >= REQUIRED
    assert {item.classification for item in provenance.inputs} == {
        "independently_verified",
        "synthetic_model",
        "assumption",
    }
    protocol = next(item for item in provenance.inputs if item.kind == "protocol_revision")
    assert protocol.source_url == "https://github.com/libcsp/libcsp/tree/v2.1"
    assert protocol.revision == "v2.1 commit 48f7fb0"
    assert protocol.license == "MIT"
    for item in provenance.inputs:
        assert item.license and item.description
        if item.artifact is not None:
            assert (case.directory / item.artifact).is_file()


def test_cli_json_record_and_html_render_the_same_manifest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["case", "show", CASE]) == 0
    shown = capsys.readouterr().out
    assert "Claim level: integration_risk" in shown
    assert "class=independently_verified" in shown
    assert "class=synthetic_model" in shown
    assert "class=assumption" in shown

    reports = tmp_path / "reports"
    records = tmp_path / "records"
    assert (
        main(
            [
                "case",
                "run",
                CASE,
                "--variant",
                "baseline",
                "--json",
                "--html-dir",
                str(reports),
                "--record-dir",
                str(records),
            ]
        )
        == 0
    )
    result = json.loads(capsys.readouterr().out)
    assert result["provenance"] == get_case(CASE).manifest.provenance.model_dump(mode="json")
    record = load_run_record(records / "baseline.run.json")
    recorded = record["inputs"]["case_provenance"]["effective"]
    assert recorded == result["provenance"]
    assert "case_manifest" in record["inputs"]["source_sha256"]

    html = (reports / "baseline.html").read_text(encoding="utf-8")
    assert 'id="provenance"' in html
    assert "Evidence provenance and claim boundary" in html
    assert "integration_risk" in html
    assert "v2.1 commit 48f7fb0" in html
    assert "housekeeping.csv" in html
    assert "does not prove a defect in a named spacecraft" in html
    for kind in REQUIRED:
        assert kind in html

    comparison = tmp_path / "comparison.html"
    assert (
        main(
            ["compare", "--case", CASE, "baseline", "failure", "--json", "--html", str(comparison)]
        )
        == 1
    )
    compared = json.loads(capsys.readouterr().out)
    assert compared["provenance"]["left"] == compared["provenance"]["right"] == result["provenance"]
    comparison_html = comparison.read_text(encoding="utf-8")
    assert "Evidence provenance and claim boundary" in comparison_html
    assert "Both records" in comparison_html and "integration_risk" in comparison_html


def test_claim_levels_enforce_their_evidence_boundary() -> None:
    original = get_case(CASE).manifest.provenance.model_dump(mode="python")

    integration = copy.deepcopy(original)
    integration["claim_source_url"] = "https://example.com/incident"
    integration["claim_source_revision"] = "report-v1"
    with pytest.raises(ValidationError, match="must not cite"):
        ProvenanceManifest.model_validate(integration)

    for level in ("reproduced_published_incident", "independently_predicted_defect"):
        stronger = copy.deepcopy(original)
        stronger["claim_level"] = level
        with pytest.raises(ValidationError, match="requires claim_source"):
            ProvenanceManifest.model_validate(stronger)
        stronger["claim_source_url"] = "https://example.com/primary-source"
        stronger["claim_source_revision"] = "revision-1"
        assert ProvenanceManifest.model_validate(stronger).claim_level == level


def test_required_kinds_ids_and_source_evidence_cannot_be_omitted() -> None:
    original = get_case(CASE).manifest.provenance.model_dump(mode="python")

    missing = copy.deepcopy(original)
    missing["inputs"] = [item for item in missing["inputs"] if item["kind"] != "fault_timing"]
    with pytest.raises(ValidationError, match="fault_timing"):
        ProvenanceManifest.model_validate(missing)

    duplicate = copy.deepcopy(original)
    duplicate["inputs"][1]["id"] = duplicate["inputs"][0]["id"]
    with pytest.raises(ValidationError, match="ids must be unique"):
        ProvenanceManifest.model_validate(duplicate)

    untraceable = copy.deepcopy(original)
    protocol = untraceable["inputs"][0]
    protocol["source_url"] = None
    protocol["revision"] = None
    with pytest.raises(ValidationError, match="requires source_url and revision"):
        ProvenanceManifest.model_validate(untraceable)

    unsupported_class = copy.deepcopy(original)
    unsupported_class["inputs"][0]["classification"] = "probably_true"
    with pytest.raises(ValidationError, match="classification"):
        ProvenanceManifest.model_validate(unsupported_class)


def test_case_discovery_fails_when_required_provenance_is_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    get_case(CASE).copy_to(tmp_path / CASE)
    monkeypatch.setattr(cases, "_ROOT", tmp_path)
    manifest = tmp_path / CASE / "case.toml"
    text = manifest.read_text(encoding="utf-8")
    manifest.write_text(text.replace('kind = "fault_timing"', 'kind = "other"'), encoding="utf-8")

    assert main(["case", "list"]) == 2
    assert "fault_timing" in capsys.readouterr().err


def test_every_packaged_case_has_a_complete_provenance_manifest() -> None:
    for name in CASE_NAMES:
        case = get_case(name)
        assert {item.kind for item in case.manifest.provenance.inputs} >= REQUIRED
        assert case.manifest.provenance.claim and case.manifest.provenance.limitations
