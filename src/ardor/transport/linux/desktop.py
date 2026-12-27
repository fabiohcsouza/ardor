"""Qt side of the desktop pieces (Linux): the system tray and the notifications. Imported when first needed, so that
`import ardor` never loads Qt.

Every Qt call runs on the GUI thread (`QtDesktop.run`); the session's worker thread only schedules. The notification
goes to the freedesktop service over D-Bus (`org.freedesktop.Notifications`); without it, or when that call fails, the
tray's balloon; without that, `notice_fallback` (a toast). A headless run never gets here for notifications (the
transport records them) and builds the tray objects without showing them.
"""

from __future__ import annotations

import html
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from qtpy.QtCore import QByteArray, QObject, Qt, QTimer
from qtpy.QtGui import QAction, QIcon, QPainter, QPalette, QPixmap
from qtpy.QtSvg import QSvgRenderer
from qtpy.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from ... import desktop
from ...components.overlay import MenuCheck, MenuItem, MenuLabel, MenuSeparator, MenuSub
from ...desktop import log
from ...icons import icon_svg
from ...session import Session
from . import dbus

DEFAULT_ACTION = "default"  # the action servers run when the notification itself is clicked
SIGNAL_POLL_MS = 100  # how often the service's signals are read while a notification waits for an answer
type Clicks = dict[str, Callable[[], None]]  # what each action of a notification runs, by its id on D-Bus
ICON_PX = 64
BALLOON_MS = 5000
_ICON_DIR = tempfile.TemporaryDirectory(prefix="ardor-icons-")  # Lucide icons the notification service reads as files


def _color() -> str:
    """The system's text colour: a tray or notification icon in it follows the light or dark theme."""
    return QApplication.palette().color(QPalette.ColorRole.WindowText).name()


def lucide_pixmap(name: str) -> QPixmap:
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{_color()}" '
        f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{icon_svg(name)}</svg>'
    )
    pixmap = QPixmap(ICON_PX, ICON_PX)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    return pixmap


def qicon(icon: str) -> QIcon:
    return QIcon(icon) if desktop.is_file_icon(icon) else QIcon(lucide_pixmap(icon))


def icon_path(icon: str | None) -> str:
    """A file the notification service can read for `icon` ("" for none): the image itself, or the Lucide one drawn."""
    if icon is None:
        return ""
    if desktop.is_file_icon(icon):
        return icon
    path = Path(_ICON_DIR.name) / f"{icon}.png"
    if not path.exists():
        lucide_pixmap(icon).save(str(path))
    return str(path)


class Receiver:
    """What the service's `ActionInvoked` and `NotificationClosed` signals act on."""

    def __init__(self) -> None:
        self.clicks: dict[int, Clicks] = {}
        self.staying: set[int] = set()  # the ones with `stay=True` still on screen

    def signal(self, nid: int, action: str | None) -> None:
        if action is None:
            self.closed(nid)
        else:
            self.action_invoked(nid, action)

    def action_invoked(self, nid: int, action: str) -> None:
        click = self.clicks.get(nid, {}).get(action)
        if click is not None:
            click()

    def closed(self, nid: int) -> None:
        self.clicks.pop(nid, None)
        self.staying.discard(nid)

    def waiting(self) -> bool:
        return bool(self.staying) or any(self.clicks.values())


