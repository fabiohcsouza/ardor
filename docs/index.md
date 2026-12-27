---
title: ardor
description: Build desktop and browser interfaces in Python with shadcn/ui styling.
template: home.html
home:
  name: ardor
  buttons:
    - { label: Get started, href: start/install/, icon: lucide/rocket }
    - { label: API reference, href: reference/, icon: lucide/code }
    - { label: Components, href: components/, icon: lucide/layout-grid }
    - { label: GitHub, href: "https://github.com/fabiohcsouza/ardor", icon: fontawesome/brands/github }
  pictures:
    - { light: ../assets/images/home-flow-light.png, dark: ../assets/images/home-flow-dark.png, alt: Automation flow built with ardor, caption: Automation flow }
    - { light: ../assets/images/home-chat-light.png, dark: ../assets/images/home-chat-dark.png, alt: Chat with tool calls and sources built with ardor, caption: Chat with tool calls and sources }
    - { light: components/previews/pictures/board.kanban_basic-light.png, dark: components/previews/pictures/board.kanban_basic-dark.png, alt: Kanban board built with ardor, caption: Kanban board }
    - { light: components/previews/pictures/data.datatable_basic-light.png, dark: components/previews/pictures/data.datatable_basic-dark.png, alt: Data table built with ardor, caption: Data table }
    - { light: components/previews/pictures/blocks.editor_split-light.png, dark: components/previews/pictures/blocks.editor_split-dark.png, alt: Markdown editor beside its preview built with ardor, caption: Markdown editor beside its preview }
    - { light: components/previews/pictures/charts.bar_export-light.png, dark: components/previews/pictures/charts.bar_export-dark.png, alt: Bar chart built with ardor, caption: Bar chart }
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
