# Testing

How to check an app without opening a window.

## With the Tester

`Tester` mounts the app, sends events and lets you read the state and what is on screen. These two blocks are an app
and its test.

```python title="app.py"
from ardor import App, Button, Field, Input, State, Text, confirm, toast


class Todo(State):
    tasks: tuple[str, ...] = ()
    entry: Field = Field()

    def add(self) -> None:
        self.tasks += (self.entry.value,)
        self.entry = Field()
        toast("Added")

    def ask_clear(self) -> None:
        confirm("Delete all?", Todo.clear)

    def clear(self) -> None:
        self.tasks = ()


def view(s: Todo):
    yield Input(s.entry, key="entry")
    yield Button("Add", on_click=Todo.add)
    yield Button("Clear", on_click=Todo.ask_clear)
    for i, task in enumerate(s.tasks):
        yield Text(task, key=i)


if __name__ == "__main__":
    App(Todo(), view, keys={"ctrl+d": Todo.ask_clear}).run()
```

```python title="test_app.py"
from ardor import App
from ardor.testing import Tester

from app import Todo, view


def test_add_and_clear():
    t = Tester(App(Todo(), view, keys={"ctrl+d": Todo.ask_clear}))
    t.type("entry", "Bread")  # by key= or by text
    t.click("Add")
    assert t.state.tasks == ("Bread",)
    assert "Bread" in t.texts()
    assert t.toasts == ["Added"]
    t.press("Ctrl+D")
    t.answer("yes")  # the confirm dialog
    assert t.state.tasks == ()
    t.close()
```

The `Tester` also has:

| Call                                                | What it does                                              |
| --------------------------------------------------- | --------------------------------------------------------- |
| `change(target, value)`                             | sets the value of a control                               |
| `navigate(page)`, `page`                            | moves between pages and tells the current one             |
| `window(name)`, `windows`                           | looks at another open window                              |
| `notifications`, `click_notification()`             | what `notify` asked for, without showing it               |
| `tray.items`, `tray.pick(label)`                    | the menu of the tray icon                                 |
| `opened`, `urls`                                    | what `open_path` and `open_url` asked for                 |
| `settle()`                                          | waits for background tasks, up to 5 seconds               |

An error inside a handler does not raise in the test. It is logged and shows as a toast, so check the state.

## With a picture

```bash
python app.py --screenshot app.png --size 1280x800
python app.py --screenshot dark.png --theme dark
python app.py --smoke 3 --headless
```

`--smoke` prints what it found:

```text
{"mode": "native", "mounted_nodes": 4, "ok": true}
```

The first two save a picture and close. The last one opens the app out of sight, checks that the page mounted, prints
the result and closes. They work on Linux and Windows.

To photograph a state that needs clicks, use `capture`:

```py
from ardor.testing import capture

capture(App(Todo(), view), "one-task.png", before=lambda t: (t.type("entry", "Bread"), t.click("Add")))
```
