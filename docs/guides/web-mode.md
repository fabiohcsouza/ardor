# Web mode

How to run the same app in a browser.

```bash
python app.py --web
python app.py --web --port 8000
```

```text
ardor: Counter at http://127.0.0.1:8000/#token=...
```

ardor serves the app on `127.0.0.1`, prints the address and opens the browser. The address carries a random token for
that run. With `--headless` the browser is not opened. From code, use `App(...).run(web=True)`.

The code of the app does not change.

```python
from ardor import App, Button, State, Text, save_file


class Report(State):
    saved: str = ""

    def export(self) -> None:
        save_file(Report.write, name="report.txt")

    def write(self, path: str) -> None:
        with open(path, "w", encoding="utf-8") as file:
            file.write("All good\n")
        self.saved = "Saved"


def view(s: Report):
    yield Button("Export", on_click=Report.export)
    yield Text(s.saved)


if __name__ == "__main__":
    App(Report(), view).run()
```

## What differs from the window

- `save_file` gives your handler a temporary path, and the browser downloads what you wrote there, up to 100 MB. Finish
  writing inside the handler.
- `open_file` and `pick_folder` do not work. `FileDrop` and `FileUpload` with `read=True` receive the files instead, up
  to 500 MB per run.
- There is no second window, no tray and no `export_page`.
- `notify` uses the notifications of the browser.

## Limits

Web mode is for the person who started the app. It serves one user per process, on this computer only, with no login.
It shows one tab at a time: opening another moves the screen there. A request body can be at most 1 MB.
