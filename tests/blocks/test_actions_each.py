"""BlockEditor `actions=` as a function of the block: each block has its own entries."""

from dataclasses import replace

import pytest

from ardor import App, Block, BlockEditor, MenuItem, State
from ardor.testing import Tester

DOC = (
    Block("a", "paragraph", "one"),
    Block("b", "paragraph", "two"),
    Block("h", "h1", "Title"),
    Block("d", "divider"),
)


def entries(block: Block):
    if block.type == "divider":
        return []
    if block.type == "h1":
        return (MenuItem("Outline", key="outline"),)
    return (MenuItem("Ask", key="ask"), MenuItem("Send", key="send", disabled=block.text == "two"))


class Doc(State):
    doc: tuple[Block, ...] = DOC
    seen: str = ""

    def got(self, blocks: tuple[Block, ...]) -> None:
        self.doc = blocks

    def act(self, block_id: str, key: object) -> None:
        self.seen = f"{block_id} {key}"


def view(s: Doc):
    yield BlockEditor(s.doc, actions=entries, on_action=Doc.act, on_change=Doc.got, key="ed")


def labels(t: Tester) -> dict[str, list[str]]:
    props = t.find("ed").props
    return {i: [e["text"] for e in props["actions_lists"][n]] for i, n in props["actions_of"].items()}


def test_each_distinct_list_goes_once_and_a_block_with_none_is_left_out():
    t = Tester(App(Doc(), view))
    props = t.find("ed").props
    assert "actions" not in props
    assert len(props["actions_lists"]) == 3
    assert labels(t) == {"a": ["Ask", "Send"], "b": ["Ask", "Send"], "h": ["Outline"]}
    assert props["actions_of"]["a"] != props["actions_of"]["b"]  # one has Send disabled
    same = Tester(App(Doc(doc=(DOC[0], replace(DOC[0], id="c"))), view)).find("ed").props
    assert len(same["actions_lists"]) == 1
    assert same["actions_of"] == {"a": 0, "c": 0}


def test_a_plain_list_keeps_the_same_props():
    props = BlockEditor(DOC, actions=[MenuItem("Ask", key="ask")], on_action=Doc.act).props
    assert [e["text"] for e in props["actions"]] == ["Ask"]
    assert "actions_of" not in props
    assert "actions_lists" not in props


@pytest.mark.parametrize(
    ("pick", "seen"),
    [
        (["a", "send"], "a send"),
        (["h", "outline"], "h outline"),
        (["h", "ask"], ""),  # an entry of another block
        (["b", "send"], ""),  # disabled in this one
        (["d", "ask"], ""),
        (["new", "ask"], ""),  # Python has not rendered it
    ],
)
def test_a_pick_is_checked_against_the_entries_of_that_block(pick, seen):
    t = Tester(App(Doc(), view))
    t.send("ed", "action", pick)
    assert t.state.seen == seen


def test_the_entries_follow_a_block_whose_text_or_type_changes():
    t = Tester(App(Doc(), view))
    t.send("ed", "change", {"order": None, "blocks": [{"id": "a", "text": "two"}]})
    assert t.find("ed").props["actions_of"]["a"] == t.find("ed").props["actions_of"]["b"]
    t.send("ed", "change", {"order": None, "blocks": [{"id": "a", "type": "h1"}]})
    assert labels(t)["a"] == ["Outline"]
    t.send("ed", "action", ["a", "outline"])
    assert t.state.seen == "a outline"


def test_a_function_needs_on_action_and_its_entries_are_checked():
    with pytest.raises(ValueError, match="needs on_action"):
        BlockEditor(DOC, actions=lambda block: [])
    with pytest.raises(TypeError, match="no on_click"):
        BlockEditor(DOC, actions=lambda block: [MenuItem("x", on_click=Doc.got)], on_action=Doc.act)
