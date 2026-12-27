---
title: ardor
description: Build desktop and browser interfaces in Python with shadcn/ui styling.
template: home.html
home:
  name: ardor
  buttons:
    - { label: Get started, href: start/install/ }
    - { label: API reference, href: reference/ }
    - { label: Components, href: components/ }
    - { label: GitHub, href: "https://github.com/fabiohcsouza/ardor" }
  picture:
    light: components/previews/pictures/board.kanban_basic-light.png
    dark: components/previews/pictures/board.kanban_basic-dark.png
    alt: Kanban board built with ardor
  highlights_title: Features
  highlights:
    - icon: lucide/monitor
      title: Native and browser modes
      text: Open the same app in a native window or in a browser with --web.
    - icon: lucide/code
      title: State and views in Python
      text: Write views that yield components and handle events with methods on your state class.
    - icon: lucide/layers
      title: Incremental updates
      text: Ardor compares the new view with the previous one and sends only the changes.
    - icon: lucide/palette
      title: Themes
      text: Choose a light, dark, or system theme and customize its color tokens.
  install:
    - { label: uv, command: uv add pyardor }
    - { label: pip, command: pip install pyardor }
---

## Try the demo

The showcase has every component, with its variations and code. This runs it without installing anything in your
project:

```bash
uvx --from pyardor demo
```

![Slideshow of apps built with ardor: showcase, store admin, project board, server monitor, data table and charts](../assets/images/slides.webp)

More commands in [Install](start/install.md).

## Counter example

Ardor requires Python 3.14 or newer.

```python title="counter.py"
from ardor import App, Button, Column, State, Text


class Counter(State):
    count: int = 0

    def inc(self) -> None:
        self.count += 1


def view(s: Counter):
    with Column(align="center", gap=4, pad=6):
        yield Text(str(s.count), size="xl")
        yield Button("Add", on_click=Counter.inc, variant="primary")


if __name__ == "__main__":
    App(Counter(), view, title="Counter").run()
```

```bash
python counter.py
python counter.py --web
```

The first command opens a window. The second opens the browser.
