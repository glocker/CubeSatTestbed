# Sample HTML reports

The main CI workflow generates two real, self-contained reports from the packaged `default` example and uploads them as the `sample-html-reports` artifact:

| Report | Expected result |
| --- | --- |
| `pass.html` | `assert_3` expects `offline` and observes `offline`. Exit `0`. |
| `fail.html` | `assert_3` expects `online` but observes `offline`. Exit `1`; the report is still written. |

To download the latest reports, open the repository's [CI workflow](https://github.com/glocker/CubeSatTestbed/actions/workflows/ci.yml), select a successful run, and download `sample-html-reports` from its **Artifacts** section. GitHub requires a signed-in account to download workflow artifacts.

Open `fail.html`, find `assert_3` in the assertion results, and follow its frame link to the telemetry that supplied the actual value. The failing scenario waits four seconds so it checks the payload after shutdown takes effect.

## Generate locally

Run the same repository-owned generator that CI uses:

```sh
uv sync --extra dev --locked
docs/sample-reports/generate.sh
```

The reports are written to the ignored `build/sample-reports/` directory. An alternative output directory may be passed as the first argument:

```sh
docs/sample-reports/generate.sh /tmp/cubesat-reports
```

The deliberately failing input is committed as `docs/sample-reports/failing-scenario.yaml`; generated HTML is never checked in or hand-edited.

## Scope of this increment

This completes the CI-generation and downloadable-artifact part of backlog item 19. A public GitHub Pages site remains separate work: unlike workflow artifacts, it will let a reader open the reports without signing in or downloading a ZIP.
