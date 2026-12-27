"""BlockEditor `on_copy_view`: the page duplicates and pastes view blocks, and the app copies what is behind them."""

from __future__ import annotations

from dataclasses import asdict, replace
from typing import Any

import pytest

from ardor import App, Block, BlockEditor, State, Text, toast
from ardor.components.blocks.wire import block_json
from ardor.testing import Tester

DOC = (Block("a", "paragraph", "before"), Block("v1", "view"), Block("v2", "view"), Block("b", "paragraph", "after"))
ORDER = [b.id for b in DOC]


class Doc(State):
    doc: tuple[Block, ...] = DOC
    calls: tuple[str, ...] = ()
    changes: int = 0
    broken: bool = False

    def got(self, blocks: tuple[Block, ...]) -> None:
        self.doc = blocks
        self.changes += 1
        self.calls = (*self.calls, "change")

    def copy(self, block_id: str, new_id: str) -> None:
        self.calls = (*self.calls, f"{block_id}>{new_id}")
        if self.broken:
            raise RuntimeError("no disk")

    def stored(self, changes: list) -> None:
        self.calls = (*self.calls, "blocks")

    def repair(self) -> None:
        self.broken = False


def children(s: Doc):
    return [Text(f"chart {b.id}", key=b.id) for b in s.doc if b.type == "view"]


def view(s: Doc):
    yield BlockEditor(s.doc, *children(s), on_change=Doc.got, on_copy_view=Doc.copy, key="ed")


def both(s: Doc):
    yield BlockEditor(s.doc, *children(s), on_change=Doc.got, on_blocks=Doc.stored, on_copy_view=Doc.copy, key="ed")


def events_only(s: Doc):
    yield BlockEditor(s.doc, *children(s), on_blocks=Doc.stored, on_copy_view=Doc.copy, key="ed")


def page(block: Block) -> dict:
    """A new block as the page sends it: every field."""
    return asdict(block) | {"rows": []}


def app(of=view, **state) -> Tester[Doc]:
    return Tester(App(Doc(**state), of))


def change(order: list[str], *new: Block, copies: Any = None, **extra) -> dict:
    """The page's message: the order, the new blocks whole and where each new view comes from."""
    data = {"order": order, "blocks": [page(b) for b in new], "gone": [i for i in ORDER if i not in order]}
    return data | ({} if copies is None else {"copies": copies}) | extra


DUP = change([*ORDER, "n1"], Block("n1", "view"), copies={"n1": "v1"}, n="one")


def ids(t: Tester) -> list[str]:
    return [b.id for b in t.state.doc]


def test_the_handler_runs_before_on_change_and_the_render_draws_the_new_child():
    t = app()
    t.send("ed", "change", DUP)
    assert t.state.calls == ("v1>n1", "change")
    assert ids(t) == [*ORDER, "n1"]
    assert [c.key for c in t.find("ed").children] == ["v1", "v2", "n1"]


def test_one_call_for_each_new_view_in_the_order_of_the_document():
    t = app()
    order = [*ORDER, "n2", "p", "n1"]
    new = (Block("n2", "view"), Block("p", "paragraph", "x"), Block("n1", "view"))
    t.send("ed", "change", change(order, *new, copies={"n1": "v1", "n2": "v2"}))
    assert t.state.calls == ("v2>n2", "v1>n1", "change")


def test_a_view_cut_before_can_be_pasted():
    t = app()
    t.send("ed", "change", change(["a", "v2", "b"]))
    t.send("ed", "change", change(["a", "v2", "b", "n1"], Block("n1", "view"), copies={"n1": "v1"}))
    assert t.state.calls == ("change", "v1>n1", "change")
    assert ids(t) == ["a", "v2", "b", "n1"]


