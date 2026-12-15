# Added: self-contained HTML reports

`run --html PATH` writes one offline HTML file, including when assertions fail or the run
aborts. It needs no server, network access, or installed testbed to open.

The report contains:

- assertion and request results linked to the frame that supplied their values;
- a decoded frame timeline interleaved with scenario steps, dropped packets, and bus faults;
- filters by direction, node, port, and text;
- plots of numeric signals over virtual time; and
- setup details plus any execution error.

It composes with `--json`, `--quiet`, and `--trace`, and deterministic runs produce
byte-identical report files.

CI generates passing and deliberately failing sample reports as the `sample-html-reports`
GitHub Actions artifact. The artifact is retained for 14 days and requires a signed-in GitHub
account to download; see [Sample HTML reports](../../sample-reports.md).
