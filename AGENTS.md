# ardor

Python desktop UI library with the shadcn/ui look. State and diff run in Python; a JavaScript renderer draws the page in
pywebview (a browser with `--web`, a WebView on Android). Published on PyPI as `pyardor`, imported as `ardor`.

How it works inside and how to write a component: [CONTRIBUTING.md](CONTRIBUTING.md). Design:
[docs/design.md](docs/design.md).

## Environment

- Python 3.14 or newer, [uv](https://docs.astral.sh/uv/): `uv sync`.
- Node 22 and `npm ci`, for Biome and the files the front end is built from. Library users do not need Node.
- On Linux the native window is Qt WebEngine; [`.github/workflows/test.yml`](.github/workflows/test.yml) lists the system
  libraries it needs.

## Tasks

| Command              | Does                                                               |
| -------------------- | ------------------------------------------------------------------ |
| `uv run task fmt`    | formats Python, Markdown and `frontend/`, then builds `static/`    |
| `uv run task lint`   | ruff, rumdl, Biome, and `static/` up to date                       |
| `uv run task type`   | ty                                                                 |
| `uv run task code`   | tach, vulture, xenon                                               |
| `uv run task sec`    | bandit, pip-audit, semgrep                                         |
| `uv run task test`   | pytest, with no window                                             |
| `uv run task native` | the tests in the native window, which does not appear on screen    |
| `uv run task check`  | lint, type, code, sec and test                                     |

The site is built with `uv run --group docs task docs`.

## Rules

- `src/ardor/static/` is generated: edit `frontend/`, then run `uv run python tools/build.py` and commit both.
- A change to the interface runs `uv run task native` too. Without a display:
  `QT_QPA_PLATFORM=offscreen QT_OPENGL=software QTWEBENGINE_CHROMIUM_FLAGS=--disable-gpu`. `ARDOR_SHOW=1` shows the
  window.
- A failing check is fixed in the code. No suppression comments: the few that cannot go are listed in
  `tests/suppressions_allowed.txt` with the reason.
- Every public class and function has a docstring with a `python` example, and `tests/site/test_docstrings.py` runs it.
- Everything in the repository is in English.
- Work lands on `dev`; `master` gets it by pull request. A release is the next patch: version in `pyproject.toml`, entry
  in `CHANGELOG.md`, tag `vX.Y.Z` on `master` (publishes to PyPI) and a GitHub release with the same notes.
