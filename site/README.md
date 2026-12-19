# DarkOS Pages site

Static site (plain HTML/CSS/minimal JS, no framework, no CDN). Works from `file://`.

## Preview

```bash
python3 site/build.py          # writes site/public/ (git-ignored)
python3 site/check_site.py     # relative links resolve, no private paths
xdg-open site/public/index.html
```

## How it stays in sync

`site/build.py` (stdlib only) reads the repository and regenerates everything:

- `site/src/*.html` page fragments and `site/templates/base.html` (nav, head, footer); `site/assets/` css/js.
- Facts on the home page (version, tenets, standards, capabilities) come from `src/darkos/__init__.py`, `docs/TENETS.md`, `standards/` and `docs/capabilities.json`.
- Markdown rendered to HTML: `docs/manual/**`, `docs/architecture/**`, and `docs/MAKE.md`, `HOW_TO_USE.md`, `STEERING.md`, `LANGUAGES.md`, `CI_RECEIPTS.md`, `CHANGELOG.md`, `TENETS.md`, `CAPABILITIES.md`, plus `ROADMAP.md`. Relative links between rendered files are rewritten; images are copied; other repo files link to the repository when `SITE_REPO_URL` is set, otherwise degrade to plain text.
- Gallery: every `docs/diagrams/**/*.svg` is copied (not redrawn), plus the logo and comic from `assets/`.
- Missing sources (for example a manual not written yet) show a "pending" placeholder; re-run the build.

The built-in markdown renderer covers headings, lists, tables, fences, quotes and images; raw HTML in markdown is reduced to text and images. It is not a full GFM engine.

## Configuration

| Variable | Meaning |
|---|---|
| `SITE_BASE_URL` | Public site URL, used only for canonical and og tags (empty by default) |
| `SITE_SCRUB_PREFIXES` | Extra machine-local path prefixes to scrub from rendered docs, separated by `:` (home paths are always scrubbed) |
| `SITE_REPO_URL` | Repository web URL for "view source" links (empty by default; the repo may be private) |
| `SITE_REPO_REF` | Branch for blob links (default `main`) |

## Deployment and CI

`.github/workflows/pages.yml` builds and deploys `site/public` with pinned action SHAs, workflow-level `contents: read` (Pages write only on the deploy job), on pushes to `main` and `workflow_dispatch` only. Hosted CI is otherwise intentionally off (local gate: `scripts/local_ci.sh`), so this is the only workflow. Pages must be enabled with source "GitHub Actions" in the repository settings.

`site/assets/screenshot-home.png` is captured with `google-chrome --headless=new --window-size=1280,1500 --screenshot=... file://.../site/public/index.html`.