class QtDesktop:
    """The process's tray and notification state. One per process (`get`); `anchor` is a QObject of the GUI thread."""

    def __init__(self, anchor: QObject, *, headless: bool) -> None:
        self.anchor, self.headless = anchor, headless
        self.session: Session | None = None
        self.tray: QSystemTrayIcon | None = None
        self.menu: QMenu | None = None
        self.receiver = Receiver()
        self.bus: dbus.Bus | None = None  # made on the GUI thread, by the first notification
        self.ids: dict[str, int] = {}  # notification key → the service's id, to replace it
        self.dbus_sent = 0  # notifications sent to the service (a headless run must keep it at zero)
        self.balloon_click: Callable[[], None] | None = None
        self.poll: QTimer | None = None  # reads the signals, on the GUI thread

    def run(self, fn: Callable[[], None]) -> None:
        """Run `fn` on the GUI thread (Qt widgets and the bus belong to it)."""
        QTimer.singleShot(0, self.anchor, fn)

    # ------------------------------------------------------------ notifications

    def notify(self, session: Session, note: desktop.Notice, click: Callable[[], None] | None) -> None:
        buttons = [desktop.click_handler(session, handler) for _, handler in note.actions]
        clicks = {str(n): run for n, run in enumerate(buttons) if run} | ({DEFAULT_ACTION: click} if click else {})

        def show() -> None:
            shown = "system" if self._dbus(session, note, clicks) else "tray" if self._balloon(note, click) else None
            if shown is None:
                desktop.notice_fallback(session, note)
            else:
                desktop.report(session, note, shown)

        self.run(show)

    def dismiss(self, key: str) -> None:
        def close() -> None:
            if nid := self.ids.pop(key, 0):
                self._take_away(nid)

        self.run(close)

    def _take_away(self, nid: int) -> bool:
        """Whether the service answered."""
        self.receiver.closed(nid)
        return self.bus is not None and self.bus.close(nid)

    def _quitting(self) -> None:
        """A notification that stays would outlive the app, with buttons that answer nothing."""
        all(self._take_away(nid) for nid in tuple(self.receiver.staying))  # a stuck service is waited for once

    def _listen(self) -> None:
        """Read the service's signals while a notification waits for an answer."""
        if self.poll is None:
            self.poll = QTimer()
            self.poll.setInterval(SIGNAL_POLL_MS)
            self.poll.timeout.connect(self._poll)
            if app := QApplication.instance():
                app.aboutToQuit.connect(self._quitting)
        self.poll.start()

    def _poll(self) -> None:
        if self.bus is not None:
            self.bus.dispatch()
        if self.poll is not None and not self.receiver.waiting():
            self.poll.stop()

    def _dbus(self, session: Session, note: desktop.Notice, clicks: Clicks) -> bool:
        """Send `note` to the notification service. Any failure is logged once and answers False (the next route)."""
        global _dbus_failed
        try:
            nid = self._notify_call(session, note, clicks)
        except Exception as error:  # a broken notification service must never break the app
            if not _dbus_failed:
                _dbus_failed = True
                log.debug("notify: the D-Bus notification failed, falling back: %r", error)
            return False
        if not nid:
            return False
        self.dbus_sent += 1
        if note.key:
            self.ids[note.key] = nid
        self.receiver.closed(nid)  # a replaced notification no longer has the old buttons
        self.receiver.clicks[nid] = clicks
        if note.stay:
            self.receiver.staying.add(nid)
        self._listen()
        return True

    def _notify_call(self, session: Session, note: desktop.Notice, clicks: Clicks) -> int:
        """The service's id for `note`, or 0 when there is no service to send it to."""
        if self.bus is None:
            self.bus = dbus.connect(self.receiver.signal)
        if self.bus is None or not (capabilities := self.bus.capabilities()):
            return 0
        text = html.escape(note.text, quote=False) if "'body-markup'" in capabilities else note.text
        labels = {str(n): label for n, (label, _) in enumerate(note.actions)} | {DEFAULT_ACTION: "Open"}
        app = session.app
        args = dbus.notify_args(
            app.title,
            replaces=self.ids.get(note.key or "", 0),
            icon=icon_path(note.icon or app.icon),
            title=note.title,
            text=text,
            actions=[part for action in clicks for part in (action, labels[action])],
            stay=note.stay,
        )
        nid = self.bus.notify(args)
        self.bus.dispatch()  # a late "closed" of the one it replaces must not take the new buttons away
        return nid

    def _balloon(self, note: desktop.Notice, click: Callable[[], None] | None) -> bool:
        """No notification service: the tray's own balloon, when the tray is up."""
        if self.tray is None or self.headless or not self.tray.isVisible():
            return False
        self.balloon_click = click
        icon = qicon(note.icon) if note.icon else QSystemTrayIcon.MessageIcon.Information
        self.tray.showMessage(note.title, note.text, icon, BALLOON_MS)
        return True

    # ------------------------------------------------------------ tray

    def set_tray(self, session: Session, tray: desktop.Tray, items: tuple[desktop.TrayEntry, ...]) -> None:
        self.run(lambda: self._set_tray(session, tray, items))

    def _set_tray(self, session: Session, tray: desktop.Tray, items: tuple[desktop.TrayEntry, ...]) -> None:
        self.session = session
        if self.tray is None:
            if not self.headless and not QSystemTrayIcon.isSystemTrayAvailable():
                desktop.tray_unavailable(session, desktop.TRAY_NO_SYSTEM)
                return
            self.tray = QSystemTrayIcon()
            self.tray.activated.connect(self._activated)
            self.tray.messageClicked.connect(self._balloon_clicked)
            self.tray.setIcon(qicon(tray.icon))
            self.tray.setToolTip(tray.tooltip or "")
            if not self.headless:  # a headless run builds the objects and shows nothing
                self.tray.show()

        def picked(entry: Any, checked: bool) -> None:
            desktop.tray_picked(session, entry, checked)

        old, self.menu = self.menu, build_menu(items, picked)
        self.tray.setContextMenu(self.menu)
        if old is not None:
            old.deleteLater()

    def _activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger and self.session is not None:
            desktop.tray_clicked(self.session)

    def _balloon_clicked(self) -> None:
        if self.balloon_click is not None:
            self.balloon_click()


def build_menu(items: tuple[desktop.TrayEntry, ...], picked: Callable[[Any, bool], None]) -> QMenu:
    """A `QMenu` for the tray entries; choosing an item calls `picked(entry, checked)`."""
    menu = QMenu()
    _fill(menu, items, picked)
    return menu


def _fill(menu: QMenu, items: tuple[Any, ...], picked: Callable[[Any, bool], None]) -> None:
    for entry in items:
        match entry:
            case MenuSeparator():
                menu.addSeparator()
            case MenuSub():
                sub = menu.addMenu(entry.text)
                sub.setEnabled(not entry.disabled)
                _fill(sub, tuple(entry.items), picked)
            case MenuLabel():
                menu.addAction(entry.text).setEnabled(False)
            case MenuItem() | MenuCheck():
                action: QAction = menu.addAction(entry.text)
                action.setEnabled(not entry.disabled)
                if entry.icon:
                    action.setIcon(qicon(entry.icon))
                if isinstance(entry, MenuCheck):
                    action.setCheckable(True)
                    action.setChecked(entry.checked)
                    # Qt flips the tick by itself; it goes back, and the new menu brings what the handler decided
                    action.triggered.connect(
                        lambda checked, e=entry, a=action: a.setChecked(e.checked) or picked(e, checked)
                    )
                else:
                    action.triggered.connect(lambda checked=False, e=entry: picked(e, checked))


_host: QtDesktop | None = None
_dbus_failed = False  # the D-Bus failure is logged once a process


def get(anchor: QObject, *, headless: bool) -> QtDesktop:
    """The process's `QtDesktop`, made the first time (`anchor` is a QObject of the GUI thread, a window's `native`)."""
    global _host
    if _host is None:
        _host = QtDesktop(anchor, headless=headless)
    return _host
