"""WinForms side of the desktop pieces (Windows): the system tray and the notifications. pywebview runs on WinForms
through pythonnet, so `System.Windows.Forms` is already loaded; this module touches .NET only inside functions, so it
imports anywhere.

Every WinForms call runs on the UI thread (`WinDesktop.run`); the session's worker thread only schedules. The tray is a
`NotifyIcon`. A notification is a toast (`toast.Toasts`); where Windows cannot make one, it is the balloon of the tray,
without buttons and gone by itself. Without a `Tray`, each balloon gets a `NotifyIcon` of its own, removed once it is
clicked or closes. Every icon and toast goes when the app exits. A headless run never gets here for notifications (the
transport records them) and builds the tray without showing it.
"""

from __future__ import annotations

import sys
from collections.abc import Callable, Iterable
from functools import cache
from typing import Any, Literal, NamedTuple

from ... import desktop
from ...components.overlay import MenuCheck, MenuItem, MenuLabel, MenuSeparator, MenuSub
from ...desktop import log
from ...session import Session
from .toast import Toasts, icon_file

BALLOON_MS = 5000  # Windows decides the real time; the call wants one
TEXT_MAX = 127  # characters `NotifyIcon.Text` takes; longer raises


class Row(NamedTuple):
    """One tray menu line, as the WinForms menu draws it. `entry` is what a click runs (`desktop.tray_picked`)."""

    kind: Literal["item", "check", "label", "separator", "sub"]
    text: str = ""
    enabled: bool = True
    checked: bool = False
    icon: str | None = None  # an image file System.Drawing reads; Lucide names have no WinForms drawing
    entry: Any = None
    rows: tuple[Row, ...] = ()


def rows(items: Iterable[Any]) -> tuple[Row, ...]:
    """The tray entries as plain menu lines."""
    out: list[Row] = []
    for entry in items:
        match entry:
            case MenuSeparator():
                out.append(Row("separator"))
            case MenuSub():
                out.append(Row("sub", entry.text, not entry.disabled, rows=rows(entry.items)))
            case MenuLabel():
                out.append(Row("label", entry.text, enabled=False))
            case MenuCheck():
                out.append(Row("check", entry.text, not entry.disabled, entry.checked, icon_file(entry.icon), entry))
            case MenuItem():
                out.append(Row("item", entry.text, not entry.disabled, icon=icon_file(entry.icon), entry=entry))
    return tuple(out)


def tip(text: str) -> str:
    """`text` cut to what `NotifyIcon.Text` accepts."""
    return text[:TEXT_MAX]


def balloon_texts(title: str, text: str) -> tuple[str, str]:
    """(title, text) for `ShowBalloonTip`, which refuses an empty text: a lone title goes in the text."""
    return (title, text) if text else ("", title)


def _net() -> tuple[Any, Any, Any]:
    """The .NET namespaces: `System`, `System.Drawing`, `System.Windows.Forms` (Windows only)."""
    if sys.platform != "win32":
        raise OSError("WinForms exists only on Windows")
    import System
    import System.Drawing as Drawing
    import System.Windows.Forms as Forms

    return System, Drawing, Forms


@cache
def _drawing_icon(path: str) -> Any:
    """A `System.Drawing.Icon` from an image file, made once per path (a bitmap's icon handle lives with the app)."""
    _, drawing, _ = _net()
    if path.lower().endswith(".ico"):
        return drawing.Icon(path)
    return drawing.Icon.FromHandle(drawing.Bitmap(path).GetHicon())


