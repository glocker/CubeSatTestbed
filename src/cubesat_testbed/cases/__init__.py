"""Versioned, offline investigations made from ordinary setups, rules and scenarios."""

from __future__ import annotations

import shutil
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from cubesat_testbed.config import (
    InMemoryTransportConfig,
    NodeMode,
    TestbedConfig,
    load_testbed_config,
)
from cubesat_testbed.scenario import ScenarioRunResult

_ROOT = Path(__file__).resolve().parent
CASE_NAMES = ("stale-eps-housekeeping",)
VARIANTS = ("baseline", "failure", "fixed")
_Filename = Annotated[str, Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]*$")]
_Url = Annotated[str, Field(pattern=r"^https://[^\s]+$")]
EvidenceClass = Literal[
    "measured", "independently_verified", "public_source", "synthetic_model", "assumption"
]
EvidenceKind = Literal[
    "protocol_revision",
    "layout_source",
    "packet_bytes",
    "model_origin",
    "thresholds",
    "fault_timing",
    "other",
]
ClaimLevel = Literal[
    "integration_risk", "reproduced_published_incident", "independently_predicted_defect"
]
_REQUIRED_EVIDENCE_KINDS = {
    "protocol_revision",
    "layout_source",
    "packet_bytes",
    "model_origin",
    "thresholds",
    "fault_timing",
}


class _CaseModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class ExpectedSummary(_CaseModel):
    assertions: int = Field(gt=0)
    failed: list[str]
    drops: list[str]
    bus_faults: int = Field(ge=0)

    @classmethod
    def from_result(cls, result: ScenarioRunResult) -> Self:
        return cls(
            assertions=len(result.assertions),
            failed=[item.name for item in result.assertions if not item.passed],
            drops=[item.reason for item in result.dropped_packets],
            bus_faults=len(result.bus_faults),
        )


class EvidenceInput(_CaseModel):
    id: _Filename
    kind: EvidenceKind
    classification: EvidenceClass
    description: str = Field(min_length=1)
    artifact: _Filename | None = None
    source_url: _Url | None = None
    revision: str | None = Field(default=None, min_length=1)
    license: str = Field(min_length=1)

    @model_validator(mode="after")
    def _check_source(self) -> Self:
        if self.classification in {"independently_verified", "public_source", "measured"} and (
            self.source_url is None or self.revision is None
        ):
            raise ValueError(
                f"{self.id}: {self.classification} evidence requires source_url and revision"
            )
        if self.artifact is None and self.source_url is None:
            raise ValueError(f"evidence input {self.id!r} requires artifact or source_url")
        return self


class ProvenanceManifest(_CaseModel):
    claim_level: ClaimLevel
    claim: str = Field(min_length=1)
    limitations: str = Field(min_length=1)
    claim_source_url: _Url | None = None
    claim_source_revision: str | None = Field(default=None, min_length=1)
    inputs: list[EvidenceInput] = Field(min_length=1)

    @model_validator(mode="after")
    def _check_contract(self) -> Self:
        ids = [item.id for item in self.inputs]
        if len(ids) != len(set(ids)):
            raise ValueError("provenance input ids must be unique")
        missing = sorted(_REQUIRED_EVIDENCE_KINDS - {item.kind for item in self.inputs})
        if missing:
            raise ValueError(f"provenance is missing required evidence kinds: {', '.join(missing)}")
        has_claim_source = (
            self.claim_source_url is not None or self.claim_source_revision is not None
        )
        if self.claim_level == "integration_risk":
            if has_claim_source:
                raise ValueError("integration_risk must not cite an incident/defect claim source")
        elif self.claim_source_url is None or self.claim_source_revision is None:
            raise ValueError(
                f"{self.claim_level} requires claim_source_url and claim_source_revision"
            )
        return self

    @property
    def label(self) -> str:
        return {
            "integration_risk": "Integration risk",
            "reproduced_published_incident": "Reproduced published incident",
            "independently_predicted_defect": "Independently predicted defect",
        }[self.claim_level]

    def render_text(self) -> str:
        lines = [
            "PROVENANCE",
            f"Claim level: {self.claim_level} ({self.label})",
            f"Claim: {self.claim}",
            f"Limitations: {self.limitations}",
            "Material inputs:",
        ]
        for item in self.inputs:
            source = item.artifact or item.source_url
            revision = f" revision={item.revision}" if item.revision else ""
            lines.append(
                f"- {item.id}: kind={item.kind} class={item.classification} "
                f"source={source}{revision} license={item.license} — {item.description}"
            )
        return "\n".join(lines)


class Variant(_CaseModel):
    scenario: _Filename
    rules: _Filename | None = None
    report: _Filename
    expected: ExpectedSummary


class CaseManifest(_CaseModel):
    schema_version: int = Field(ge=1, le=1)
    summary: str = Field(min_length=1)
    sources: list[_Filename]
    provenance: ProvenanceManifest
    variants: dict[str, Variant]

    @model_validator(mode="after")
    def _check_variants(self) -> Self:
        if set(self.variants) != set(VARIANTS):
            raise ValueError("a case requires baseline, failure and fixed variants")
        reports: set[str] = set()
        for name, variant in self.variants.items():
            expected = variant.expected
            if (
                bool(expected.failed) != (name == "failure")
                or len(expected.failed) > expected.assertions
            ):
                raise ValueError(f"{name}: only the failure variant must have failing assertions")
            if not variant.report.endswith(".html") or variant.report in reports:
                raise ValueError(f"{name}: expected a distinct HTML report filename")
            reports.add(variant.report)
        return self

    def resources(self) -> set[str]:
        names = {"case.toml", "setup.toml", "README.md", "SOURCES.md", *self.sources}
        names.update(item.artifact for item in self.provenance.inputs if item.artifact is not None)
        for variant in self.variants.values():
            names.add(variant.scenario)
            if variant.rules is not None:
                names.add(variant.rules)
        return names


@dataclass(frozen=True, slots=True)
class CaseStudy:
    name: str
    directory: Path
    manifest: CaseManifest
    setup: TestbedConfig

    def describe(self) -> str:
        narrative = "\n\n".join(
            (self.directory / name).read_text(encoding="utf-8").strip()
            for name in ("README.md", "SOURCES.md")
        )
        return f"{self.manifest.provenance.render_text()}\n\n{narrative}"

    def copy_to(self, target: Path) -> None:
        # Never mix versions or overwrite an edited regression.
        target.mkdir(parents=True, exist_ok=False)
        for filename in sorted(self.manifest.resources()):
            shutil.copyfile(self.directory / filename, target / filename)


def get_case(name: str) -> CaseStudy:
    if name not in CASE_NAMES:
        raise ValueError(f"unknown case {name!r}; available cases: {', '.join(CASE_NAMES)}")
    directory = _ROOT / name
    with (directory / "case.toml").open("rb") as stream:
        manifest = CaseManifest.model_validate(tomllib.load(stream))
    for filename in sorted(manifest.resources()):
        resource = directory / filename
        if not resource.is_file() or resource.stat().st_size == 0:
            raise ValueError(f"case {name}: missing or empty resource {filename}")
    setup = load_testbed_config(directory / "setup.toml")
    if not isinstance(setup.transport, InMemoryTransportConfig) or any(
        node.mode != NodeMode.SIMULATED for node in setup.nodes.values()
    ):
        raise ValueError(
            f"case {name}: packaged cases require simulated nodes and in-memory transport"
        )
    return CaseStudy(name, directory, manifest, setup)
