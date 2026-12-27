"""The Windows toasts: what is sent to Windows, and what each answer of Windows does. Nothing real is shown."""

from types import SimpleNamespace
from typing import Any, cast
from xml.parsers import expat

import pytest

from ardor import desktop
from ardor.transport.windows import desktop as win_desktop
from ardor.transport.windows import toast as win_toast


def answer(_state: Any) -> None: ...
def decline(_state: Any) -> None: ...
def opened(_state: Any) -> None: ...
def told(_state: Any, _shown: str) -> None: ...


CALL = (("Answer", answer), ("Decline", decline))


def note(title: str = "Ana", text: str = "", icon: str | None = None, key: str | None = None, **more: Any) -> Any:
    return desktop.Notice(title, text, icon, key, told, **more)


class Parsed:
    """The toast as an XML parser reads it, which refuses what Windows refuses."""

    def __init__(self, sent: desktop.Notice) -> None:
        self.tags: list[tuple[str, dict[str, str]]] = []
        self.texts: list[str] = []
        parser = expat.ParserCreate()
        parser.buffer_text = True
        parser.StartElementHandler = lambda tag, attrs: self.tags.append((tag, attrs))
        parser.CharacterDataHandler = self.texts.append
        parser.Parse(win_toast.toast_xml(sent).encode(), True)

    def all(self, tag: str) -> list[dict[str, str]]:
        return [attrs for name, attrs in self.tags if name == tag]


# ---------------------------------------------------------------- what is sent


def test_the_texts_of_the_app_stay_texts():
    title, text, label = "<&\"'> \U0001f600 </text>", "a <b>bold</b> & more", "\"'<&>"
    toast = Parsed(note(title, text, actions=((label, answer),)))
    assert toast.texts == [title, text]
    assert [a["content"] for a in toast.all("action")] == [label]


@pytest.mark.parametrize("illegal", ["\x00", "\x01", "\x1b", "\ud800", "\ufffe", "\uffff"])
def test_a_character_xml_cannot_write_is_left_out(illegal):
    toast = Parsed(note(f"a{illegal}b", actions=((f"c{illegal}d", answer),)))
    assert toast.texts == ["ab"]
    assert toast.all("action")[0]["content"] == "cd"


def test_each_button_carries_its_number():
    assert Parsed(note(actions=CALL)).all("action") == [
        {"content": "Answer", "arguments": "0"},
        {"content": "Decline", "arguments": "1"},
    ]


def test_only_the_buttons_windows_accepts_are_sent():
    toast = Parsed(note(actions=tuple((letter, answer) for letter in "abcdef")))
    assert [a["content"] for a in toast.all("action")] == list("abcde")


def test_a_toast_that_stays_is_a_reminder_with_a_button():
    assert Parsed(note()).all("toast") == [{}]
    assert Parsed(note()).all("action") == []
    alone = Parsed(note(stay=True))
    assert alone.all("toast") == [{"scenario": "reminder"}]
    assert [a["activationType"] for a in alone.all("action")] == ["system"]
    assert [a["content"] for a in Parsed(note(stay=True, actions=CALL)).all("action")] == ["Answer", "Decline"]


def test_only_an_image_windows_draws_goes_in_the_toast(tmp_path):
    image = tmp_path / "a & b#1.png"
    assert [i["src"] for i in Parsed(note(icon=str(image))).all("image")] == [image.as_uri()]
    assert Parsed(note(icon=str(tmp_path / "a.svg"))).all("image") == []
    assert Parsed(note(icon="bell")).all("image") == []


def test_the_id_of_the_app_is_one_registry_key_of_a_size_windows_takes():
    assert win_toast.app_id("Phone & Co") == win_toast.app_id("Phone & Co") == "ardor.Phone-Co"
    assert "\\" not in win_toast.app_id("..\\..\\Run")
    assert len(win_toast.app_id("x" * 500)) <= 128


def test_toasts_refuse_to_load_outside_windows(monkeypatch):
    monkeypatch.setattr(win_toast.sys, "platform", "linux")
    win_toast.winrt.cache_clear()
    with pytest.raises(OSError, match="only on Windows"):
        win_toast.winrt()
    with pytest.raises(OSError, match="only on Windows"):
        win_toast.register("Phone", None)


# ---------------------------------------------------------------- what the answers of Windows do


class Windows:
    """The notifier and the toasts, as `Toasts` sees them."""

    def __init__(self) -> None:
        self.sent: list[Any] = []
        self.on_screen: list[Any] = []
        self.refuses = False
        self.notifier = SimpleNamespace(Show=self.show, Hide=self.on_screen.remove)

    def make(self, xml: str, activated: Any, failed: Any) -> Any:
        if self.refuses:
            raise OSError("no toasts here")
        return SimpleNamespace(xml=xml, click=activated, fail=failed)

    def show(self, toast: Any) -> None:
        self.sent.append(toast)
        self.on_screen.append(toast)