@pytest.mark.parametrize(
    "bad",
    [
        change([*ORDER, "n1"], Block("n1", "view")),
        change([*ORDER, "n1"], Block("n1", "view"), copies={}),
        change([*ORDER, "n1"], Block("n1", "view"), copies={"n1": "gone"}),
        change([*ORDER, "n1"], Block("n1", "view"), copies={"n1": "a"}),
        change([*ORDER, "n1"], Block("n1", "view"), copies={"n1": 1}),
        change([*ORDER, "n1"], Block("n1", "view"), copies={"n1": ["v1"]}),
        change([*ORDER, "n1"], Block("n1", "view"), copies={"n1": "v1", "x" * 65: "v1"}),
        change([*ORDER, "n1"], Block("n1", "view"), copies=[["n1", "v1"]]),
        change([*ORDER, "n1"], Block("n1", "view"), copies={f"k{i}": "v1" for i in range(2001)} | {"n1": "v1"}),
        change(ORDER, replace(Block("a", "view")), copies={"a": "v1"}),
        [*(block_json(b) for b in DOC), block_json(Block("n1", "view"))],
    ],
    ids=[
        "no field",
        "empty",
        "unknown source",
        "not a view",
        "number",
        "list",
        "long id",
        "not a dict",
        "too many",
        "a paragraph turned into one",
        "whole document",
    ],
)
def test_anything_else_is_refused(bad):
    t = app()
    t.send("ed", "change", bad)
    assert t.state.doc == DOC
    assert t.state.calls == ()


def test_without_the_handler_the_field_and_the_new_view_are_refused():
    def plain(s: Doc):
        yield BlockEditor(s.doc, *children(s), on_change=Doc.got, key="ed")

    t = app(plain)
    assert "copies_views" not in t.find("ed").props
    t.send("ed", "change", DUP)
    t.send("ed", "change", change(ORDER, copies={}))
    assert t.state.doc == DOC
    assert t.state.calls == ()


def test_the_page_is_told_only_when_it_may_edit():
    assert app().find("ed").props["copies_views"] is True
    assert "copies_views" not in BlockEditor(DOC, on_copy_view=Doc.copy, readonly=True).props


def test_a_handler_that_raises_leaves_the_change_out_and_the_next_message_tries_again():
    t = app(broken=True)
    t.send("ed", "change", DUP)
    assert t.state.doc == DOC
    assert t.state.calls == ()
    assert t.toasts
    again = app()
    again.send("ed", "change", DUP)
    assert again.state.calls == ("v1>n1", "change")


def test_with_on_blocks_and_on_change_the_handler_runs_once():
    t = app(both)
    t.send("ed", "blocks", DUP)
    t.send("ed", "change", DUP)
    assert t.state.calls == ("v1>n1", "blocks", "change")
    assert ids(t) == [*ORDER, "n1"]


def test_a_copy_that_failed_is_not_tried_again_by_the_second_event_of_the_message():
    t = app(both, broken=True)
    t.send("ed", "blocks", DUP)
    t.state.__dict__["broken"] = False  # would work now
    t.send("ed", "change", DUP)
    assert t.state.doc == DOC
    assert t.state.calls == ()
    t.send("ed", "blocks", DUP | {"n": "two"})
    assert t.state.calls == ("v1>n1", "blocks")


def test_with_on_blocks_only_a_message_sent_again_does_not_call_twice():
    t = app(events_only)
    t.send("ed", "blocks", DUP)
    t.send("ed", "blocks", DUP | {"n": "two"})
    assert t.state.calls == ("v1>n1", "blocks", "blocks")


def test_the_same_change_sent_again_does_not_call_twice():
    t = app()
    t.send("ed", "change", DUP)
    t.send("ed", "change", DUP)
    assert t.state.calls == ("v1>n1", "change", "change")


def test_undo_removes_the_copy_and_redo_brings_it_back_without_a_call():
    t = app()
    t.send("ed", "change", DUP)
    t.send("ed", "change", {"order": ORDER, "blocks": [], "gone": ["n1"]})
    assert ids(t) == ORDER
    t.send("ed", "change", DUP | {"n": "three"})
    assert ids(t) == [*ORDER, "n1"]
    assert t.state.calls.count("v1>n1") == 1


class Gallery(State):
    made: tuple[str, ...] = ()

    def copy(self, block_id: str, new_id: str) -> None:
        self.made = (*self.made, f"{block_id}>{new_id}")


