"""DataView tables: row moves while stable; boards with swimlanes."""

import pytest

from ardor import (
    App,
    DataField,
    DataFilter,
    DataQuery,
    DataView,
    GridRowMove,
    RowChange,
    State,
    ViewSpec,
)
from ardor.testing import Tester

ROWS = (
    {"id": 1, "title": "One", "status": "To do", "priority": "High"},
    {"id": 2, "title": "Two", "status": "Done", "priority": "Low"},
    {"id": 3, "title": "Three", "status": "To do", "priority": None},
)
FIELDS = (
    DataField("title"),
    DataField("status", type="select", options=("To do", "Doing", "Done")),
    DataField("priority", type="select", options=("High", "Low")),
)


class Board(State):
    rows: tuple[dict, ...] = ROWS
    query: DataQuery = DataQuery()
    moves: tuple[GridRowMove, ...] = ()
    changes: tuple[RowChange, ...] = ()
    added: tuple[dict, ...] = ()

    def change(self, change: RowChange) -> None:
        self.rows = change.apply(self.rows)
        self.changes = (*self.changes, change)

    def move(self, move: GridRowMove) -> None:
        self.rows = move.apply(self.rows)
        self.moves = (*self.moves, move)

    def add(self, defaults: dict) -> None:
        self.added = (*self.added, defaults)


BOARD = ViewSpec("board", group_by="status", swimlane_by="priority")
TABLE = ViewSpec("table")


def make_tester(views=(TABLE, BOARD), query=None, fields=FIELDS, state=None) -> Tester:
    bound = query is None

    def view(s):
        yield DataView(
            s.rows,
            fields,
            views=views,
            view=views[0].kind,
            query=Board.query if bound else query,
            on_change=Board.change,
            on_row_move=Board.move,
            on_add=Board.add,
            key="dv",
        )

    return Tester(App(state or Board(), view))


# ---------------------------------------------------------------- ViewSpec


@pytest.mark.parametrize(
    ("spec", "match"),
    [
        (ViewSpec("list", swimlane_by="priority"), "for board views"),
        (ViewSpec("board", group_by="status", swimlane_by="status"), "different field"),
        (ViewSpec("board", group_by="status", swimlane_by="title"), "cannot swimlane"),
        (ViewSpec("board", group_by="status", swimlane_by="nope"), "unknown field"),
    ],
)
def test_swimlane_by_is_checked(spec, match):
    with pytest.raises(ValueError, match=match):
        DataView(ROWS, FIELDS, views=(spec,), on_add=Board.add)


# ---------------------------------------------------------------- board


def board_props(t: Tester) -> dict:
    return t.find("dv-board").props


def test_board_has_lanes_cards_and_move_changes_both_fields():
    t = make_tester(views=(BOARD,))
    props = board_props(t)
    assert props["lanes"] == [
        {"id": "High", "title": "High"},
        {"id": "Low", "title": "Low"},
        {"id": "", "title": "No priority"},
    ]
    cards = {card["id"]: card for col in props["columns"] for card in col["cards"]}
    assert cards["1"]["lane"] == "High"
    assert cards["3"]["lane"] == ""
    t.send("dv-board", "move", ["1", "Done", "Low", 0])
    assert (t.state.rows[0]["status"], t.state.rows[0]["priority"]) == ("Done", "Low")
    assert t.state.changes[-1].row == 1
    assert [c.field for c in t.state.changes[-1].cells] == ["status", "priority"]
    assert {card["id"]: card["lane"] for card in board_props(t)["columns"][2]["cards"]}["1"] == "Low"
    # moving only within a lane changes the column field (same lane, no lane change)
    before = t.state.changes[-1]
    t.send("dv-board", "move", ["2", "To do", "Low", 0])
    assert (t.state.rows[1]["status"], t.state.rows[1]["priority"]) == ("To do", "Low")
    assert before is not t.state.changes[-1]


def test_board_add_in_a_lane_gets_both_defaults():
    t = make_tester(views=(BOARD,))
    t.send("dv-board", "add", ["Done", "High"])
    assert t.state.added[-1] == {"status": "Done", "priority": "High"}
    t.send("dv-board", "add", ["To do", ""])
    assert t.state.added[-1] == {"status": "To do", "priority": None}
    t.send("dv-board", "add", ["Done", "Nope"])
    t.send("dv-board", "add", ["Nope", "High"])
    assert len(t.state.added) == 2


def test_board_group_options_leave_out_the_swimlane_field_and_ignore_it_in_the_query():
    t = make_tester(views=(BOARD,))
    assert [o["value"] for o in t.find("dv-group").props["options"]] == ["status"]
    assert t.find("dv-group").props["value"] == "status"
    t.send("dv-group", "change", "priority")
    assert t.state.query.group == ""

    saved = make_tester(views=(BOARD,), state=Board(query=DataQuery(group="priority")))
    props = board_props(saved)
    assert [c["title"] for c in props["columns"]] == ["To do", "Doing", "Done", "No status"]
    assert [lane["title"] for lane in props["lanes"]] == ["High", "Low", "No priority"]
    assert saved.find("dv-group").props["value"] == "status"