class FakeSession:
    app = SimpleNamespace(title="Phone", icon=None)

    def __init__(self) -> None:
        self.ran: list[Any] = []
        self.results: list[str] = []
        self.toasts: list[str] = []

    def post(self, handler: Any, data: Any, _target: Any) -> None:
        if handler is told:
            self.results.append(data)
        else:
            self.ran.append(handler)

    def submit(self, _fn: Any, title: str, _text: Any) -> None:
        self.toasts.append(title)

    def notify(self, *_: Any) -> None: ...


class FakeTimer:
    """The wait for Windows to refuse a toast; `end()` is its end."""

    waiting: list[FakeTimer]

    def __init__(self, _seconds: float, fn: Any, args: tuple[Any, ...]) -> None:
        self.end = lambda: fn(*args)
        FakeTimer.waiting.append(self)

    def start(self) -> None: ...


@pytest.fixture
def windows(monkeypatch) -> Windows:
    fake = Windows()
    FakeTimer.waiting = []
    monkeypatch.setattr(win_toast, "winrt", lambda: win_toast.WinRT(lambda app_id: fake.notifier, fake.make))
    monkeypatch.setattr(win_toast, "register", lambda title, icon: title)
    monkeypatch.setattr(win_toast, "Timer", FakeTimer)
    return fake


class Host(win_desktop.WinDesktop):
    """The host without a UI thread nor .NET: `balloons` has the titles that fell back to one."""

    def __init__(self) -> None:
        super().__init__(None, headless=False)
        self.balloons: list[str] = []

    def run(self, fn: Any) -> None:
        fn()

    def _hook_exit(self) -> None: ...

    def _balloon(self, note: desktop.Notice, click: Any) -> None:
        self.balloons.append(note.title)


def send(host: Host, sent: desktop.Notice, on_click: Any = None) -> FakeSession:
    session = cast("Any", FakeSession())
    host.notify(session, sent, desktop.click_handler(session, on_click))
    return session


@pytest.mark.parametrize(("argument", "handler"), [("0", answer), ("1", decline), ("", opened)])
def test_a_click_runs_its_own_handler_once_and_ends_the_toast(windows, argument, handler):
    session = send(Host(), note(actions=CALL), opened)
    toast = windows.sent[0]
    toast.click(argument)
    toast.click(argument)
    toast.click("0")
    assert session.ran == [handler]
    assert windows.on_screen == []


def test_the_toast_without_on_click_ends_and_runs_nothing(windows):
    session = send(Host(), note(actions=CALL))
    windows.sent[0].click("")
    assert session.ran == []
    assert windows.on_screen == []


def test_the_same_key_replaces_the_toast_and_its_buttons(windows):
    host = Host()
    first = send(host, note(key="call", actions=CALL))
    send(host, note("Missed call", key="call"))
    send(host, note("Backup done", key="other"))
    old, new, other = windows.sent
    assert windows.on_screen == [new, other]
    old.click("0")
    assert first.ran == []


def test_dismiss_takes_away_the_toast_of_the_key_once(windows):
    host = Host()
    session = send(host, note(key="call", actions=CALL))
    send(host, note("Backup done"))
    host.dismiss("call")
    host.dismiss("call")
    host.dismiss("never")
    assert windows.on_screen == [windows.sent[1]]
    windows.sent[0].click("0")
    assert session.ran == []


def test_nothing_outlives_the_app(windows):
    host = Host()
    send(host, note(key="call", stay=True, actions=CALL))
    send(host, note("Backup done"))
    host.dispose()
    assert windows.on_screen == []


def test_the_oldest_toast_leaves_when_there_are_too_many(windows, monkeypatch):
    monkeypatch.setattr(win_toast, "KEPT", 2)
    host = Host()
    for title in "abc":
        send(host, note(title))
    assert windows.on_screen == windows.sent[1:]


def test_a_shown_toast_is_reported_as_system_once_windows_had_time_to_refuse(windows):
    session = send(Host(), note())
    assert session.results == []
    FakeTimer.waiting[0].end()
    assert session.results == ["system"]
    assert session.toasts == []


def test_notifications_turned_off_in_windows_show_in_the_app_and_say_so_once(windows):
    host = Host()
    session = send(host, note(key="call"))
    windows.sent[0].fail()
    FakeTimer.waiting[0].end()
    assert session.results == ["toast"]
    assert session.toasts == ["Ana"]
    assert host.balloons == []
    assert host.toasts.alive == {}


def test_a_toast_that_cannot_be_made_becomes_a_balloon_in_its_place(windows):
    host = Host()
    send(host, note(key="call", actions=CALL))
    windows.refuses = True
    session = send(host, note("Missed call", key="call"))
    assert windows.on_screen == []
    assert host.balloons == ["Missed call"]
    assert session.results == ["system"]


def test_the_buttons_left_out_are_said_in_the_log(windows, caplog):
    send(Host(), note(actions=tuple((letter, answer) for letter in "abcdef")))
    assert "'Ana' has 6" in caplog.text
