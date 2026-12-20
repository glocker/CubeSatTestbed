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

    def cli(*args: str) -> str:
        return subprocess.run(
            [executable, "case", *args],
            cwd=directory,
            env=env,
            check=True,
            stdout=subprocess.PIPE,
            text=True,
            timeout=30,
        ).stdout

    names = [line.split()[0] for line in cli("list").splitlines()]
    assert "stale-eps-housekeeping" in names
    for name in names:
        assert cli("show", name, "--copy-to", name).strip()
        reports = directory / name / "reports"
        args = ("run", name, "--json", "--html-dir", str(reports))
        first = cli(*args)
        html = {path.name: path.read_bytes() for path in reports.glob("*.html")}
        assert cli(*args) == first
        assert html == {path.name: path.read_bytes() for path in reports.glob("*.html")}
        result = json.loads(first)
        assert result["reproduced"], result
        assert {key: run["exit_code"] for key, run in result["runs"].items()} == {
            "baseline": 0,
            "failure": 1,
            "fixed": 0,
        }
        assert len(html) == 3
        if name == "stale-eps-housekeeping":
            failure = result["runs"]["failure"]["evidence"]
            fixed = result["runs"]["fixed"]["evidence"]
            assert failure["lost_fragment"] == fixed["lost_fragment"]
            assert failure["lost_fragment"]["facts"]["baseline_rx_frame"]
            assert failure["power_off"]["time"] == 3_000_000
            assert fixed["power_off"]["time"] == 2_500_000
        print(f"{name}: wheel reproduced baseline, failure and fixed")


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        check_wheel(Path(temp))
