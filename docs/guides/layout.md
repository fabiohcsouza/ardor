# Layout

How to place components on the screen.

## Rows, columns and grids

`Row` puts its children side by side and `Column` stacks them. `gap` and `pad` take steps of 0.25rem: `gap=4` is 1rem.

```python
from ardor import App, Button, Card, Column, Grid, Row, Spacer, State, Stat, Text


class Shop(State):
    orders: int = 12


def view(s: Shop):
    with Column(gap=4, pad=6):
        with Row(gap=2, align="center"):
            yield Text("Today", weight="bold")
            yield Spacer()  # takes the free space
            yield Button("Export", variant="outline")
        with Grid(cols=3, narrow=1):
            yield Stat("Orders", s.orders)
            yield Stat("Returns", 2)
            yield Stat("Clients", 9)
        with Card(title="Notes", description="Shared with the team"):
            yield Text("Nothing yet.", muted=True)


if __name__ == "__main__":
    App(Shop(), view).run()
```

![A header row with an Export button, three numbers side by side and a card of notes](../../assets/images/guide-layout.png)

`Grid(cols=3)` makes three equal columns. `cols` also takes CSS, such as `"240px 1fr"`. `narrow=1` is the number of
columns below 48rem. `max_width=` on a `Row` or `Column` limits its width.

## Scrolling and resizing

`Page` is the main area with its own scrolling. `Scroll` is a smaller area that scrolls, and `follow=True` keeps it at
the end, as a log does. `Resizable` splits its children with a divider that the user drags.

```python
from ardor import App, Column, Resizable, Scroll, State, Text


class Mail(State):
    sizes: tuple[float, ...] = (30, 70)


def view(s: Mail):
    with Resizable(sizes=Mail.sizes, stack_below=640, grow=True):
        with Scroll():
            for n in range(30):
                yield Text(f"Message {n}", key=n)
        with Column(pad=4):
            yield Text("Choose a message.", muted=True)


if __name__ == "__main__":
    App(Mail(), view).run()
```

`sizes` are percentages. Binding them to a field keeps what the user chose. `stack_below=640` stacks the panels when
the area gets narrower than 640 px.

## Narrow screens

`Fit` shows one of several arrangements, chosen by the width of its own container.

```python
from ardor import App, Column, Fit, Row, State, Text


class Empty(State):
    pass


def view(s: Empty):
    yield Fit({0: Column(Text("List"), Text("Detail")), 720: Row(Text("List"), Text("Detail"))})


if __name__ == "__main__":
    App(Empty(), view).run()
```

For a whole app with a sidebar, header and status bar, see [Pages and navigation](pages-and-navigation.md).
