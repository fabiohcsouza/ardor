"""`Workspace(empty=)`: a text, or a component shown while no document is open."""

from __future__ import annotations

from ardor import App, Button, State, Text, Workspace, WorkspaceLayout, WorkspacePane, WorkspaceTab
from ardor.testing import Tester, iter_nodes

OPEN = WorkspaceLayout(WorkspacePane(("a",), "a"))
TABS = (WorkspaceTab("a", "A"),)


class Home(State):
    layout: WorkspaceLayout = WorkspaceLayout(None)
    hits: int = 0

    def hit(self) -> None:
        self.hits += 1

    def open(self) -> None:
        self.layout = OPEN

    def close(self) -> None:
        self.layout = WorkspaceLayout(None)


def view(s: Home):
    start = Button(f"Start {s.hits}", on_click=Home.hit, key="start")
    yield Workspace(s.layout, Text("a", key="a"), tabs=TABS, on_change=None, empty=start, key="ws")
    yield Button("Open", on_click=Home.open, key="open")
    yield Button("Close", on_click=Home.close, key="close")


def kinds(t: Tester) -> list[str]:
    return [n.kind for n in iter_nodes(t.find("ws"))]


def test_a_component_is_the_child_of_an_empty_workspace_and_works():
    t = Tester(App(Home(), view))
    assert kinds(t) == ["workspace", "workspace-empty", "button"]
    assert "empty" not in t.find("ws").props
    t.click("start")
    assert t.find("start").props["text"] == "Start 1"


def test_it_is_not_built_while_documents_are_open_and_comes_back():
    t = Tester(App(Home(), view))
    t.click("open")
    assert "workspace-empty" not in kinds(t)
    assert "button" not in kinds(t)
    t.click("close")
    assert kinds(t) == ["workspace", "workspace-empty", "button"]


def test_a_text_stays_a_prop():
    ws = Workspace(WorkspaceLayout(None), empty="Nothing here")
    assert ws.props["empty"] == "Nothing here"
    assert ws.children == []
