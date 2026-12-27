# Examples

Apps and short programs in the [`examples` folder](https://github.com/fabiohcsouza/ardor/tree/master/examples).

To run them, clone the repository:

```bash
git clone https://github.com/fabiohcsouza/ardor
cd ardor
uv sync
```

Run a single file with `uv run python examples/<name>.py` and a folder with `uv run python -m examples.<name>`. Each
one takes `--web`, `--dev` and `--screenshot FILE.png --size WxH`.

## Apps

| Example                     | What it is                                      |
| --------------------------- | ----------------------------------------------- |
| [Admin](admin.md)           | a store dashboard with five pages               |
| [Projects](projects.md)     | a project manager with a board and code review  |
| [Pocket](pocket.md)         | an expense tracker made for a phone             |
| [Dashboard](dashboard.md)   | a server monitor in one file                    |
| [Logs](logs.md)             | a log reader that follows a file                |

## Small programs

| File                | Shows                                                    |
| ------------------- | -------------------------------------------------------- |
| `counter.py`        | buttons, text, the theme toggle and a toast              |
| `todo.py`           | a bound input, item handlers, a filter and a question    |
| `background.py`     | `background` with progress, `async` and `every`          |
| `custom_html.py`    | t-strings, a `JsComponent` and app CSS                   |
| `charts.py`         | area, bar, line, pie, donut and radial charts            |
| `datatable.py`      | a `DataTable` with 5,000 rows                            |
| `embeds.py`         | a Mermaid diagram and a map                              |
| `windows.py`        | two frameless windows on one state                       |
| `gallery_inputs.py` | the input and data components                            |
| `gallery_layout.py` | the layout, content, overlay and chart components        |
| `panel.py`          | a dense panel in compact mode                            |

The smallest one, `counter.py`:

```python
--8<--
examples/counter.py
--8<--
```
