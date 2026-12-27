# First app

A task list, from an empty folder to a running and tested app.

## 1. Create the project

You need [uv](https://docs.astral.sh/uv/).

```bash
uv init --python 3.14 tasks
cd tasks
uv add pyardor
```

## 2. The state

Create `app.py`. The state is a class with typed fields. It says what the app remembers.

```py
from ardor import Field, State


class Todo(State):
    tasks: tuple[str, ...] = ()
    entry: Field = Field()  # the text of an input
```

A `State` is frozen: you cannot assign to it outside an event. Use immutable values, such as a tuple instead of a list.

## 3. The view

The view is a function that takes the state and `yield`s components. A `with` block opens a container.

```py
from ardor import Column, Input, Text


def view(s: Todo):
    with Column(gap=4, pad=6):
        yield Input(s.entry, key="entry")  # typing writes into s.entry
        for task in s.tasks:
            yield Text(task)
```

`key="entry"` names the input, so that a handler or a test can refer to it.

## 4. The event

A method of the state is a handler. Inside it you assign to the fields. When it returns, ardor runs the view again
and sends only what changed to the screen.

```python
from ardor import App, Button, Column, Field, Input, Row, State, Text


class Todo(State):
    tasks: tuple[str, ...] = ()
    entry: Field = Field()

    def add(self) -> None:
        title = self.entry.value.strip()
        if title:
            self.tasks += (title,)
            self.entry = Field()


def view(s: Todo):
    with Column(gap=4, pad=6):
        with Row(gap=2):
            yield Input(s.entry, key="entry", on_submit=Todo.add, grow=True)
            yield Button("Add", on_click=Todo.add, variant="primary")
        for task in s.tasks:
            yield Text(task)


if __name__ == "__main__":
    App(Todo(), view, title="Tasks").run()
```

`on_click=Todo.add` names the method on the class. `on_submit` runs when you press Enter in the input.

```bash
uv run python app.py
```

## 5. A second component

Give each task a checkbox and a delete button. A task becomes its own `State`, and a row becomes its own function.

Replace `app.py` with this:

```python title="app.py"
from ardor import App, Button, Checkbox, Column, Field, Input, Row, State, Text


class Task(State):
    title: str = ""
    done: bool = False

    def toggle(self) -> None:
        self.done = not self.done


class Todo(State):
    tasks: tuple[Task, ...] = ()
    entry: Field = Field()

    def add(self) -> None:
        title = self.entry.value.strip()
        if title:
            self.tasks += (Task(title),)
            self.entry = Field()

    def remove(self, task: Task) -> None:
        self.tasks = tuple(t for t in self.tasks if t is not task)


def task_row(task: Task):
    with Row(key=id(task), gap=3, align="center"):
        yield Checkbox(task.done, task.title, on_change=task.toggle, grow=True)
        yield Button(icon="trash-2", on_click=Todo.remove, value=task, variant="ghost", tooltip="Delete")


def view(s: Todo):
    with Column(gap=4, pad=6):
        with Row(gap=2):
            yield Input(s.entry, key="entry", on_submit=Todo.add, grow=True)
            yield Button("Add", on_click=Todo.add, variant="primary")
        for task in s.tasks:
            yield task_row(task)
        yield Text(f"{sum(not t.done for t in s.tasks)} left", muted=True)


if __name__ == "__main__":
    App(Todo(), view, title="Tasks").run()
```

- `on_change=task.toggle` is the method of that one task.
- `value=task` is what `Todo.remove` receives.
- `key=` tells the rows apart, so that a change redraws only what moved.

## 6. Run with auto reload

```bash
uv run python app.py --dev
```

With `--dev`, saving a `.py` file reloads the app in the same window. The state stays when the fields of your `State`
classes did not change. If the new code has an error, the app stays on the previous version and shows the error.

## 7. Test it

`Tester` runs the app without a window. Create `test_app.py`:

```python title="test_app.py"
from ardor import App
from ardor.testing import Tester

from app import Todo, view


def test_add_a_task():
    t = Tester(App(Todo(), view))
    t.type("entry", "Bread")  # by key= or by text
    t.click("Add")
    assert t.state.tasks[-1].title == "Bread"
    assert "1 left" in t.texts()
```

```bash
uv add --dev pytest
uv run pytest
```

## 8. Look at it without a window

This saves a picture of the app and closes it, without showing anything on screen (Linux and Windows):

```bash
uv run python app.py --screenshot app.png --size 600x400
```

## Next

- [State and events](../guides/state-and-events.md)
- [Layout](../guides/layout.md)
- [Testing](../guides/testing.md)
