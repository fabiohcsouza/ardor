"""BlockEditor `on_paste_view`: a view from another editor is pasted, and the app copies what is behind it."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

import pytest

from ardor import App, Block, BlockEditor, State, toast
from ardor.testing import Tester

T_DOC = (Block("t1", "paragraph", "target"), Block("v2", "view"))


class Page(State):
    doc: tuple[Block, ...] = ()
    calls: tuple[str, ...] = ()

    def got(self, blocks: tuple[Block, ...]) -> None:
        self.doc = blocks
        self.calls = (*self.calls, "change")

    def copy(self, block_id: str, new_id: str) -> None:
        self.calls = (*self.calls, f"copy:{block_id}>{new_id}")

    def paste(self, block_id: str, new_id: str, source_key: str) -> None:
        self.calls = (*self.calls, f"paste:{block_id}>{new_id}>{source_key}")
        toast(f"pasted {block_id}")


def page(b: Block) -> dict:
    return asdict(b) | {"rows": []}


def change(*, order: list[str], new: tuple[Block, ...], copies: Any = None, pastes: Any = None, n: Any = "one") -> dict:
    data: dict[str, Any] = {"order": order, "blocks": [page(b) for b in new], "n": n}
    if copies is not None:
        data["copies"] = copies
    if pastes is not None:
        data["pastes"] = pastes
    return data


# --- on_paste_view called for cross-editor paste ---


def test_on_paste_view_is_called():
    def view(s: Page):
        yield BlockEditor(s.doc, on_change=Page.got, on_copy_view=Page.copy, on_paste_view=Page.paste, key="ed")

    t = Tester(App(Page(doc=T_DOC), view))
    order = ["t1", "v2", "p1"]
    new = (Block("p1", "view"),)
    t.send("ed", "change", change(order=order, new=new, copies={"p1": "v1"}, pastes={"p1": "src"}))
    assert t.state.calls == ("paste:v1>p1>src", "change")
    assert [b.id for b in t.state.doc] == order
    assert t.toasts


def test_paste_view_handler_can_refuse():
    def fail(*_):
        raise ValueError("no")

    def view(s: Page):
        yield BlockEditor(s.doc, on_change=Page.got, on_copy_view=Page.copy, on_paste_view=fail, key="ed")

    t = Tester(App(Page(doc=T_DOC), view))
    order = ["t1", "v2", "p1"]
    new = (Block("p1", "view"),)
    t.send("ed", "change", change(order=order, new=new, copies={"p1": "v1"}, pastes={"p1": "src"}))
    assert t.state.doc == T_DOC


@pytest.mark.parametrize(
    "bad",
    [
        {},
        {"p1": 1},
        {"p1": ["src"]},
        {1: "src"},
    ],
)
def test_invalid_pastes_are_refused(bad):
    def view(s: Page):
        yield BlockEditor(s.doc, on_change=Page.got, on_copy_view=Page.copy, on_paste_view=Page.paste, key="ed")

    t = Tester(App(Page(doc=T_DOC), view))
    t.send(
        "ed",
        "change",
        change(order=["t1", "v2", "p1"], new=(Block("p1", "view"),), copies={"p1": "v1"}, pastes=bad),
    )
    assert t.state.doc == T_DOC


def test_pastes_without_copies_in_data_is_refused():
    def view(s: Page):
        yield BlockEditor(s.doc, on_change=Page.got, on_copy_view=Page.copy, on_paste_view=Page.paste, key="ed")

    t = Tester(App(Page(doc=T_DOC), view))
    t.send("ed", "change", change(order=["t1", "v2", "p1"], new=(Block("p1", "view"),), pastes={"p1": "src"}))
    assert t.state.doc == T_DOC


# --- without on_paste_view ---


def test_without_on_paste_view_paste_is_refused():
    def view(s: Page):
        yield BlockEditor(s.doc, on_change=Page.got, on_copy_view=Page.copy, key="ed")

    t = Tester(App(Page(doc=T_DOC), view))
    order = ["t1", "v2", "p1"]
    new = (Block("p1", "view"),)
    t.send("ed", "change", change(order=order, new=new, copies={"p1": "v1"}, pastes={"p1": "src"}))
    assert t.state.doc == T_DOC


def test_without_on_paste_view_view_from_same_editor_works():
    def view(s: Page):
        yield BlockEditor(s.doc, on_change=Page.got, on_copy_view=Page.copy, key="ed")

    t = Tester(App(Page(doc=T_DOC), view))
    order = ["t1", "v2", "p2"]
    new = (Block("p2", "view"),)
    t.send("ed", "change", change(order=order, new=new, copies={"p2": "v2"}))
    assert t.state.calls == ("copy:v2>p2", "change")
    assert [b.id for b in t.state.doc] == order


# --- pastes_views prop ---


def test_pastes_views_prop_is_set():
    editor = BlockEditor(T_DOC, on_change=Page.got, on_copy_view=Page.copy, on_paste_view=Page.paste)
    assert editor.props["pastes_views"] is True


def test_pastes_views_not_set_without_on_copy_view():
    editor = BlockEditor(T_DOC, on_change=Page.got, on_paste_view=Page.paste)
    assert "pastes_views" not in editor.props


def test_pastes_views_not_set_on_readonly():
    editor = BlockEditor(T_DOC, on_change=Page.got, on_copy_view=Page.copy, on_paste_view=Page.paste, readonly=True)
    assert "pastes_views" not in editor.props


# --- both copy and paste in same change ---


def test_both_copy_and_paste_handlers_called():
    def view(s: Page):
        yield BlockEditor(s.doc, on_change=Page.got, on_copy_view=Page.copy, on_paste_view=Page.paste, key="ed")

    t = Tester(App(Page(doc=T_DOC), view))
    order = ["t1", "v2", "p1", "p2"]
    new = (Block("p1", "view"), Block("p2", "view"))
    t.send("ed", "change", change(order=order, new=new, copies={"p1": "v1", "p2": "v2"}, pastes={"p1": "src"}))
    # p2 is from the same editor (source v2 is in T_DOC), p1 is from another
    assert "copy:v2>p2" in t.state.calls
    assert "paste:v1>p1>src" in t.state.calls
    assert t.state.calls[-1] == "change"
    assert [b.id for b in t.state.doc] == order
