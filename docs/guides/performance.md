# Performance

How to keep an app responsive, and what it costs.

## What to do

- The view runs on every event, so it only reads. Move files, network and heavy sums to a handler, and from there to
  [background work](async-and-background-work.md).
- Give `key=` to the items of a list.
- Keep the same tuple when the rows did not change. A table that gets a new tuple compares it row by row.
- Use `List`, `Table`, `DataTable` or `DataGrid` for long lists. They draw only what is on screen.
- Add `debounce=` to an input whose handler is slow.
- Reuse a heavy part of the screen with `lazy(fn, *args)`. The part is built again only when the arguments change. They
  must be hashable.

```python
from ardor import App, Button, State, Text, lazy

NAMES = tuple(f"Host {n}" for n in range(500))


class Panel(State):
    count: int = 0

    def inc(self) -> None:
        self.count += 1


def hosts(names: tuple[str, ...]):
    for name in names:
        yield Text(name, key=name)


def view(s: Panel):
    yield Button(f"Clicked {s.count}", on_click=Panel.inc)
    yield lazy(hosts, NAMES)  # built once, not on every click


if __name__ == "__main__":
    App(Panel(), view).run()
```

## Measured

In the native window on Linux (pywebview 6.2 and Qt WebEngine), from the click to the change on screen, over 150 clicks:

| Scenario                        | p50   | p95      |
| ------------------------------- | ----- | -------- |
| A counter that changes one text | 3 ms  | 5 ms     |
| A dashboard that switches tabs  | 11 ms | 12-15 ms |

Python takes 0.6 ms to build and compare a tree of about 300 nodes, and 7 ms for about 3000.

An app with a virtual table of 500 rows used 571 MB with Qt WebEngine on Linux.
