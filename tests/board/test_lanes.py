"""Kanban swimlanes: second grouping level, moves, adds and validation."""

from typing import Any, cast

import pytest

from ardor import (
    App,
    Kanban,
    KanbanCard,
    KanbanCell,
    KanbanColumn,
    KanbanLane,
    KanbanLaneMove,
    KanbanMove,
    State,
    Text,
)
from ardor.testing import Tester

LANES = (KanbanLane("high", "High"), KanbanLane("low", "Low"))
COLUMNS = (
    KanbanColumn(
        "todo",
        "To do",
        (
            KanbanCard("a", "A", lane="high"),
            KanbanCard("b", "B", lane="high"),
            KanbanCard("c", "C", lane="low"),
        ),
    ),
    KanbanColumn("done", "Done", (KanbanCard("d", "D", lane="low"),)),
)


def ids(columns) -> dict[str, dict[str, list[str]]]:
    return {col.id: {lane.id: [k.id for k in col.cards if k.lane == lane.id] for lane in LANES} for col in columns}


class Board(State):
    columns: tuple[KanbanColumn, ...] = COLUMNS
    moved: tuple = ()
    added: tuple = ()

    def move(self, move: KanbanLaneMove) -> None:
        self.columns = move.apply(self.columns)
        self.moved = (*self.moved, tuple(move))

    def add(self, cell: KanbanCell) -> None:
        self.added = (*self.added, cell)


def view(s: Board):
    yield Kanban(s.columns, lanes=LANES, on_move=Board.move, on_add=Board.add, key="kb")
    yield Text(s.added[-1].column if s.added else "", key="added")


def make_tester() -> Tester:
    return Tester(App(Board(), view))


def test_lanes_render_in_props_and_cards_carry_lane():
    t = make_tester()
    props = t.find("kb").props
    assert props["lanes"] == [{"id": "high", "title": "High"}, {"id": "low", "title": "Low"}]
    assert [card["lane"] for card in props["columns"][0]["cards"]] == ["high", "high", "low"]
    assert props["columns"][0]["cards"][0]["id"] == "a"


def test_lane_move_within_cell_across_column_and_across_lane():
    t = make_tester()
    t.send("kb", "move", ["b", "todo", "high", 0])
    assert ids(t.state.columns)["todo"]["high"] == ["b", "a"]
    assert t.state.moved[-1] == (COLUMNS[0].cards[1], "todo", "high", 0)
    # to another lane in the same column
    t.send("kb", "move", ["a", "todo", "low", 1])
    assert ids(t.state.columns)["todo"]["low"] == ["c", "a"]
    assert t.state.columns[0].cards[1].lane == "low"
    # to another column and lane
    t.send("kb", "move", ["c", "done", "low", 0])
    assert ids(t.state.columns)["done"]["low"] == ["c", "d"]
    assert next(c for c in t.state.columns[0].cards if c.id == "a").lane == "low"


def test_lane_move_keeps_hidden_cards_position_consistently():
    lanes = (KanbanLane("x", "X"),)
    cols = (
        KanbanColumn(
            "a",
            "A",
            (KanbanCard("1", "One", lane="x"), KanbanCard("2", "Two", lane="x"), KanbanCard("3", "Three", lane="x")),
        ),
        KanbanColumn("b", "B"),
    )
    seen = []

    class Hidden(State):
        def move(self, move: KanbanLaneMove) -> None:
            seen.append(move)

    t = Tester(
        App(
            Hidden(),
            lambda s: Kanban(
                cols,
                lanes=lanes,
                on_move=Hidden.move,
                filter=lambda card: card.id != "2",
                key="kb",
            ),
        )
    )
    # visible order is 1, 3; moving 3 to position 0 puts it before 1 but after hidden 2 stays before 3? index maps
    t.send("kb", "move", ["3", "a", "x", 0])
    assert len(seen) == 1
    applied = seen[0].apply(cols)
    assert [c.id for c in applied[0].cards] == ["3", "1", "2"]
    # hidden card cannot be moved
    t.send("kb", "move", ["2", "a", "x", 0])
    assert len(seen) == 1


@pytest.mark.parametrize(
    "bad",
    [
        ["a", "todo", "high"],  # wrong shape (3 fields)
        ["a", "todo", "high", 3],
        ["a", "todo", "nope", 0],
        ["a", "nope", "high", 0],
        ["nope", "todo", "high", 0],
        ["a", "todo", "high", -1],
        ["a", "todo", "high", True],
        ["a", "todo", "high", "0"],
        "a",
        None,
    ],
)
def test_bad_lane_move_is_refused(bad):
    t = make_tester()
    t.send("kb", "move", bad)
    assert t.state.moved == ()
    assert ids(t.state.columns) == ids(COLUMNS)


def test_without_on_move_lanes_are_read_only_and_add_gives_cell():
    t = make_tester()
    t.send("kb", "add", ["done", "high"])
    assert t.state.added == (KanbanCell("done", "high"),)
    assert t.find("kb").props["columns"][1]["cards"][0]["lane"] == "low"
    t.send("kb", "add", ["done", "nope"])
    t.send("kb", "add", "done")
    assert t.state.added == (KanbanCell("done", "high"),)
    ro = Tester(App(State(), lambda s: Kanban(COLUMNS, lanes=LANES, on_add=None, key="kb")))
    with pytest.raises(LookupError):
        ro.send("kb", "move", ["a", "done", "high", 0])


def test_lane_board_validation():
    with pytest.raises(ValueError, match="unknown lane"):
        Kanban(COLUMNS, lanes=(KanbanLane("high", "High"),))
    with pytest.raises(ValueError, match="no lanes"):
        Kanban((KanbanColumn("a", "A", (KanbanCard("1", "One", lane="high"),)),))
    with pytest.raises(ValueError, match="unique"):
        Kanban(COLUMNS, lanes=(KanbanLane("high", "High"), KanbanLane("high", "Again")))
    with pytest.raises(ValueError, match="KanbanLane"):
        Kanban(COLUMNS[:1], lanes=cast(Any, (KanbanLane("high", "High"), "low")))


def test_no_lanes_still_uses_kanban_move():
    got = []

    class Plain(State):
        def move(self, move: KanbanMove) -> None:
            got.append(move)

    cols = (KanbanColumn("a", "A", (KanbanCard("1", "One"),)), KanbanColumn("b", "B"))
    t = Tester(App(Plain(), lambda s: Kanban(cols, on_move=Plain.move, key="kb")))
    t.send("kb", "move", ["1", "b", 0])
    assert got == [KanbanMove(cols[0].cards[0], "b", 0)]
    t.send("kb", "move", ["1", "b", 1])
    assert len(got) == 1
