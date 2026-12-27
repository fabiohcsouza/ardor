# State and events

How data changes and how the screen follows it.

```mermaid
flowchart LR
  event["click"] --> draft["handler changes<br/>a draft of the state"] --> state["new frozen state"]
  state --> view["view(state)"] --> diff["only the changes<br/>go to the screen"]
```

## The state

A `State` subclass is a frozen dataclass. Each event gets a draft of it, runs your handler on the draft and freezes it
again. If the handler raises, the draft is thrown away and the state stays as it was.

A state can hold another state. Give it as a field with a default.

```python
from ardor import App, Button, Column, State, Switch, Text


class Player(State):
    score: int = 0


class Game(State):
    player: Player = Player()
    sound: bool = True

    def score(self) -> None:
        self.player.score += 1


def view(s: Game):
    with Column(gap=3, pad=6):
        yield Text(f"Score: {s.player.score}")
        yield Button("Point", on_click=Game.score)
        yield Switch(Game.sound, "Sound")


if __name__ == "__main__":
    App(Game(), view).run()
```

`Switch(Game.sound)` is bound to the field: passed as it is read on the class, the control reads and writes it with no
handler. An input binds through a `Field` instead: `Input(s.entry)`.

To get a changed copy outside a handler, use `s.player.set(score=3)`.

## Handlers

A handler is a method of a `State`, passed as `on_click=Game.score`. For a list item, pass the item with `value=`, or
use a method of the item itself.

The value of the event goes into a parameter that has no default, such as `def pick(self, size)`.

```python
from ardor import App, Column, Select, State, Text, toast


class Order(State):
    size: str = "m"

    def pick(self, size: str) -> None:
        self.size = size
        toast(f"Size {size}")


def view(s: Order):
    with Column(gap=3, pad=6):
        yield Select(s.size, [("s", "Small"), ("m", "Medium"), ("l", "Large")], on_change=Order.pick)
        yield Text(f"Chosen: {s.size}")


if __name__ == "__main__":
    App(Order(), view).run()
```

With `on_change=`, the handler decides what to store. If it stores nothing, the control goes back to the value of the app.

## Effects

Effects are plain functions that you call inside a handler: `toast`, `confirm`, `prompt`, `alert`, `focus`, `copy`,
`navigate`, `background` and others. Outside a handler they raise `RuntimeError`.

```python
from ardor import App, Button, State, Text, confirm, toast


class Draft(State):
    text: str = "An unsent message"

    def ask(self) -> None:
        confirm("Discard the message?", Draft.discard, destructive=True)

    def discard(self) -> None:
        self.text = ""
        toast("Discarded")


def view(s: Draft):
    yield Text(s.text or "Empty")
    yield Button("Discard", on_click=Draft.ask)


if __name__ == "__main__":
    App(Draft(), view).run()
```

## The view

The whole view runs again after each change. ardor compares the result with what is on screen and sends only the
difference. Two consequences:

- A view only reads. Files, network and slow work go in a handler.
- Give `key=` to each item of a list, so that inserting one item does not redraw the others.

Events run one at a time, in the order they arrive. See [Async and background work](async-and-background-work.md).
