from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGES = "https://glocker.github.io/CubeSatTestbed/"


def _build(tmp_path: Path) -> Path:
    site = tmp_path / "site"
    subprocess.run(
        [str(ROOT / "docs/pages/build.sh"), str(site)],
        cwd=ROOT,
        check=True,
        timeout=60,
    )
    return site


def test_pages_build_publishes_docs_and_generated_evidence(tmp_path: Path) -> None:
    site = _build(tmp_path)
    expected = {
        "index.html",
        "case-studies/index.html",
        "evidence-provenance/index.html",
        "run-comparison/index.html",
        "product-guide/index.html",
        "architecture/index.html",
        "import-layouts/index.html",
        "write-your-module/index.html",
        "reports/index.html",
        "releases/1.3.0/index.html",
        "releases/1.3.0/walkthrough/index.html",
        "reports/sample/pass.html",
        "reports/sample/fail.html",
        "reports/stale-eps-housekeeping/baseline.html",
        "reports/stale-eps-housekeeping/failure.html",
        "reports/stale-eps-housekeeping/fixed.html",
        "reports/stale-eps-housekeeping/baseline-vs-failure.html",
        "reports/stale-eps-housekeeping/failure-vs-fixed.html",
        "reports/stale-eps-housekeeping/results.json",
        ".nojekyll",
    }
    assert all((site / path).is_file() for path in expected)

    landing = (site / "index.html").read_text(encoding="utf-8")
    assert "See the integration failure before installing the tool" in landing
    assert "pip install cubesat-testbed==1.3.0" in landing
    assert "1.3.0 walkthrough" in landing
    permanent = set(
        re.findall(r'href="(https://glocker\.github\.io/CubeSatTestbed/[^"#]+)', landing)
    )
    assert permanent
    for url in permanent:
        target = url.removeprefix(PAGES)
        assert (site / target).is_file(), url

    result = json.loads(
        (site / "reports/stale-eps-housekeeping/results.json").read_text(encoding="utf-8")
    )
    assert result["reproduced"]
    assert [result["runs"][name]["exit_code"] for name in ("baseline", "failure", "fixed")] == [
        0,
        1,
        0,
    ]


def test_public_failure_links_assertion_to_its_recorded_evidence_frame(tmp_path: Path) -> None:
    site = _build(tmp_path)
    failure = (site / "reports/stale-eps-housekeeping/failure.html").read_text(encoding="utf-8")
    assert "shutdown_deadline" in failure
    assert "frame_lost" in failure
    failed = failure.split("Failed assertions:", 1)[1].split("</div>", 1)[0]
    frame_links = re.findall(r'href="#(f\d+)"', failed)
    assert frame_links
    for frame_id in frame_links:
        assert f'id="{frame_id}"' in failure
    dropped = re.search(r'Dropped fragment: <a href="#(f\d+)"', failure)
    assert dropped is not None
    row = failure.split(f'id="{dropped.group(1)}"', 1)[1].split("</tr>", 1)[0]
    assert "cfp=more" in row and "fc=1" in row and "TX" in row

    sample_failure = (site / "reports/sample/fail.html").read_text(encoding="utf-8")
    assert "FAIL" in sample_failure and "assert_3" in sample_failure
    assert re.search(r'href="#f\d+"', sample_failure)


def test_pages_workflow_deploys_only_generated_static_output() -> None:
    workflow = (ROOT / ".github/workflows/pages.yml").read_text(encoding="utf-8")
    assert "docs/pages/build.sh" in workflow
    assert "actions/configure-pages@v5" in workflow
    assert "enablement: true" not in workflow
    assert "actions/upload-pages-artifact@v3" in workflow
    assert "path: build/pages-site" in workflow
    assert "actions/deploy-pages@v4" in workflow
    assert "pages: write" in workflow and "id-token: write" in workflow

    assert not list((ROOT / "docs").rglob("*.html"))
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert PAGES + "reports/stale-eps-housekeeping/failure.html" in readme
    assert "No install or GitHub sign-in is required" in readme
