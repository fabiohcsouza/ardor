"""One case of `notify` against a private bus: `dbus-run-session ... -- python scenario.py CASE` (see `test_bus`).

The real code talks to the fake service of `service.py`. It runs in its own process because libgio keeps one session
bus connection per process.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import signal
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from qtpy.QtCore import QObject, QProcess, QTimer
from qtpy.QtWidgets import QApplication

from ardor import desktop
from ardor.transport.linux import dbus
from ardor.transport.linux import desktop as linux

DEADLINE = 5.0
STUCK_LIMIT = 2.5
TEXT = "it's \"quoted\" \\ back\\n slash\nnew line\ttab, ação 日本 🎉 {'}]) <b>&amp;</b>"


class Session:
    app = SimpleNamespace(title="Phone's", icon="/app/phone.png")

    def __init__(self) -> None:
        self.posted: list[Any] = []
        self.toasts: list[str] = []

    def post(self, handler: Any, data: Any, _target: Any) -> None:
        self.posted.append(data if isinstance(data, str) else handler)

    def submit(self, _fn: Any, title: str, _text: Any) -> None:
        self.toasts.append(title)

    def notify(self, *_: Any) -> None: ...


def answer(_state: Any) -> None: ...
def decline(_state: Any) -> None: ...
def opened(_state: Any) -> None: ...


def until(condition: Callable[[], Any]) -> None:
    deadline = time.monotonic() + DEADLINE
    while not condition():
        assert time.monotonic() < deadline, "the condition did not hold in time"
        QApplication.processEvents()
        time.sleep(0.005)  # only paces the polling


class Service:
    def __init__(self, mode: str = "ok", *capabilities: str) -> None:
        self.process = QProcess()
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.ForwardedErrorChannel)
        self.process.start(sys.executable, [str(Path(__file__).with_name("service.py")), mode, *capabilities])
        assert self.line() == "ready"

    def line(self) -> str:
        while not self.process.canReadLine():
            assert self.process.waitForReadyRead(int(DEADLINE * 1000)), "the fake service said nothing"
        return bytes(self.process.readLine().data()).decode().strip()

    def calls(self) -> list[dict[str, Any]]:
        """The calls not read yet, without the capability ones."""
        found = []
        self.process.waitForReadyRead(0)  # takes in what is in the pipe
        while self.process.canReadLine():
            found.append(json.loads(self.line()))
        return [call for call in found if call["method"] != "GetCapabilities"]

    def emit(self, name: str, nid: int, value: str | int, destination: str = "caller") -> None:
        self.process.write(f"{name} {nid} {value} {destination}\n".encode())
        assert self.process.waitForBytesWritten(int(DEADLINE * 1000))


def make_host(anchor: QObject) -> Any:
    return linux.QtDesktop(anchor, headless=True)


def show(host: Any, session: Session, note: desktop.Notice, click: Callable[[], None] | None = None) -> None:
    """Send `note` and wait until the host says how it went."""
    seen = len(session.posted)
    host.notify(session, note, click)
    until(lambda: len(session.posted) > seen)


def notice(title: str = "Ana", key: str = "call", *, text: str = "", stay: bool = False) -> desktop.Notice:
    return desktop.Notice(
        title, text, None, key, lambda *_: None, (("Answer", answer), ("Decline", decline)), stay=stay
    )


def buttons(host: Any, session: Session) -> None:
    service = Service()
    for destination in ("caller", "all"):  # GNOME sends to the caller, others to everyone
        ran: list[Any] = []
        show(host, session, notice(key=destination), lambda ran=ran: ran.append(opened))
        (call,) = service.calls()
        nid = call["id"]
        assert call["name"] == "Phone's"
        assert call["icon"] == "/app/phone.png"
        assert call["actions"] == ["0", "Answer", "1", "Decline", "default", "Open"]
        session.posted.clear()
        service.emit("ActionInvoked", nid + 100, "0", destination)  # another app's notification
        service.emit("ActionInvoked", nid, "1", destination)
        service.emit("ActionInvoked", nid, "default", destination)
        service.emit("NotificationClosed", nid, 2, destination)
        service.emit("ActionInvoked", nid, "0", destination)  # already closed
        until(lambda nid=nid: nid not in host.receiver.clicks)
        until(lambda: not host.poll.isActive())  # nothing left to wait for
        assert session.posted == [decline], session.posted
        assert ran == [opened]
    assert host.dbus_sent == 2


def replace(host: Any, session: Session) -> None:
    service = Service()
    show(host, session, notice())
    show(host, session, desktop.Notice("Bia", "", None, "call", lambda *_: None))
    first, second = service.calls()
    assert (first["replaces"], second["replaces"]) == (0, first["id"])
    assert host.receiver.clicks == {first["id"]: {}}, "the old buttons are gone"


def replace_expired(host: Any, session: Session) -> None:
    """The "closed" of a plain notification, read late, is not about the one that took its id."""
    service = Service()
    show(host, session, desktop.Notice("Bia", "", None, "call", lambda *_: None))
    until(lambda: not host.poll.isActive())
    (first,) = service.calls()
    service.emit("NotificationClosed", first["id"], 1)
    for _ in range(2):  # the service reads the line above between the two answers
        assert host.bus.capabilities()
    show(host, session, notice())
    session.posted.clear()
    service.emit("ActionInvoked", first["id"], "0")
    until(lambda: session.posted == [answer])


def dismiss(host: Any, session: Session) -> None:
    service = Service()
    show(host, session, notice())
    for key in ("call", "call", "other"):
        host.dismiss(key)
    show(host, session, notice(key="after"))  # by now the dismissals ran
    calls = service.calls()
    assert [c["method"] for c in calls] == ["Notify", "CloseNotification", "Notify"]
    assert calls[1]["id"] == calls[0]["id"]


def stay(host: Any, session: Session) -> None:
    service = Service()
    show(host, session, notice(stay=True))
    show(host, session, notice(key="other"))
    staying, passing = service.calls()
    assert (staying["hints"], staying["timeout"]) == ("{'urgency': <byte 0x02>}", "0")
    assert (passing["hints"], passing["timeout"]) == ("@a{sv} {}", "-1")


def quitting(host: Any, session: Session) -> None:
    service = Service()
    show(host, session, notice(stay=True))
    show(host, session, notice(key="other"))
    staying, _ = service.calls()
    app = QApplication.instance()
    assert app
    QTimer.singleShot(0, app.quit)
    app.exec()
    assert service.calls() == [{"method": "CloseNotification", "id": staying["id"]}]


def quitting_stuck(host: Any, session: Session) -> None:
    """A service that stopped answering is waited for once, not once per notification."""
    service = Service("stuck-close")  # kept: the process ends with it
    for key in ("a", "b", "c", "d"):
        show(host, session, notice(key=key, stay=True))
    started = time.monotonic()
    host._quitting()
    assert 0.5 < time.monotonic() - started < STUCK_LIMIT
    assert service.process.state() == QProcess.ProcessState.Running


def text(host: Any, session: Session) -> None:
    service = Service()
    show(host, session, notice(TEXT, text=TEXT))
    (call,) = service.calls()
    assert (call["title"], call["text"]) == (TEXT, TEXT)


def markup(host: Any, session: Session) -> None:
    service = Service("ok", "actions", "body-markup")
    show(host, session, notice(text="<b> & 'x'"))
    (call,) = service.calls()
    assert call["text"] == "&lt;b&gt; &amp; 'x'"


def fallback(host: Any, session: Session, limit: float = STUCK_LIMIT) -> None:
    started = time.monotonic()
    show(host, session, notice())
    assert time.monotonic() - started < limit
    assert session.posted == ["toast"]
    assert session.toasts == ["Ana"]
    assert host.dbus_sent == 0


def no_service(host: Any, session: Session) -> None:
    fallback(host, session)


def stuck(host: Any, session: Session) -> None:
    service = Service("stuck")  # kept: the process ends with it
    fallback(host, session)
    assert service.process.state() == QProcess.ProcessState.Running


def stuck_notify(host: Any, session: Session) -> None:
    service = Service("stuck-notify")  # kept: the process ends with it
    fallback(host, session)
    assert service.process.state() == QProcess.ProcessState.Running


def no_libgio(host: Any, session: Session) -> None:
    Service()
    dbus.LIBRARY = "libgio-not-installed.so.0"
    lines: list[str] = []
    handler = logging.Handler()
    handler.emit = lambda record: lines.append(record.getMessage()) if record.levelname == "WARNING" else None
    desktop.log.addHandler(handler)
    fallback(host, session)
    show(host, session, notice())
    assert session.toasts == ["Ana", "Ana"]
    (line,) = lines
    assert "libgio-not-installed.so.0" in line
    assert "without buttons" in line


def made_in_a_worker(_host: Any, session: Session) -> None:
    """A handler makes the host: the worker's thread has no loop, the clicks must still arrive."""
    service = Service()
    anchor, made = QObject(), []
    worker = threading.Thread(target=lambda: made.append(make_host(anchor)))
    worker.start()
    worker.join()
    show(made[0], session, notice())
    (call,) = service.calls()
    session.posted.clear()
    service.emit("ActionInvoked", call["id"], "0")
    until(lambda: session.posted == [answer])


def bus_gone(host: Any, session: Session) -> None:
    """The bus going away must not take the app with it (GLib's default ends the process)."""
    service = Service()
    show(host, session, notice())
    daemons = [
        int(stat.parent.name)
        for stat in Path("/proc").glob("[0-9]*/stat")
        if (fields := stat.read_text().rsplit(") ", 1))[0].endswith("(dbus-daemon")
        and int(fields[1].split()[1]) == os.getppid()  # the one of this `dbus-run-session`
    ]
    (daemon,) = daemons
    os.kill(daemon, signal.SIGTERM)
    assert service.process.waitForFinished(int(DEADLINE * 1000))  # it leaves with its bus
    for _ in range(50):
        QApplication.processEvents()
        time.sleep(0.005)  # gives GLib the turns in which it would end the process
    session.posted.clear()
    show(host, session, notice())
    assert session.posted == ["toast"]


if __name__ == "__main__":
    assert os.environ["QT_QPA_PLATFORM"] == "offscreen", "this must never reach the real desktop"
    assert shutil.which("gdbus") is None
    app = QApplication([])
    anchor = QObject()
    globals()[sys.argv[1]](make_host(anchor), Session())
    print("passed")