def test_board_lanes_are_read_only_when_the_lane_field_cannot_edit():
    fields = (
        DataField("title"),
        DataField("status", type="select", options=("To do", "Done")),
        DataField("priority", type="select", options=("High", "Low"), editable=False),
    )
    t = make_tester(views=(BOARD,), fields=fields)
    assert "movable" not in board_props(t)
    with pytest.raises(LookupError):
        t.send("dv-board", "move", ["1", "Done", "Low", 0])


# ---------------------------------------------------------------- table row moves


def test_table_row_move_reorders_rows_when_unsorted_and_unfiltered():
    t = make_tester()
    assert t.find("dv-table").props["row_movable"] is True
    t.send("dv-table", "row_move", [3, 0])
    assert [r["id"] for r in t.state.rows] == [3, 1, 2]
    assert t.state.moves[-1] == GridRowMove(3, 0)
    assert [r["id"] for r in t.find("dv-table").props["rows"]] == [3, 1, 2]


@pytest.mark.parametrize(
    "query",
    [
        DataQuery(search="Two"),
        DataQuery(filters=(DataFilter("status", "eq", "To do"),)),
        DataQuery(sort="title"),
    ],
)
def test_table_row_move_is_off_while_sorted_or_filtered(query):
    t = make_tester(query=query)
    assert "row_movable" not in t.find("dv-table").props
    with pytest.raises(LookupError):
        t.send("dv-table", "row_move", [3, 0])
    assert [r["id"] for r in t.state.rows] == [1, 2, 3]


def test_table_row_move_turns_off_when_the_toolbar_filters_and_back_on():
    t = make_tester()
    t.send("dv-table", "row_move", [3, 0])
    t.send("dv-search", "change", "One")
    assert "row_movable" not in t.find("dv-table").props
    t.send("dv-search", "change", "")
    assert t.find("dv-table").props["row_movable"] is True
    t.send("dv-table", "row_move", [2, 0])
    assert [r["id"] for r in t.state.rows] == [2, 3, 1]


def test_table_row_move_applies_with_a_custom_row_key():
    class Skus(State):
        rows: tuple = ({"sku": "A", "title": "One"}, {"sku": "B", "title": "Two"})
        moves: tuple = ()

        def move(self, move: GridRowMove) -> None:
            self.rows = move.apply(self.rows, key="sku")
            self.moves = (*self.moves, move)

    def view(s):
        yield DataView(
            s.rows,
            (DataField("title"),),
            views=(ViewSpec("table"),),
            row_key="sku",
            on_row_move=Skus.move,
            key="dv",
        )

    t = Tester(App(Skus(), view))
    t.send("dv-table", "row_move", ["B", 0])
    assert [r["sku"] for r in t.state.rows] == ["B", "A"]
    assert t.state.moves[-1] == GridRowMove("B", 0)


def test_unknown_lane_values_go_to_the_no_lane_and_keep_their_card():
    rows = (
        {"id": 1, "title": "One", "status": "To do", "priority": "urgent"},
        {"id": 2, "title": "Two", "status": "To do", "priority": "Low"},
    )
    t = make_tester(views=(BOARD,), state=Board(rows=rows))
    cards = {card["id"]: card for col in board_props(t)["columns"] for card in col["cards"]}
    assert cards["1"]["lane"] == ""
    assert cards["2"]["lane"] == "Low"
    t.send("dv-board", "move", ["1", "Done", "Low", 0])
    assert (t.state.rows[0]["status"], t.state.rows[0]["priority"]) == ("Done", "Low")


def test_missing_relation_lane_row_goes_to_the_no_lane_and_keeps_its_card():
    teams = ({"id": 1, "name": "Alpha"},)
    fields = (
        DataField("title"),
        DataField("status", type="select", options=("To do", "Done")),
        DataField("team", type="relation", to=teams),
    )
    spec = ViewSpec("board", group_by="status", swimlane_by="team")
    rows = (
        {"id": 1, "title": "One", "status": "To do", "team": 9},
        {"id": 2, "title": "Two", "status": "To do", "team": 1},
    )
    t = make_tester(views=(spec,), fields=fields, state=Board(rows=rows))
    props = board_props(t)
    assert [lane["title"] for lane in props["lanes"]] == ["Alpha", "No team"]
    cards = {card["id"]: card for col in props["columns"] for card in col["cards"]}
    assert cards["1"]["lane"] == ""
    assert cards["2"]["lane"] == "1"
    t.send("dv-board", "move", ["1", "Done", "1", 0])
    assert (t.state.rows[0]["status"], t.state.rows[0]["team"]) == ("Done", 1)
