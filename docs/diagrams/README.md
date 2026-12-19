# Diagrams as code

Every diagram in this repository is a short Python script that sits next to the
SVG it produces. The scripts use
[diagrams-as-code](https://github.com/bsommers/diagrams-as-code), a pure-Python
library (no Graphviz, no Cairo, no browser). Nothing is drawn by hand, so a
diagram can be regenerated when the code it describes changes.

```
docs/diagrams/
  render.sh            the one render command (shared by every stream)
  architecture/        system and architecture diagrams   (docs/architecture/)
  manual/              user-manual figures                (docs/manual/)
  <area>/              any other stream adds its own directory
```

Each `*.py` defines a `diagram()` function returning a `Diagram`; `render.sh`
writes `<name>.svg` beside it.

## Render

You need either a checkout of the library plus [uv](https://docs.astral.sh/uv/),
or the `diagrams_as_code` package installed in the Python you run.

```bash
git clone https://github.com/bsommers/diagrams-as-code
export DIAGRAMS_AS_CODE=$PWD/diagrams-as-code   # path to the checkout

docs/diagrams/render.sh                    # every diagram
docs/diagrams/render.sh architecture       # one directory
docs/diagrams/render.sh architecture/01_context.py   # one script
```

How the library is found, in order:

1. `$DIAGRAMS_AS_CODE`, a checkout, run as `uv run --project "$DIAGRAMS_AS_CODE" diagrams-as-code`.
2. An installed `diagrams_as_code` package (`python3 -m diagrams_as_code`).
3. A `diagrams-as-code` executable on `PATH`.

If none works the script prints how to set one up and exits with status 2.

| Option | Meaning |
|---|---|
| `--check` | Render into a scratch directory and fail (status 1) if a committed SVG differs. Use this in CI or before a commit. |
| `--lint` | Also run the library's linter, which reports lines through nodes, overlapping labels and text that does not fit. |
| `--formats svg,png` | Choose output formats (default `svg`). `png` and `pdf` are opt-in. |

## Add a diagram

1. Create `docs/diagrams/<area>/NN_name.py` with a `diagram()` function.
2. Use a fixed `theme=` (`paper` for the architecture set) and pin shapes with
   `.at(x, y)` or use `Diagram(layout="auto")`, so the output is deterministic.
3. Run `docs/diagrams/render.sh --lint <area>`, fix any findings, then
   `docs/diagrams/render.sh <area>`.
4. Commit the script and the SVG together. Reference the SVG from Markdown with a
   relative link.

Rules:

- Scripts must not contain absolute or home-directory paths.
- Every node and count in a diagram must exist in the prose and in the code it
  depicts. When the code changes, change the script and re-render in the same commit.
- Helper modules beside a script are fine; a file without a `diagram()`
  function is not rendered.
