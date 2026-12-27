"""The Qt notification route: a failing D-Bus call falls back, a working one says "system". Nothing real is sent.

The calls on a bus are in `test_bus`.
"""

import os
import sys
from types import SimpleNamespace
from typing import Any

import pytest

from ardor import desktop
from ardor.transport.linux import dbus

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="the D-Bus notification is Linux only")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
qt_desktop = pytest.importorskip("ardor.transport.linux.desktop", exc_type=ImportError)


class FakeSession:
    def __init__(self) -> None:
        self.posted: list[Any] = []
        self.toasts: list[str] = []

    def post(self, handler: Any, data: Any, _target: Any) -> None:
        self.posted.append(data)

    def submit(self, fn: Any, title: str, _text: Any) -> None:
        self.toasts.append(title)

    def notify(self, *_: Any) -> None: ...

    app = SimpleNamespace(title="Phone", icon="/app/phone.png")


def host_with(monkeypatch: pytest.MonkeyPatch, call: Any) -> Any:
    host = qt_desktop.QtDesktop(qt_desktop.QObject(), headless=True)
    monkeypatch.setattr(host, "run", lambda fn: fn())
    monkeypatch.setattr(host, "_notify_call", call)
    monkeypatch.setattr(host, "_listen", lambda: None)
    return host


def send(host: Any) -> FakeSession:
    session = FakeSession()
    note = desktop.Notice("Backup done", "", None, "k", on_result=lambda *_: None)
    host.notify(session, note, None)
    return session


def test_a_failing_dbus_call_falls_back_to_the_toast_and_says_so(monkeypatch):
    def broken(session, note, clicks):
        raise RuntimeError("QMetaMethod invocation failed.")

    session = send(host_with(monkeypatch, broken))
    assert session.toasts == ["Backup done"]
    assert session.posted == ["toast"]


def test_a_working_dbus_call_is_reported_as_system(monkeypatch):
    host = host_with(monkeypatch, lambda session, note, clicks: 7)
    session = send(host)
    assert session.posted == ["system"]
    assert session.toasts == []
    assert host.ids == {"k": 7}


def test_notify_args_quote_every_string():
    args = dbus.notify_args(
        "ardor", replaces=7, icon="", title="it's", text="a\\b", actions=["default", "Open"], stay=False
    )
    assert args == ["'ardor'", "7", "''", "'it\\'s'", "'a\\\\b'", "['default', 'Open']", "{}", "-1"]


def test_a_notification_that_stays_is_urgent_and_has_no_time_limit():
    args = dbus.notify_args("Phone", replaces=0, icon="", title="Ana", text="", actions=[], stay=True)
    assert args[0] == "'Phone'"
    assert args[-2:] == ["{'urgency': <byte 2>}", "0"]


def call_note() -> desktop.Notice:
    return desktop.Notice("Ana", "", None, "call", actions=(("Answer", answer), ("Decline", decline)))


def answer(_state: Any) -> None: ...
def decline(_state: Any) -> None: ...


def test_each_button_runs_its_own_handler(monkeypatch):
    host = host_with(monkeypatch, lambda session, note, clicks: 7)
    session = FakeSession()
    ran: list[Any] = []
    monkeypatch.setattr(session, "post", lambda handler, *_: ran.append(handler))
    host.notify(session, call_note(), None)
    host.receiver.action_invoked(7, "1")
    host.receiver.action_invoked(7, "default")  # no on_click: the body does nothing
    host.receiver.action_invoked(8, "0")  # another app's notification
    assert ran == [decline]
    host.receiver.action_invoked(7, "0")
    assert ran == [decline, answer]
