"""DataGrid row moves and rule-based cell and row tones."""

import json
from dataclasses import dataclass, replace
from datetime import date
from typing import Any, cast

import pytest

from ardor import App, Button, DataGrid, GridColumn, GridEdit, GridRowMove, GridRule, State
from ardor.testing import Tester


def make_rows() -> tuple[dict[str, Any], ...]:
    return (
        {"id": 1, "title": "Urgent fix", "status": "blocked", "hours": 12, "tags": ("Bug",), "due": date(2026, 5, 1)},
        {"id": 2, "title": "Write docs", "status": "doing", "hours": 4, "tags": ("Docs",), "due": date(2026, 5, 9)},
        {"id": 3, "title": "Ship", "status": "done", "hours": 10, "tags": ("Bug", "Docs"), "due": None},
        {"id": 4, "title": "Wait", "status": "doing", "hours": None, "tags": (), "due": date(2026, 5, 6)},
    )


COLUMNS = (
    GridColumn("title", "Title", rules=(GridRule("title", "contains", "fix", tone="info"),)),
    GridColumn(
        "status",
        "Status",
        "select",
        ("blocked", "doing", "done"),
        rules=(GridRule("status", "eq", "blocked", tone="destructive"),),
    ),
    GridColumn(
        "hours",
        "Hours",
        "number",
        rules=(
            GridRule("hours", "empty", tone="warning"),
            GridRule("hours", "gt", 8, tone="destructive"),
            GridRule("hours", "ge", 8, tone="warning"),
            GridRule("hours", "le", 4, tone="success"),
            GridRule("hours", "ne", 10, tone="secondary"),
        ),
    ),
    GridColumn(
        "tags", "Tags", "multi", ("Bug", "Docs"), rules=(GridRule("tags", "contains", "Bug", tone="destructive"),)
    ),
    GridColumn(
        "due",
        "Due",
        "date",
        rules=(GridRule("due", "lt", "2026-05-06", tone="warning"), GridRule("due", "not_empty", tone="info")),
    ),
)
ROW_RULES = (
    GridRule("status", "eq", "blocked", tone="destructive"),
    GridRule("hours", "empty", tone="warning"),
    GridRule("hours", "ge", 10, tone="info"),
)


class Board(State):
    rows: tuple[dict[str, Any], ...] = make_rows()
    moves: tuple[GridRowMove, ...] = ()

    def move(self, move: GridRowMove) -> None:
        self.rows = move.apply(self.rows)
        self.moves = (*self.moves, move)

    def edit(self, edit: GridEdit) -> None:
        self.rows = edit.apply(self.rows)


def view(s: Board):
    yield DataGrid(s.rows, COLUMNS, row_rules=ROW_RULES, on_row_move=Board.move, key="g")


def make_tester() -> Tester:
    return Tester(App(Board(), view))


# ---------------------------------------------------------------- GridRule


def test_rule_serializes_as_json_data():
    rule = GridRule("hours", "gt", 8, tone="warning")
    assert rule.to_json() == {"column": "hours", "op": "gt", "value": 8, "tone": "warning"}
    assert json.loads(json.dumps(rule.to_json())) == rule.to_json()
    nested = GridRule("tags", "contains", ["a", 1], tone="info")
    assert json.loads(json.dumps(nested.to_json()))["value"] == ["a", 1]
    assert GridRule("hours", "empty", tone="default").to_json()["value"] is None


@pytest.mark.parametrize(
    ("args", "match"),
    [
        (("", "eq", 1), "column name"),
        ((2, "eq", 1), "column name"),
        (("hours", "like", 1), "unknown rule op"),
        (("hours", "gt", float("inf")), "JSON data"),
        (("hours", "gt", date(2026, 1, 1)), "JSON data"),
        (("hours", "gt", {1: "x"}), "JSON data"),
        (("hours", "eq", 1, "purple"), "tone"),
        (("hours", "empty", 1), "takes no value"),
    ],
)
def test_bad_rules_raise(args, match):
    with pytest.raises(ValueError, match=match):
        GridRule(*args)


def test_column_and_grid_rule_checks():
    with pytest.raises(ValueError, match="GridRule"):
        GridColumn("hours", "Hours", rules=cast(Any, ({"column": "hours"},)))
    with pytest.raises(ValueError, match="use column 'hours'"):
        GridColumn("hours", "Hours", rules=(GridRule("title", "eq", "x"),))
    with pytest.raises(ValueError, match="unknown column 'nope'"):
        DataGrid(make_rows(), COLUMNS, row_rules=(GridRule("nope", "eq", "x"),))
    with pytest.raises(ValueError, match="GridRule"):
        DataGrid(make_rows(), COLUMNS, row_rules=cast(Any, ({"column": "title"},)))