class Nested(State):
    page: Doc = Doc()
    gallery: Gallery = Gallery()


def nested(s: Nested):
    yield BlockEditor(s.page.doc, *children(s.page), on_change=Doc.got, on_copy_view=Gallery.copy, key="ed")


def test_each_handler_runs_on_its_own_sub_state():
    t = Tester(App(Nested(), nested))
    t.send("ed", "change", DUP)
    assert t.state.gallery.made == ("v1>n1",)
    assert t.state.page.calls == ("change",)
    assert [b.id for b in t.state.page.doc] == [*ORDER, "n1"]


class Pages(State):
    pages: tuple[Doc, ...] = (Doc(doc=()), Doc())


class LaterDoc(Doc):
    async def later(self, blocks: tuple[Block, ...]) -> None:
        self.got(blocks)


class LaterPages(State):
    pages: tuple[LaterDoc, ...] = (LaterDoc(doc=()), LaterDoc())


@pytest.mark.parametrize("make", [Pages, LaterPages], ids=["plain", "async"])
def test_the_handlers_of_a_list_item_change_that_item(make):
    def pages(s):
        page = s.pages[1]
        then = page.later if isinstance(page, LaterDoc) else page.got
        yield BlockEditor(page.doc, *children(page), on_change=then, on_copy_view=page.copy, key="ed")

    t = Tester(App(make(), pages))
    order = [*ORDER, "n1", "n2"]
    new = (Block("n1", "view"), Block("n2", "view"))
    t.send("ed", "change", change(order, *new, copies={"n1": "v1", "n2": "v2"}))
    first, second = t.state.pages
    assert (first.doc, first.calls) == ((), ())
    assert second.calls == ("v1>n1", "v2>n2", "change")
    assert [b.id for b in second.doc] == order


def swapped(s, *_):
    s.pages = s.pages[::-1]


def put_before(s, *_):
    s.pages = (type(s.pages[0])(doc=()), *s.pages)


def replaced(s, *_):
    s.pages = (type(s.pages[0])(doc=()), s.pages[0])  # its neighbour is in its place now


def emptied(s, *_):
    s.pages = ()


@pytest.mark.parametrize("make", [Pages, LaterPages], ids=["plain", "async"])
@pytest.mark.parametrize(("copy", "at"), [(swapped, 0), (put_before, 2), (replaced, None), (emptied, None)])
def test_a_copy_that_moves_the_item_does_not_send_the_change_to_another(make, copy, at):
    def pages(s):
        if s.pages:
            page = next(p for p in s.pages if p.doc)
            then = page.later if isinstance(page, LaterDoc) else page.got
            yield BlockEditor(page.doc, *children(page), on_change=then, on_copy_view=copy, key="ed")

    t = Tester(App(make(), pages))
    before = [len(p.doc) for p in t.state.pages]
    t.send("ed", "change", DUP)
    if at is None:
        assert [len(p.doc) for p in t.state.pages] == before  # refused: the item left the list
        assert t.toasts
        return
    assert [b.id for b in t.state.pages[at].doc] == [*ORDER, "n1"]
    assert all(p.doc == () for i, p in enumerate(t.state.pages) if i != at)


def test_an_async_on_change_keeps_the_copies_and_what_they_showed():
    async def later(s: Nested, blocks: tuple[Block, ...]) -> None:
        s.page.got(blocks)

    def told(s: Nested, block_id: str, new_id: str) -> None:
        s.gallery.copy(block_id, new_id)
        toast("Copied")

    def slow(s: Nested):
        yield BlockEditor(s.page.doc, *children(s.page), on_change=later, on_copy_view=told, key="ed")

    t = Tester(App(Nested(), slow))
    t.send("ed", "change", DUP)
    assert t.state.gallery.made == ("v1>n1",)
    assert [b.id for b in t.state.page.doc] == [*ORDER, "n1"]
    assert len(t.toasts) == 1


