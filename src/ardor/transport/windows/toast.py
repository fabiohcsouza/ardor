"""Windows toasts: the notifications with buttons, the ones that stay, and every other one.

The WinRT API comes from the .NET Framework that pywebview already runs on. This module touches it only inside
functions, so it imports anywhere, and every method of `Toasts` runs on the UI thread.

Windows drops the toasts of a program it does not know, without an error. `register` therefore writes the app's name
and icon to `HKEY_CURRENT_USER\\Software\\Classes\\AppUserModelId\\ardor.<title>`, and nothing else. The entry stays
after the app closes: it is what Settings > Notifications lists the app under.

The X of a toast moves it to the Notification Center, where its buttons still work. A toast ends when it is clicked,
replaced, dismissed or cleared from there, when `KEPT` newer ones came, or when the app exits. A process that is killed
leaves its toasts there.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Callable, Mapping
from contextlib import suppress
from functools import cache, partial
from html import escape
from itertools import count
from pathlib import Path
from threading import Timer
from typing import Any, NamedTuple

from ... import desktop
from ...desktop import log

IMAGE_SUFFIXES = (".ico", ".png", ".jpg", ".jpeg", ".gif", ".bmp")  # what toasts and System.Drawing read
BUTTONS_MAX = 5  # one more and Windows shows "New notification" instead of the toast
KEPT = 100  # toasts whose handlers are kept; the oldest leaves the Notification Center
FAILED_S = 0.5  # seconds Windows has to refuse a toast; it answers on another thread, within milliseconds
ID_MAX = 100  # characters of the title in the id; Windows takes 128 in all
REGISTRY = "Software\\Classes\\AppUserModelId"
NOT_XML = re.compile("[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")  # XML 1.0 has no way to write these
DISMISS = '<action activationType="system" arguments="dismiss" content=""/>'  # Windows writes and runs it
LOADS = (  # one type of each WinRT namespace in use
    "Windows.UI.Notifications.ToastNotification, Windows.UI.Notifications",
    "Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom",
    "Windows.Foundation.TypedEventHandler`2, Windows.Foundation",
)
type Clicks = Mapping[str, Callable[[], None] | None]  # by button number; "" is the toast itself


def icon_file(icon: str | None) -> str | None:
    """`icon` when it is an image file Windows can draw; None for a Lucide name, .svg or .webp."""
    if icon and desktop.is_file_icon(icon) and Path(icon).suffix.lower() in IMAGE_SUFFIXES:
        return icon
    return None


def _xml(text: str) -> str:
    return escape(NOT_XML.sub("", text))


def toast_xml(note: desktop.Notice) -> str:
    """The toast of `note`. Each button carries its number; `reminder` keeps the toast on screen, and only when it has
    a button."""
    lines = "".join(f"<text>{_xml(text)}</text>" for text in (note.title, note.text) if text)
    if icon := icon_file(note.icon):
        lines += f'<image placement="appLogoOverride" src="{_xml(Path(icon).as_uri())}"/>'
    buttons = "".join(
        f'<action content="{_xml(label)}" arguments="{n}"/>' for n, (label, _) in enumerate(note.actions[:BUTTONS_MAX])
    )
    if note.stay:
        buttons = buttons or DISMISS
    scenario = ' scenario="reminder"' if note.stay else ""
    return (
        f'<toast{scenario}><visual><binding template="ToastGeneric">{lines}</binding></visual>'
        f"<actions>{buttons}</actions></toast>"
    )


def app_id(title: str) -> str:
    """The id of the app `title` for Windows: no spaces, and no `\\`, which would be another registry key."""
    return "ardor." + re.sub(r"\W+", "-", title)[:ID_MAX]


def register(title: str, icon: str | None) -> str:
    """Tell Windows the name and the icon its toasts show for this app. The id to send them with."""
    if sys.platform != "win32":
        raise OSError("the registry exists only on Windows")
    import winreg

    name = app_id(title)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, f"{REGISTRY}\\{name}") as key:
        winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, title)
        if path := icon_file(icon):
            winreg.SetValueEx(key, "IconUri", 0, winreg.REG_SZ, path)
        else:
            with suppress(FileNotFoundError):  # an icon the app had before
                winreg.DeleteValue(key, "IconUri")
    return name


class WinRT(NamedTuple):
    notifier: Callable[[str], Any]  # the notifier of an app id
    toast: Callable[[str, Callable[[str], None], Callable[[], None]], Any]  # (xml, activated, failed)


@cache
def winrt() -> WinRT:
    """The notification API of Windows 10 and 11, through .NET (Windows only)."""
    if sys.platform != "win32":
        raise OSError("toasts exist only on Windows")
    import clr
    from System import Activator, Array, Object, Type

    for name in LOADS:
        Type.GetType(f"{name}, ContentType=WindowsRuntime", True)  # makes the namespaces below importable
    from Windows.Data.Xml.Dom import XmlDocument
    from Windows.Foundation import TypedEventHandler
    from Windows.UI.Notifications import ToastFailedEventArgs, ToastNotification, ToastNotificationManager

    def new(kind: Any, *args: Any) -> Any:  # calling a WinRT class from Python ends the process
        return Activator.CreateInstance(clr.GetClrType(kind), Array[Object](args))

    def toast(xml: str, activated: Callable[[str], None], failed: Callable[[], None]) -> Any:
        document = new(XmlDocument)
        document.LoadXml(xml)
        made = new(ToastNotification, document)
        # .NET refuses `+=` on a WinRT event
        made.add_Activated(TypedEventHandler[ToastNotification, Object](lambda _, args: activated(args.Arguments)))
        made.add_Failed(TypedEventHandler[ToastNotification, ToastFailedEventArgs](lambda *_: failed()))
        return made

    return WinRT(ToastNotificationManager.CreateToastNotifier, toast)


class Toasts:
    """The toasts of the process. `run` calls a function on the UI thread, from any other."""

    def __init__(self, run: Callable[[Callable[[], None]], None]) -> None:
        self.run = run
        self.notifier: Any = None
        self.alive: dict[int, Any] = {}  # the toasts on screen or in the Notification Center, by number
        self.ids: dict[str, int] = {}  # notification key → number
        self.numbers = count(1)

    def show(self, app: Any, note: desktop.Notice, clicks: Clicks, shown: Callable[[bool], None]) -> None:
        """Show `note`; raises when Windows cannot. `shown(False)` follows when the user or a policy turned the
        notifications of the app off, else `shown(True)`."""
        api = winrt()
        if self.notifier is None:
            self.notifier = api.notifier(register(app.title, app.icon))
        if len(note.actions) > BUTTONS_MAX:
            log.warning("notify: Windows shows %d buttons, %r has %d", BUTTONS_MAX, note.title, len(note.actions))
        number, told = next(self.numbers), False

        def settle(ok: bool) -> None:
            nonlocal told
            if told:
                return
            told = True
            if not ok:
                self.alive.pop(number, None)
            shown(ok)

        # these hold the number and not the toast: .NET and Python would keep each other's half of the cycle forever
        toast = api.toast(
            toast_xml(note),
            lambda button: self.run(lambda: self._clicked(number, clicks.get(button))),
            lambda: self.run(lambda: settle(False)),
        )
        self.notifier.Show(toast)
        self.alive[number] = toast
        if note.key:
            self.ids[note.key] = number
        if len(self.alive) > KEPT:
            self._remove(next(iter(self.alive)))
        timer = Timer(FAILED_S, self.run, (partial(settle, True),))
        timer.daemon = True
        timer.start()

    def _clicked(self, number: int, click: Callable[[], None] | None) -> None:
        if self._remove(number) and click is not None:
            click()

    def _remove(self, number: int) -> bool:
        """Take a toast off the screen and out of the Notification Center. False if it had already ended."""
        toast = self.alive.pop(number, None)
        if toast is None:
            return False
        self.notifier.Hide(toast)
        return True

    def dismiss(self, key: str) -> None:
        self._remove(self.ids.pop(key, 0))

    def dispose(self) -> None:
        """At exit: a toast that outlives the app has buttons that answer nothing."""
        for number in tuple(self.alive):
            self._remove(number)
