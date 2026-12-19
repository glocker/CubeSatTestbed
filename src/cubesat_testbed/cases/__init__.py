"""Versioned, offline investigations made from ordinary setups, rules and scenarios."""

from __future__ import annotations

import shutil
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Self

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


class Variant(_CaseModel):
    scenario: _Filename
    rules: _Filename | None = None
    report: _Filename
    expected: ExpectedSummary


class CaseManifest(_CaseModel):
    schema_version: int = Field(ge=1, le=1)
    summary: str = Field(min_length=1)
    sources: list[_Filename]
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
        return "\n\n".join(
            (self.directory / name).read_text(encoding="utf-8").strip()
            for name in ("README.md", "SOURCES.md")
        )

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
