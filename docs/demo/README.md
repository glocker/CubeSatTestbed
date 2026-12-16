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

Two things are the point of the demo and should survive any edit:

- **The wire trace.** The strongest claim this project makes is that an
  assertion only ever observes telemetry by decoding a frame that crossed the
  bus. `--trace` is what makes that visible, including the OBC's own
  low-battery command as bytes.
- **A deliberate failure with a non-zero exit code.** A demo where everything
  passes says nothing about whether the tool would catch a regression. The
  script breaks the injected battery level so the FDIR rule never trips, and
  the assertion fails with the observed value — which is exactly what CI sees.

## Record the 1.2.0 wheel on the virtual machine

Record the artifact that will be published, not the older package currently on PyPI and not a
moving Git branch. From a real terminal on the virtual machine:

```sh
cd ~/CubesatTestbed
rm -rf dist
uv build
ls -lh dist/cubesat_testbed-1.2.0-py3-none-any.whl
```

Run the scripted session once without recording so an installation or output problem does not
waste a cast:

```sh
INSTALL_SPEC="$PWD/dist/cubesat_testbed-1.2.0-py3-none-any.whl" docs/demo/demo.sh
```

The last scenario is deliberately expected to fail with exit code 1; that is part of the demo.
If the output is correct, size an interactive terminal to roughly 100 columns by 30 rows and
record it:

```sh
INSTALL_SPEC="$PWD/dist/cubesat_testbed-1.2.0-py3-none-any.whl" docs/demo/record.sh
cp docs/demo/demo.gif docs/images/demo.gif
git diff --stat -- docs/images/demo.gif
git status --short
```

Preview `docs/images/demo.gif` before committing it. The recorded install command shows the local
wheel path because PyPI publication happens only after the release tag; viewers still use the
normal `pip install cubesat-testbed` command shown in the top-level README.