def test_column_json_keeps_rules_and_serializes():
    col = GridColumn("hours", "Hours", "number", rules=(GridRule("hours", "gt", 8, tone="warning"),))
    assert col.to_json()["rules"] == [{"column": "hours", "op": "gt", "value": 8, "tone": "warning"}]
    json.dumps(col.to_json())
    assert "rules" not in GridColumn("hours", "Hours", "number").to_json()


# ---------------------------------------------------------------- tones


def test_cell_tones_match_each_op_and_first_rule_wins():
    t = make_tester()
    props = t.find("g").props
    rows = {r["id"]: r for r in props["rows"]}
    # title contains (ignoring case? no, plain contains) only matches "fix" in row 1
    assert rows[1]["tones"]["title"] == "info"
    assert "title" not in rows[2].get("tones", {})
    # select equality
    assert rows[1]["tones"]["status"] == "destructive"
    assert "status" not in rows[2].get("tones", {})
    # number: empty, gt 8, ge 8, le 4, ne 10; first match wins
    assert rows[1]["tones"]["hours"] == "destructive"
    assert rows[2]["tones"]["hours"] == "success"
    assert rows[3]["tones"]["hours"] == "destructive"  # 10 is gt 8, before ge 8 and ne 10
    assert rows[4]["tones"]["hours"] == "warning"
    # multi contains
    assert rows[1]["tones"]["tags"] == "destructive"
    assert rows[3]["tones"]["tags"] == "destructive"
    assert "tags" not in rows[2].get("tones", {})
    assert "tags" not in rows[4].get("tones", {})
    # date wire ISO compares as text; not_empty fallback
    assert rows[1]["tones"]["due"] == "warning"
    assert rows[2]["tones"]["due"] == "info"
    assert "due" not in rows[3].get("tones", {})
    assert rows[4]["tones"]["due"] == "info"


def test_row_tones_first_match_wins_and_absent_when_none_match():
    t = make_tester()
    rows = {r["id"]: r for r in t.find("g").props["rows"]}
    assert rows[1]["tone"] == "destructive"
    assert rows[4]["tone"] == "warning"
    assert rows[3]["tone"] == "info"
    assert "tone" not in rows[2]
    json.dumps(t.find("g").props)


def test_rows_wire_keeps_tone_data_when_edited():
    def view_edit(s):
        yield DataGrid(
            s.rows, COLUMNS, row_rules=(GridRule("hours", "gt", 5, tone="warning"),), on_edit=Board.edit, key="g"
        )

    t = Tester(App(Board(), view_edit))
    assert t.find("g").props["rows"][0]["tone"] == "warning"
    assert "tone" not in t.find("g").props["rows"][1]
    t.send("g", "edit", [[2, "hours", 6]])
    assert t.find("g").props["rows"][1]["tone"] == "warning"
    assert t.find("g").props["rows"][0]["tone"] == "warning"


def test_ne_and_eq_rules_compare_types():
    cols = (
        GridColumn(
            "hours",
            "Hours",
            "number",
            rules=(GridRule("hours", "ne", 10, tone="secondary"),),
        ),
        GridColumn("done", "Done", "checkbox", rules=(GridRule("done", "eq", True, tone="success"),)),
    )
    rows = (
        {"id": 1, "hours": 10, "done": True},
        {"id": 2, "hours": 5, "done": False},
        {"id": 3, "hours": 5, "done": True},
    )
    t = Tester(App(State(), lambda s: DataGrid(rows, cols, key="g")))
    props = {r["id"]: r for r in t.find("g").props["rows"]}
    assert "hours" not in props[1].get("tones", {})
    assert props[2]["tones"]["hours"] == "secondary"
    assert props[3]["tones"]["hours"] == "secondary"
    assert props[1]["tones"]["done"] == "success"
    assert "done" not in props[2].get("tones", {})


