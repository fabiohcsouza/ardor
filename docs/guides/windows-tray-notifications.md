# Windows, tray and notifications

What an app can do outside its page: more windows, a tray icon and system notifications.

## A second window

List the extra views in `windows=` and open one by name. All windows share one state.

```python
from ardor import App, Button, State, Text, TitleBar, close_window, open_window, window_open


class Board(State):
    count: int = 0

    def inc(self) -> None:
        self.count += 1

    def inspect(self) -> None:
        if window_open("inspector"):
            close_window("inspector")
        else:
            open_window("inspector", title="Inspector", size=(420, 520), frameless=True)


def view(s: Board):
    yield Button("Add", on_click=Board.inc)
    yield Button("Inspector", on_click=Board.inspect)


def inspector(s: Board):
    yield TitleBar("Inspector")
    yield Text(f"count = {s.count}")


if __name__ == "__main__":
    App(Board(), view, windows={"inspector": inspector}).run()
```

A window with `frameless=True` has no system frame, so put a `TitleBar` at the top. It drags the window and has the
minimize, maximize and close buttons. Closing the main window closes all of them.

## A tray icon

`Tray` takes a Lucide icon name or an image path. `menu` is a list, or a function of the state that returns one.

```python
from ardor import App, MenuItem, State, Text, Tray, quit_app


class Sync(State):
    paused: bool = False

    def pause(self) -> None:
        self.paused = not self.paused

    def leave(self) -> None:
        quit_app()


def view(s: Sync):
    yield Text("Paused" if s.paused else "Syncing")


def menu(s: Sync):
    return [MenuItem("Resume" if s.paused else "Pause", Sync.pause), MenuItem("Quit", Sync.leave)]


if __name__ == "__main__":
    App(Sync(), view, tray=Tray("bell", tooltip="Sync", menu=menu), close_to_tray=True).run()
```

With `close_to_tray=True`, the close button hides the window while the tray icon is there. Quit with `quit_app()`.

## A notification

Call `notify` in a handler. `actions=` adds buttons, `key=` lets a later call replace or dismiss it, and `stay=True`
keeps it on screen until the user answers.

```python
from ardor import App, Button, State, Text, dismiss_notification, notify


class Phone(State):
    status: str = "idle"

    def ring(self) -> None:
        self.status = "ringing"
        notify("Ana is calling", key="call", stay=True, actions=[("Answer", Phone.answer)])

    def answer(self) -> None:
        self.status = "answered"

    def give_up(self) -> None:
        dismiss_notification("call")
        self.status = "missed"


def view(s: Phone):
    yield Text(s.status)
    yield Button("Ring", on_click=Phone.ring)
    yield Button("Stop", on_click=Phone.give_up)


if __name__ == "__main__":
    App(Phone(), view).run()
```

## Where each one works

| Feature       | Linux      | Windows    | macOS                 | `--web`               |
| ------------- | ---------- | ---------- | --------------------- | --------------------- |
| Extra windows | yes        | yes        | yes                   | no                    |
| Tray icon     | yes        | yes        | no                    | no                    |
| Notification  | the system | the system | the page or a notice  | the browser's own one |

- A notification that cannot be shown becomes a notice inside the app.
- Notification buttons show on Linux and Windows. Windows shows the first 5.
- On Windows, the first notification writes the app's name and icon to the registry of the user, under
  `Software\Classes\AppUserModelId\ardor.<title>`.
- A desktop without a system tray shows no icon. `app.tray_on` tells you whether it is there.

Tests never show a notification or a tray. See [Testing](testing.md).
