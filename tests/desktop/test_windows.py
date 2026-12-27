"""The Windows tray and notifications: the parts that need no .NET, and which host each platform gets."""

from types import SimpleNamespace
from typing import Any, cast

import pytest

from ardor import MenuCheck, MenuItem, MenuLabel, MenuSeparator, MenuSub, State, desktop
from ardor.transport import native
from ardor.transport.native import NativeTransport
from ardor.transport.windows import desktop as win_desktop
from ardor.transport.windows.desktop import Row


class Job(State):
    def pause(self) -> None: ...

    def set_loud(self, on: bool) -> None: ...


def test_tray_entries_become_plain_menu_lines(tmp_path):
    image = tmp_path / "pause.png"
    image.write_bytes(b"")
    pause = MenuItem("Pause", Job.pause, icon=str(image))
    loud = MenuCheck("Loud", True, on_change=Job.set_loud)
    off = MenuItem("Off", Job.pause, disabled=True, icon="bell")
    lines = win_desktop.rows((pause, MenuSeparator(), MenuLabel("Status"), MenuSub("More", (loud, off))))
    assert lines == (
        Row("item", "Pause", icon=str(image), entry=pause),
        Row("separator"),
        Row("label", "Status", enabled=False),
        Row("sub", "More", rows=(Row("check", "Loud", checked=True, entry=loud), Row("item", "Off", False, entry=off))),
    )


def test_only_images_system_drawing_reads_are_icons(tmp_path):
    assert win_desktop.icon_file(str(tmp_path / "a.ICO")) == str(tmp_path / "a.ICO")
    assert win_desktop.icon_file(str(tmp_path / "a.svg")) is None
    assert win_desktop.icon_file("bell") is None
    assert win_desktop.icon_file(None) is None


def test_the_tooltip_is_cut_to_what_windows_accepts():
    assert win_desktop.tip("x" * desktop.TOOLTIP_MAX) == "x" * win_desktop.TEXT_MAX


def test_a_balloon_without_text_shows_the_title_as_its_text():
    assert win_desktop.balloon_texts("Done", "12 files") == ("Done", "12 files")
    assert win_desktop.balloon_texts("Done", "") == ("", "Done")


def test_the_net_namespaces_refuse_to_load_outside_windows(monkeypatch):
    monkeypatch.setattr(win_desktop.sys, "platform", "linux")
    with pytest.raises(OSError, match="only on Windows"):
        win_desktop._net()


def form(icon: str) -> Any:
    """A window: what is sent to it runs at once, and nothing can be sent once it closed."""

    def send(action: Any) -> None:
        if window.IsDisposed:
            raise RuntimeError("no window handle")
        action()

    window = SimpleNamespace(Icon=icon, IsDisposed=False, BeginInvoke=send)
    return window


def host_on(monkeypatch: pytest.MonkeyPatch, *windows: Any) -> win_desktop.WinDesktop:
    """The host bound to the first of the app's `windows`."""
    forms = SimpleNamespace(Application=SimpleNamespace(OpenForms=windows))
    monkeypatch.setattr(win_desktop, "_net", lambda: (SimpleNamespace(Action=lambda fn: fn), None, forms))
    return win_desktop.WinDesktop(windows[0], headless=False)


def test_another_window_takes_over_when_the_one_that_notified_first_closes(monkeypatch):
    extra, main = form("extra.ico"), form("main.ico")
    host, ran = host_on(monkeypatch, extra, main), []
    extra.IsDisposed = True
    assert host._icon(None) == "main.ico"
    host.run(lambda: ran.append("click"))
    assert ran == ["click"]


def test_nothing_runs_nor_raises_once_the_last_window_closed(monkeypatch):
    main = form("main.ico")
    host = host_on(monkeypatch, main)
    main.IsDisposed = True
    host.run(lambda: pytest.fail("there is no window to run it on"))


def transport_on(monkeypatch: pytest.MonkeyPatch, platform: str) -> NativeTransport:
    monkeypatch.setattr(native.sys, "platform", platform)
    transport = NativeTransport()
    transport.win = cast(Any, SimpleNamespace(native="form"))
    return transport


def test_windows_gets_the_winforms_host(monkeypatch):
    calls: list[Any] = []
    monkeypatch.setattr(win_desktop, "get", lambda form, *, headless: calls.append((form, headless)) or "host")
    assert transport_on(monkeypatch, "win32").desktop_host() == "host"
    assert calls == [("form", False)]


def test_macos_has_no_tray_and_says_so(monkeypatch, caplog):
    session = SimpleNamespace(tray_on=None)
    tray = desktop.Tray("bell")
    transport_on(monkeypatch, "darwin").set_tray(cast(Any, session), tray, ())
    assert session.tray_on is False
    assert desktop.TRAY_UNSUPPORTED in caplog.text


def test_a_headless_run_records_the_notification_on_every_platform(monkeypatch):
    transport = transport_on(monkeypatch, "win32")
    transport.headless = True
    monkeypatch.setattr(win_desktop, "get", lambda *a, **k: pytest.fail("a headless run must not reach the host"))
    note = desktop.Notice("Done", "", None, None)
    transport.notify(cast(Any, SimpleNamespace()), note, None)
    assert transport.notifications == [note]
