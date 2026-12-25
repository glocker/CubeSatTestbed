# Demo recording

The GIF embedded in the top-level `README.md` is not hand-recorded. It is
rendered from a scripted session so it can be reproduced whenever the CLI's
output changes, instead of quietly drifting out of date the way a one-off
screen capture does.

- `demo.sh` — the content of the recording: the commands, the pacing, and the
  short prompt it prints instead of whoever's real shell prompt. Run it
  directly to iterate on the script without recording anything.
- `record.sh` — wraps `demo.sh` in `asciinema`, renders the resulting cast to
  `demo.gif` with `agg`, and installs both tools into `~/.local/bin` if they
  are missing. Neither needs root.

```sh
docs/demo/record.sh
cp docs/demo/demo.gif docs/images/demo.gif
```

`asciinema` needs a real TTY, so this cannot run from CI or a non-interactive
session. Size the terminal to roughly 100x30 first: `asciinema` 2.x takes the
frame size from the terminal it runs in (3.x is passed `--cols`/`--rows`).

## What the recording has to show

Four things are the point of the demo and should survive any edit:

- **The result comes first.** The installed wheel discovers and reproduces the
  packaged stale-EPS executable case before explaining generic framework features.
- **The synthetic boundary is explicit.** The recording calls this an integration-risk
  model, not a mission incident or real-spacecraft defect.
- **The wire evidence is visible.** `--trace` shows the attempted CFP2 `fc=1`
  fragment and the receiver's `frame_lost` report; assertions do not read hidden
  Python model state.
- **Failure, divergence and fixed regression are distinct.** The deliberate
  failure exits 1, comparison reports chronology without claiming automatic cause,
  and the copied fixed scenario exits 0 through the ordinary runtime.

## Record the 1.3.0 wheel on the virtual machine

Record the artifact that will be published, not the older package currently on PyPI and not a
moving Git branch. From a real terminal on the virtual machine:

```sh
cd ~/CubesatTestbed
rm -rf dist
uv build
ls -lh dist/cubesat_testbed-1.3.0-py3-none-any.whl
```

Run the scripted session once without recording so an installation or output problem does not
waste a cast:

```sh
INSTALL_SPEC="$PWD/dist/cubesat_testbed-1.3.0-py3-none-any.whl" docs/demo/demo.sh
```

The single failure variant and comparison are deliberately expected to exit 1; the script
continues to the fixed regression, which must exit 0. If the output is correct, size an
interactive terminal to roughly 100 columns by 30 rows and
record it:

```sh
INSTALL_SPEC="$PWD/dist/cubesat_testbed-1.3.0-py3-none-any.whl" docs/demo/record.sh
cp docs/demo/demo.gif docs/images/demo.gif
git diff --stat -- docs/images/demo.gif
git status --short
```

Preview `docs/images/demo.gif` before committing it. The recorded install command shows the local
wheel path because PyPI publication happens only after the release tag; viewers still use the
normal `pip install cubesat-testbed` command shown in the top-level README.
