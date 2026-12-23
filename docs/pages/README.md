# GitHub Pages build

`build.sh` renders the committed Markdown with MkDocs, then regenerates every
published HTML report through the packaged CLI. Output goes to the ignored
`build/pages-site/` directory by default. Generated HTML is never edited or
committed.

```sh
uv sync --extra dev --locked
docs/pages/build.sh
```

The Pages workflow deploys exactly that directory. Permanent links are rooted at
`https://glocker.github.io/CubeSatTestbed/`.
