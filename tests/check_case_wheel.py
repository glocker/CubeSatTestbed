"""Run with the built wheel as the only direct dependency, not the project environment."""

import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def check_wheel(directory: Path) -> None:
    executable = Path(sys.executable).with_name("cubesat-testbed")
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)

    def command(*args: str) -> str:
        return subprocess.run(
            [executable, *args],
            cwd=directory,
            env=env,
            check=True,
            stdout=subprocess.PIPE,
            text=True,
            timeout=30,
        ).stdout

    def cli(*args: str) -> str:
        return command("case", *args)

    command("run", "--example", "default", "--quiet")
    names = [line.split()[0] for line in cli("list").splitlines()]
    assert "stale-eps-housekeeping" in names
    for name in names:
        assert cli("show", name, "--copy-to", name).strip()
        reports = directory / name / "reports"
        records = directory / name / "records"
        args = ("run", name, "--json", "--html-dir", str(reports), "--record-dir", str(records))
        first = cli(*args)
        html = {path.name: path.read_bytes() for path in reports.glob("*.html")}
        assert cli(*args) == first
        assert html == {path.name: path.read_bytes() for path in reports.glob("*.html")}
        result = json.loads(first)
        assert result["reproduced"], result
        provenance = result["provenance"]
        assert provenance["claim_level"] == "integration_risk"
        assert {item["kind"] for item in provenance["inputs"]} >= {
            "protocol_revision",
            "layout_source",
            "packet_bytes",
            "model_origin",
            "thresholds",
            "fault_timing",
        }
        assert {key: run["exit_code"] for key, run in result["runs"].items()} == {
            "baseline": 0,
            "failure": 1,
            "fixed": 0,
        }
        assert len(html) == (5 if name == "stale-eps-housekeeping" else 3)
        if name == "stale-eps-housekeeping":
            copied = directory / name
            imported = copied / "imported-housekeeping.toml"
            command(
                "import-layout",
                "csv",
                str(copied / "housekeeping.csv"),
                "--node",
                "eps",
                "--packet",
                "housekeeping",
                "--source-port",
                "20",
                "--destination-port",
                "20",
                "--to",
                "obc",
                "--output",
                str(imported),
            )
            packet_section = imported.read_text(encoding="utf-8")
            assert packet_section.startswith("[nodes.eps.packets.housekeeping]")
            assert (copied / "setup.toml").read_text(encoding="utf-8").endswith(packet_section)

            failure = result["runs"]["failure"]["evidence"]
            fixed = result["runs"]["fixed"]["evidence"]
            assert failure["lost_fragment"] == fixed["lost_fragment"]
            assert failure["lost_fragment"]["facts"]["baseline_rx_frame"]
            assert failure["power_off"]["time"] == 3_000_000
            assert fixed["power_off"]["time"] == 2_500_000
            assert b"Evidence provenance and claim boundary" in html["baseline.html"]
            assert b"integration_risk" in html["failure.html"]
            assert b"First observable runtime divergence" in html["baseline-vs-failure.html"]
            assert b"not infer causality" in html["failure-vs-fixed.html"]
            compared = subprocess.run(
                [
                    executable,
                    "compare",
                    str(records / "baseline.run.json"),
                    str(records / "failure.run.json"),
                    "--json",
                ],
                cwd=directory,
                env=env,
                check=False,
                stdout=subprocess.PIPE,
                text=True,
                timeout=30,
            )
            assert compared.returncode == 1
            comparison = json.loads(compared.stdout)
            assert comparison["first_observable_divergence"]
            assert comparison["summary"]["assertion"] >= 1
        print(f"{name}: wheel reproduced baseline, failure and fixed")


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        check_wheel(Path(temp))
