# ardor

[![lint](https://img.shields.io/github/actions/workflow/status/fabiohcsouza/ardor/lint.yml?branch=master&label=lint)](https://github.com/fabiohcsouza/ardor/actions/workflows/lint.yml)
[![test](https://img.shields.io/github/actions/workflow/status/fabiohcsouza/ardor/test.yml?branch=master&label=test)](https://github.com/fabiohcsouza/ardor/actions/workflows/test.yml)
[![release](https://img.shields.io/github/v/release/fabiohcsouza/ardor)](https://github.com/fabiohcsouza/ardor/releases/latest)
[![PyPI](https://img.shields.io/pypi/v/pyardor)](https://pypi.org/project/pyardor/)
[![Python](https://img.shields.io/pypi/pyversions/pyardor)](https://pypi.org/project/pyardor/)
[![PyPI downloads](https://img.shields.io/pypi/dm/pyardor)](https://pypistats.org/packages/pyardor)
[![license](https://img.shields.io/github/license/fabiohcsouza/ardor)](https://github.com/fabiohcsouza/ardor/blob/master/LICENSE)

Desktop UI in Python with the shadcn look. The window is pywebview's, with no server and no port, and the same
app also opens in the browser with `--web`. You write the state and the view in Python and the lib does the rest:
events arrive as handlers, the screen changes by diff.

![Ardor component showcase in the dark theme: sidebar with all components, search and the Kanban page with preview and code](assets/images/showcase.png)

## Install

```bash
pip install pyardor
```

With uv: `uv add pyardor`. The import is `import ardor`. Needs Python 3.14+ (t-strings, PEP 750). The window is WebView2
on Windows, WKWebView on macOS and Qt WebEngine on Linux, where Qt is installed along (glibc 2.34 or newer on x86_64, 2.39 on ARM64).

The showcase shows each component with preview, variations and code. To open it without cloning the repository:

```bash
uvx --from pyardor demo
```

In the repository: `uv run demo` (`--web` opens in the browser).

## A first app

```python
from ardor import App, Button, Column, Row, State, Switch, Text, toast


class Counter(State):
    count: int = 0
    dark: bool = False

    def inc(self) -> None:
        self.count += 1  # inside a handler the state accepts assignment

    def reset(self) -> None:
        self.count = 0
        toast("Reset")  # effects are plain functions


def view(s: Counter):
    with Column(align="center", gap=4):
        yield Text(str(s.count), size="xl")
        with Row():
            yield Button("Reset", on_click=Counter.reset, variant="ghost")
            yield Button(icon="plus", on_click=Counter.inc, tooltip="Increase")
        yield Switch(Counter.dark, "Dark")  # bound to the field: reads and writes by itself


App(Counter(), view, title="Counter").run()  # --web opens in the browser
```

## Documentation

The full documentation is at <https://fabiohcsouza.github.io/ardor/>.

- [Guides](https://fabiohcsouza.github.io/ardor/guides/state-and-events/): state and events, layout, forms, pages, multiple
  windows, theming, custom HTML, CSS and JS, testing, web mode, Android, packaging, performance and
  [architecture](https://fabiohcsouza.github.io/ardor/guides/architecture/)
- [Components](https://fabiohcsouza.github.io/ardor/components/): one page for each of the 352 names, with a preview to
  click and its code
- [Reference](https://fabiohcsouza.github.io/ardor/reference/) and [Examples](https://fabiohcsouza.github.io/ardor/examples/)
- [Changelog](https://fabiohcsouza.github.io/ardor/changelog/)

## Skill for AI agents

[skills/ardor/](skills/ardor/SKILL.md) is an [Agent Skill](https://agentskills.io): it teaches an agent such as Claude Code to write ardor apps, with the model (state, view, handlers, effects), the component map and how to check an app without opening a window. The agent loads it by itself when a task mentions ardor or a desktop UI in Python.

Install it with [`skills`](https://github.com/vercel-labs/skills), which finds it in this repository and links it to the agents you pick (Claude Code, Codex, Cursor and others):

```bash
npx skills add fabiohcsouza/ardor        # this project
npx skills add fabiohcsouza/ardor -g     # your user: every project
```

`-a claude-code` picks the agent without asking. Without Node, copy the folder yourself: `skills/ardor/` goes to `~/.claude/skills/` (every project) or to `.claude/skills/` in one project. In the Claude app, zip the `ardor` folder and upload the zip where you manage skills.

The skill writes code for the library, so install it too (`pip install pyardor`) where that code will run.

## Development

```bash
uv sync && npm install
uv run python tools/build.py      # joins frontend/ into src/ardor/static/
uv run task fmt                   # formats Python, Markdown and frontend/, then builds
uv run task check                 # lint, types, boundaries, security and tests; what CI runs
uv run task native -s             # native window that does not appear on screen; ARDOR_SHOW=1 shows the windows
```

How the code is laid out and how to write a component: [`CONTRIBUTING.md`](CONTRIBUTING.md).

## Project status

On PyPI the package is called `pyardor` (`pip install pyardor`); the import is `ardor`. History by version in [`CHANGELOG.md`](CHANGELOG.md).

### Limits

- The window is Qt WebEngine on Linux, WebView2 on Windows and WKWebView on macOS.
- `Tray` and system notifications run on Linux (Qt) and Windows; on macOS `notify` shows a toast.
  Buttons of a notification show on Linux and Windows; Windows shows the first 5.
- On Windows the first notification adds the app's name and icon (not `.svg` or `.webp`) to the registry of the user, under
  `Software\Classes\AppUserModelId\ardor.<title>`. Windows shows no notification without it.
- On Android there is no file dialog, no tray and no second window, and `notify` shows a toast.
- `export_page` writes PNG, in native mode.
- `shapes_to_pdf` draws with Qt, so it needs native mode on Linux; `export_png` works everywhere.
- Web mode serves one user per process, on 127.0.0.1, with no login.
- `Input` sends every key to Python unless it gets `debounce=`; the virtual table has fixed-height rows.
- A `Whiteboard` image is capped at about 641 KB; files a `read=True` component receives in web mode stay on disk
  until the app closes, 500 MB at most per run.
- The `MarkdownEditor` live mode and the `BlockEditor` lose their undo when the text changes from Python; `Terminal` keeps Tab.

Open work is tracked in the [issues](https://github.com/fabiohcsouza/ardor/issues). Two plans are written down:
[web mode for many users](docs/rfc/0001-web-mode-for-many-users.md) and [Android and iOS](docs/rfc/0002-android-and-ios.md).

The long list of ideas for later (code editor, terminal, PDF view, form generators...)
is in appendix B of the [design](docs/design.md#appendix-b-full-catalog-map).

How to write a component: [`CONTRIBUTING.md`](src/ardor/showcase/CONTRIBUTING.md).

The showcase and the two example apps (`examples/admin/`, `examples/projects/`) are laid out as a reference for a
real project: `state.py`, `data.py`, `components/` for shared pieces and `pages/` with one page per file. See
[`examples/README.md`](examples/README.md).
