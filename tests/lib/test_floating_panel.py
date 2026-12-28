"""A floating panel hides rather than removing its content."""

from ardor import App, Fab, FloatingPanel, Input, State
from ardor.testing import Tester


class Chat(State):
    shown: bool = False
    reply: str = ""
    close_requests: int = 0

    def toggle(self):
        self.shown = not self.shown

    def record_close(self, opened: bool):
        self.close_requests += int(not opened)


def view(s: Chat):
    yield Fab("message-circle", "Chat", key="trigger", on_click=Chat.toggle)
    with FloatingPanel(title="Chat", open=Chat.shown, anchor="trigger", key="panel"):
        yield Input(Chat.reply, key="reply")


def test_floating_panel_closes_and_reopens_with_the_same_reply():
    t = Tester(App(Chat(), view))
    assert t.find("panel").props["open"] is False
    t.click("trigger")
    assert t.find("panel").props["open"] is True
    t.type("reply", "An unfinished reply")
    t.send("panel", "close", False)
    assert t.find("panel").props["open"] is False
    assert t.find("reply").props["value"] == "An unfinished reply"
    t.click("trigger")
    assert t.state.shown
    assert t.find("reply").props["value"] == t.state.reply == "An unfinished reply"


def test_floating_panel_close_handler_replaces_the_automatic_write():
    def controlled(s: Chat):
        yield FloatingPanel(open=Chat.shown, on_close=Chat.record_close, key="panel")

    t = Tester(App(Chat(shown=True), controlled))
    t.send("panel", "close", False)
    assert t.state.shown
    assert t.state.close_requests == 1
    t.send("panel", "close", "false")  # not a boolean: refused before the handler
    assert t.state.close_requests == 1


def test_floating_panel_without_a_binding_closes_on_the_page():
    def plain(s: Chat):
        yield FloatingPanel(open=True, key="panel")

    t = Tester(App(Chat(), plain))
    assert "close" not in t.find("panel").events  # nothing to write back: the JS hides it on its own