def test_windowed_grid_slices_carry_tones():
    rows = tuple({**make_rows()[i % 4], "id": i} for i in range(2400))
    cols = (GridColumn("hours", "Hours", "number"),)
    rules = (GridRule("hours", "gt", 8, tone="warning"),)

    def view(s):
        yield DataGrid(rows, cols, row_rules=rules, window=True, key="g")

    t = Tester(App(State(), view))
    assert "rows" not in t.find("g").props
    grid = cast(DataGrid, t.find("g"))
    got = grid.slice_rows(0, 2)
    assert got["rows"][0]["tone"] == "warning"
    assert got["rows"][1].get("tone") is None


def test_windowed_slices_follow_the_rules_after_a_change():
    rows = tuple({**make_rows()[i % 4], "id": i} for i in range(3))

    class Toggle(State):
        rules: bool = True

        def flip(self) -> None:
            self.rules = not self.rules

    def view(s: Toggle):
        cols = tuple(replace(col, rules=col.rules if s.rules else ()) for col in COLUMNS)
        yield DataGrid(rows, cols, row_rules=ROW_RULES if s.rules else (), window=True, key="g")
        yield Button("Flip", on_click=Toggle.flip, key="flip")

    t = Tester(App(Toggle(), view))
    row = cast(DataGrid, t.find("g")).slice_rows(0, 1)["rows"][0]
    assert (row["tone"], row["tones"]["status"]) == ("destructive", "destructive")
    t.click("flip")
    assert t.find("g").props.get("row_rules") is None
    assert "rules" not in next(c for c in t.find("g").props["columns"] if c["key"] == "status")
    row = cast(DataGrid, t.find("g")).slice_rows(0, 1)["rows"][0]
    assert "tone" not in row
    assert not row.get("tones")
    t.click("flip")
    row = cast(DataGrid, t.find("g")).slice_rows(0, 1)["rows"][0]
    assert (row["tone"], row["tones"]["status"]) == ("destructive", "destructive")


# ---------------------------------------------------------------- row moves


@dataclass(frozen=True)
class Item:
    id: int
    name: str = ""


def test_row_move_validated_and_applied():
    t = make_tester()
    props = t.find("g").props
    assert props["row_movable"] is True
    assert props["grip_icon"]
    # Alt keyboard/pointer sends [row id, new index]
    t.send("g", "row_move", [4, 0])
    assert [r["id"] for r in t.state.rows] == [4, 1, 2, 3]
    assert t.state.moves[-1] == GridRowMove(4, 0)
    assert [r["id"] for r in t.find("g").props["rows"]] == [4, 1, 2, 3]
    t.send("g", "row_move", [4, 3])
    assert [r["id"] for r in t.state.rows] == [1, 2, 3, 4]
    # applying the move returns a new tuple and keeps objects
    moved = GridRowMove(1, 2).apply((Item(1), Item(2), Item(3)))
    assert [item.id for item in moved] == [2, 3, 1]
    with pytest.raises(ValueError, match="unknown row"):
        GridRowMove(9, 0).apply((Item(1),))
    with pytest.raises(ValueError, match="position"):
        GridRowMove(1, 3).apply((Item(1), Item(2), Item(3)))


@pytest.mark.parametrize(
    "bad",
    [
        [1, 4],
        [1, -1],
        [1, 1.5],
        [1, True],
        ["1", 0],
        [9, 0],
        [1],
        "1",
        None,
    ],
)
def test_bad_row_move_is_refused(bad):
    t = make_tester()
    t.send("g", "row_move", bad)
    assert [r["id"] for r in t.state.rows] == [1, 2, 3, 4]
    assert t.state.moves == ()


def test_row_move_is_off_without_handler_and_in_windowed_grid():
    plain = Tester(App(State(), lambda s: DataGrid(make_rows(), COLUMNS, key="g")))
    assert "row_movable" not in plain.find("g").props
    with pytest.raises(LookupError):
        plain.send("g", "row_move", [1, 0])

    windowed = Tester(
        App(State(), lambda s: DataGrid(make_rows(), COLUMNS, window=True, on_row_move=Board.move, key="g"))
    )
    assert "row_movable" not in windowed.find("g").props
    with pytest.raises(LookupError):
        windowed.send("g", "row_move", [1, 0])


def test_row_move_apply_takes_the_row_key():
    rows = ({"sku": "A", "name": "One"}, {"sku": "B", "name": "Two"})
    moved = GridRowMove("B", 0).apply(rows, key="sku")
    assert [row["sku"] for row in moved] == ["B", "A"]
    with pytest.raises(ValueError, match="unknown row"):
        GridRowMove("C", 0).apply(rows, key="sku")
