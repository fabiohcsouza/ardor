# Android

What an app can do on a phone. The build steps are in [Packaging](../packaging.md#android).

The same `App(...).run()` goes into an APK made with [Briefcase](https://briefcase.readthedocs.io). The
[pocket example](../examples/pocket.md) is made for this.

## A layout for a phone

`AppShell` rearranges itself below 48rem. Add a `BottomNav` with two to five entries, and put the main action in a
`Fab`.

```python
from ardor import App, AppShell, BottomNav, Fab, NavItem, Outlet, Page, SidebarInset, State, Text, toast


class Wallet(State):
    def add(self) -> None:
        toast("New expense")


def home(s: Wallet):
    yield Text("Home")


def settings(s: Wallet):
    yield Text("Settings")


def shell(s: Wallet):
    with AppShell():
        with SidebarInset(), Page():
            yield Outlet()
        with BottomNav():
            yield NavItem("Home", icon="house", to="home")
            yield NavItem("Settings", icon="settings", to="settings")
    yield Fab("plus", "Add expense", on_click=Wallet.add)


if __name__ == "__main__":
    App(Wallet(), pages={"home": home, "settings": settings}, layout=shell).run()
```

To see it at the size of a phone, add `--screenshot phone.png --size 390x844`.

Do not make anything depend on hover or on a keyboard shortcut alone.

## What differs on Android

- `run()` returns at once, because Android runs its own loop. Keep it as the last line.
- There are no file dialogs, no tray and no second window. `notify` shows a notice inside the app.
- The command line flags are ignored.
- `Terminal` and `LanguageServers` need programs that a phone does not have.