def test_a_change_the_app_refuses_drops_the_copy_and_the_next_one_copies_again():
    def refuse(s: Doc, blocks: tuple[Block, ...]) -> None:
        if s.broken:
            raise ValueError("not now")
        s.got(blocks)

    def noted(s: Doc, block_id: str, new_id: str) -> None:
        s.calls = (*s.calls, f"{block_id}>{new_id}")

    def refusing(s: Doc):
        yield BlockEditor(s.doc, *children(s), on_change=refuse, on_copy_view=noted, key="ed")

    t = app(refusing, broken=True)
    t.send("ed", "change", DUP)
    assert (t.state.doc, t.state.calls) == (DOC, ())
    t.state.__dict__["broken"] = False
    t.send("ed", "change", DUP | {"n": "two"})
    assert t.state.calls == ("v1>n1", "change")


def test_a_bound_field_copies_too():
    def bound(s: Doc):
        yield BlockEditor(Doc.doc, *children(s), on_copy_view=Doc.copy, key="ed")

    t = app(bound)
    t.send("ed", "change", DUP)
    assert t.state.calls == ("v1>n1",)
    assert ids(t) == [*ORDER, "n1"]


def test_on_copy_view_is_a_plain_function():
    async def later(state: Doc, block_id: str, new_id: str) -> None: ...

    with pytest.raises(TypeError, match="on_copy_view"):
        BlockEditor(DOC, on_change=Doc.got, on_copy_view=later)


def test_a_copy_in_an_outer_list_does_not_send_the_change_to_another_book():
    class Book(State):
        pages: tuple[Doc, ...] = ()

    class Shelf(State):
        books: tuple[Book, ...] = (Book((Doc(doc=()),)), Book((Doc(),)))

    def copy(s, *_):  # a book in front, and the page itself edited
        first, second = s.books
        s.books = (Book((Doc(doc=()),)), first, second.set(pages=(second.pages[0].set(doc=DOC[:1]),)))

    def shelf(s):
        page = s.books[1].pages[0]
        yield BlockEditor(page.doc, *children(page), on_change=page.got, on_copy_view=copy, key="ed")

    t = Tester(App(Shelf(), shelf))
    was = t.state
    t.send("ed", "change", DUP)
    assert t.state == was
    assert t.toasts


def test_a_function_that_returns_a_coroutine_is_refused():
    async def later(*_): ...

    t = Tester(
        App(
            Pages(),
            lambda s: BlockEditor(
                s.pages[1].doc,
                *children(s.pages[1]),
                on_change=s.pages[1].got,
                on_copy_view=lambda *a: later(*a),
                key="ed",
            ),
        )
    )
    was = t.state
    t.send("ed", "change", DUP)
    assert t.state == was
    assert t.toasts


def test_a_root_copy_handler_may_return_the_new_state():
    t = Tester(
        App(
            Doc(),
            lambda s: BlockEditor(
                s.doc,
                *children(s),
                on_change=Doc.got,
                on_copy_view=lambda s, old, new: s.set(calls=(*s.calls, f"{old}>{new}")),
                key="ed",
            ),
        )
    )
    t.send("ed", "change", DUP)
    assert t.state.calls == ("v1>n1", "change")
    assert "n1" in ids(t)


def test_a_copy_that_keeps_the_old_page_does_not_take_the_change():
    class Kept(State):
        history: tuple[Doc, ...] = ()
        pages: tuple[Doc, ...] = (Doc(doc=()), Doc())

        def copy(self, *_: str) -> None:
            self.history = (self.pages[1],)
            self.pages = (self.pages[0], self.pages[1].set(calls=("copied",)))

    t = Tester(
        App(
            Kept(),
            lambda s: BlockEditor(
                s.pages[1].doc, *children(s.pages[1]), on_change=s.pages[1].got, on_copy_view=Kept.copy, key="ed"
            ),
        )
    )
    t.send("ed", "change", DUP)
    assert [b.id for b in t.state.pages[1].doc] == [*ORDER, "n1"]
    assert t.state.pages[1].calls == ("copied", "change")
    assert t.state.history[0].doc == DOC