class WinDesktop:
    """The process's tray and notification state. One per process (`get`); `form` is a window of the UI thread."""

    def __init__(self, form: Any, *, headless: bool) -> None:
        self.form, self.headless = form, headless
        self.session: Session | None = None
        self.tray: Any = None  # the Tray's NotifyIcon
        self.balloon_click: Callable[[], None] | None = None
        self.balloon_key: str | None = None  # the key of the notification the Tray's balloon shows
        self.notes: dict[str | int, Any] = {}  # NotifyIcons made for one notification each (no Tray), by key
        self.toasts = Toasts(self.run)
        self.exit_hooked = False

    def _open_form(self) -> Any:
        """`form`, or another open window once it closed: they all belong to the UI thread. Any thread."""
        if self.form.IsDisposed:
            _, _, forms = _net()
            self.form = next((form for form in forms.Application.OpenForms if not form.IsDisposed), self.form)
        return self.form

    def run(self, fn: Callable[[], None]) -> None:
        """Run `fn` on the UI thread (WinForms objects belong to it). Errors there are logged, not raised."""
        system, _, _ = _net()

        def safe() -> None:
            try:
                fn()
            except Exception:  # an exception on the UI thread would stop the app's message loop
                log.exception("tray/notify on the UI thread failed")

        try:
            self._open_form().BeginInvoke(system.Action(safe))
        except Exception:  # the last window closed; nothing is left to show it on
            log.debug("tray/notify after the window closed dropped", exc_info=True)

    def _icon(self, icon: str | None) -> Any:
        """The image file as an Icon; otherwise (Lucide names, .svg) the window's icon, which is `App(icon=)`."""
        path = icon_file(icon)
        if path is not None:
            return _drawing_icon(path)
        _, drawing, _ = _net()
        return self._open_form().Icon or drawing.SystemIcons.Application

    def _new_icon(self, icon: str | None, text: str) -> Any:
        _, _, forms = _net()
        self._hook_exit()
        notify_icon = forms.NotifyIcon()
        notify_icon.Icon = self._icon(icon)
        notify_icon.Text = tip(text)
        return notify_icon

    def _hook_exit(self) -> None:
        if not self.exit_hooked:
            self.exit_hooked = True
            _, _, forms = _net()
            forms.Application.ApplicationExit += lambda sender, args: self.dispose()

    def dispose(self) -> None:
        """Take every icon out of the tray, and every toast away (at exit)."""
        for notify_icon in [self.tray, *self.notes.values()]:
            if notify_icon is not None:
                notify_icon.Visible = False
                notify_icon.Dispose()
        self.tray = None
        self.notes.clear()
        self.toasts.dispose()

    # ------------------------------------------------------------ notifications

    def notify(self, session: Session, note: desktop.Notice, click: Callable[[], None] | None) -> None:
        buttons = {str(n): desktop.click_handler(session, handler) for n, (_, handler) in enumerate(note.actions)}

        def shown(ok: bool) -> None:
            if ok:
                desktop.report(session, note, "system")
            else:  # the user turned the notifications off: a balloon would go around that, or show nothing
                desktop.notice_fallback(session, note)

        def show() -> None:
            if note.key:
                self._take_away(note.key)  # the same key: the old one goes, the new one takes its place
            try:
                self._hook_exit()
                self.toasts.show(session.app, note, {"": click} | buttons, shown)
            except Exception as error:
                log.debug("notify: the toast failed, falling back to a balloon: %r", error)
                self._show_balloon(session, note, click)

        self.run(show)

    def _show_balloon(self, session: Session, note: desktop.Notice, click: Callable[[], None] | None) -> None:
        try:
            self._balloon(note, click)
        except Exception as error:  # a refused balloon must never break the app
            log.debug("notify: the balloon failed, falling back: %r", error)
            desktop.notice_fallback(session, note)
        else:
            desktop.report(session, note, "system")

    def _balloon(self, note: desktop.Notice, click: Callable[[], None] | None) -> None:
        _, _, forms = _net()
        title, text = balloon_texts(note.title, note.text)
        if self.tray is not None and self.tray.Visible:
            self.balloon_click, self.balloon_key = click, note.key
            self.tray.ShowBalloonTip(BALLOON_MS, title, text, forms.ToolTipIcon.Info)
            return
        name = note.key or id(note)
        notify_icon = self._new_icon(note.icon, note.title)
        self.notes[name] = notify_icon

        def done(*_: Any) -> None:
            if self.notes.get(name) is notify_icon:
                self._remove(name)

        def clicked(*_: Any) -> None:
            if click is not None:
                click()
            done()

        notify_icon.BalloonTipClicked += clicked
        notify_icon.BalloonTipClosed += done
        notify_icon.Visible = True  # a balloon needs its icon in the tray
        notify_icon.ShowBalloonTip(BALLOON_MS, title, text, forms.ToolTipIcon.Info)

    def _remove(self, name: str | int) -> None:
        notify_icon = self.notes.pop(name, None)
        if notify_icon is not None:
            notify_icon.Visible = False
            notify_icon.Dispose()

    def dismiss(self, key: str) -> None:
        self.run(lambda: self._take_away(key))

    def _take_away(self, key: str) -> None:
        self.toasts.dismiss(key)
        self._remove(key)
        if self.tray is not None and self.balloon_key == key:
            self.balloon_click = self.balloon_key = None
            if self.tray.Visible:  # a balloon goes only with its icon, which comes right back
                self.tray.Visible = False
                self.tray.Visible = True

    # ------------------------------------------------------------ tray

    def set_tray(self, session: Session, tray: desktop.Tray, items: tuple[desktop.TrayEntry, ...]) -> None:
        self.run(lambda: self._set_tray(session, tray, items))

    def _set_tray(self, session: Session, tray: desktop.Tray, items: tuple[desktop.TrayEntry, ...]) -> None:
        self.session = session
        if self.tray is None:
            self.tray = self._new_icon(tray.icon, tray.tooltip or "")
            self.tray.MouseClick += self._clicked
            self.tray.BalloonTipClicked += self._balloon_clicked
            self.tray.Visible = not self.headless  # a headless run builds the objects and shows nothing
        old, self.tray.ContextMenuStrip = self.tray.ContextMenuStrip, build_menu(rows(items), session)
        if old is not None:
            old.Dispose()

    def _clicked(self, sender: Any, args: Any) -> None:
        _, _, forms = _net()
        if args.Button == forms.MouseButtons.Left and self.session is not None:
            desktop.tray_clicked(self.session)

    def _balloon_clicked(self, sender: Any, args: Any) -> None:
        if self.balloon_click is not None:
            self.balloon_click()


def build_menu(lines: tuple[Row, ...], session: Session) -> Any:
    """A `ContextMenuStrip` for the menu lines; choosing an item runs its handler through the session."""
    _, _, forms = _net()
    menu = forms.ContextMenuStrip()
    _fill(menu.Items, lines, session)
    return menu


def _fill(collection: Any, lines: tuple[Row, ...], session: Session) -> None:
    _, drawing, forms = _net()
    for line in lines:
        if line.kind == "separator":
            collection.Add(forms.ToolStripSeparator())
            continue
        item = forms.ToolStripMenuItem(line.text)
        item.Enabled = line.enabled
        item.Checked = line.checked  # not CheckOnClick: the menu is rebuilt from the new state
        if line.icon is not None:
            item.Image = drawing.Bitmap(line.icon)
        if line.kind == "sub":
            _fill(item.DropDownItems, line.rows, session)
        elif line.entry is not None:
            item.Click += lambda sender, args, entry=line.entry: desktop.tray_picked(session, entry)
        collection.Add(item)


_host: WinDesktop | None = None


def get(form: Any, *, headless: bool) -> WinDesktop:
    """The process's `WinDesktop`, made the first time (`form` is a window's `native`, a WinForms Form)."""
    global _host
    if _host is None:
        _host = WinDesktop(form, headless=headless)
    return _host
