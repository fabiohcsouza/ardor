"""Option tones and the rating and progress cell types across GridColumn, DataField and Property."""

import dataclasses
from typing import Any

import pytest

from ardor import (
    App,
    DataField,
    DataFilter,
    DataGrid,
    DataQuery,
    DataView,
    GridColumn,
    GridEdit,
    Properties,
    Property,
    RowChange,
    State,
    ViewSpec,
    csv_to_records,
    records_to_csv,
)
from ardor.components.dataview.form import check_draft, typed
from ardor.components.dataview.query import shown
from ardor.components.dataview.records import records
from ardor.testing import Tester
from ardor.tree import iter_nodes

FIELDS = (
    DataField("title"),
    DataField("status", type="select", options=(("To do", "info"), ("Done", "success"))),
    DataField("tags", type="multiselect", options=(("Docs", "warning"), "Bug")),
    DataField("score", type="rating", max=10),
    DataField("progress", type="progress"),
)
ROWS = (
    {"id": 1, "title": "Write", "status": "Done", "tags": ("Docs", "Bug"), "score": 8, "progress": 40},
    {"id": 2, "title": "Fix", "status": "To do", "tags": (), "score": None, "progress": None},
)


class Db(State):
    rows: tuple[dict, ...] = ROWS
    changed: tuple[RowChange, ...] = ()
    added: tuple[dict, ...] = ()

    def change(self, change: RowChange) -> None:
        self.rows = change.apply(self.rows)
        self.changed = (*self.changed, *change.cells)

    def add(self, values: dict) -> None:
        self.added = (*self.added, values)


def table_grid() -> Tester:
    def view(s: Db):
        yield DataView(s.rows, FIELDS, views=(ViewSpec("table"),), on_change=Db.change, key="dv")

    return Tester(App(Db(), view))


def column(props: list[dict], key: str) -> dict:
    return next(c for c in props if c["key"] == key)


# ---------------------------------------------------------------- option tones


def test_a_grid_column_keeps_the_chosen_tone_of_each_option():
    col = GridColumn("status", "Status", "select", (("To do", "info"), ("Done", "success"), "Later"))
    assert col.options == ("To do", "Done", "Later")
    assert col.tones == {"To do": "info", "Done": "success"}
    wire = col.to_json()
    assert wire["options"] == ["To do", "Done", "Later"]
    assert wire["tones"] == {"To do": "info", "Done": "success"}
    assert "tones" not in GridColumn("kind", "Kind", "select", ("a", "b")).to_json()


def test_multiselect_options_also_keep_their_tones():
    col = GridColumn("tags", "Tags", "multi", (("Bug", "destructive"), "Docs"))
    assert col.options == ("Bug", "Docs")
    assert col.tones == {"Bug": "destructive"}
    assert col.to_json()["tones"] == {"Bug": "destructive"}


@pytest.mark.parametrize(
    "bad",
    [
        (("A", "purple"),),
        (("A", "info", "extra"),),
        (("", "info"),),
        (("A", "info"), "A"),
        (("A", "info"), ("B", 7)),
    ],
)
def test_invalid_option_tones_are_refused(bad: Any):
    with pytest.raises(ValueError, match=r"options|tone"):
        GridColumn("x", "X", "select", bad)
    with pytest.raises(ValueError, match=r"options|tone"):
        DataField("x", type="select", options=bad)
    with pytest.raises(ValueError, match=r"options|tone"):
        Property("x", type="select", options=bad)


def test_a_data_field_and_its_grid_column_carry_the_tones():
    field = FIELDS[1]
    assert field.options == ("To do", "Done")
    assert field.tones == {"To do": "info", "Done": "success"}
    grid_col = field.grid_column()
    assert grid_col.options == ("To do", "Done")
    assert grid_col.tones == {"To do": "info", "Done": "success"}
    assert grid_col.to_json()["tones"] == {"To do": "info", "Done": "success"}


def test_option_tones_survive_replace_on_a_column_a_field_and_a_property():
    col = GridColumn("status", "Status", "select", (("To do", "info"), ("Done", "success")))
    wider = dataclasses.replace(col, width=180)
    assert (wider.width, wider.options, wider.tones) == (180, ("To do", "Done"), {"To do": "info", "Done": "success"})

    field = DataField("status", type="select", options=(("To do", "info"), ("Done", "success")))
    moved = dataclasses.replace(field, width=120)
    assert (moved.width, moved.options, moved.tones) == (120, ("To do", "Done"), {"To do": "info", "Done": "success"})
    assert moved.grid_column().to_json()["tones"] == {"To do": "info", "Done": "success"}

    prop = Property("status", "Status", "select", (("To do", "info"), ("Done", "success")))
    read_only = dataclasses.replace(prop, editable=False)

    def view(s: Any):
        yield Properties((read_only,), {"status": "Done"})

    t = Tester(App(State(), view))
    badge = next(n for n in reversed(list(iter_nodes(t.tree))) if n.kind == "badge")
    assert (read_only.editable, read_only.options) == (False, ("To do", "Done"))
    assert read_only.tones == {"To do": "info", "Done": "success"}
    assert (badge.props["text"], badge.props["tone"]) == ("Done", "success")


def test_replacing_the_options_drops_tones_of_options_that_are_gone():
    col = GridColumn("status", "Status", "select", (("To do", "info"), ("Done", "success")))
    kept = dataclasses.replace(col, options=("Done", ("Later", "warning")))
    assert kept.tones == {"Later": "warning"}
    plain = dataclasses.replace(col, options=("Done", "Later"))
    assert plain.tones == {"Done": "success"}


def test_the_list_shows_each_option_in_its_tone_and_falls_back_to_secondary():
    def view(s: Db):
        yield DataView(s.rows, FIELDS, views=(ViewSpec("list", fields=("status", "tags")),), key="dv")

    t = Tester(App(Db(), view))
    badges = [(n.props["text"], n.props["tone"]) for n in reversed(list(iter_nodes(t.tree))) if n.kind == "badge"]
    assert badges == [("Done", "success"), ("Docs", "warning"), ("Bug", "secondary"), ("To do", "info")]


def test_a_property_select_and_multiselect_keep_their_tones_in_both_modes():
    fields = (
        Property("status", "Status", "select", (("To do", "info"), ("Done", "success"))),
        Property("tags", "Tags", "multiselect", (("Docs", "warning"), "Bug")),
    )
    values = {"status": "Done", "tags": ("Docs", "Bug")}

    def view(s: Any):
        yield Properties(fields, values)
        yield Properties(fields, values, lambda *_: None, key="edit")

    t = Tester(App(State(), view))
    read_only = [n for n in reversed(list(iter_nodes(t.tree))) if n.kind == "badge" and not n.key]
    assert [(n.props["text"], n.props["tone"]) for n in read_only] == [
        ("Done", "success"),
        ("Docs", "warning"),
        ("Bug", "secondary"),
    ]
    select = t.find("prop-status")
    assert [(o["label"], o.get("dot")) for o in select.props["options"]] == [("To do", "info"), ("Done", "success")]
    combo = t.find("prop-tags")
    assert [(o["label"], o.get("dot")) for o in combo.props["options"]] == [("Docs", "warning"), ("Bug", None)]


def test_the_table_and_the_form_pass_the_tones_to_their_controls():
    table = Tester(App(Db(), lambda s: DataView(s.rows, FIELDS, views=(ViewSpec("table"),), key="dv")))
    cols = table.find("dv-table").props["columns"]
    assert column(cols, "status")["tones"] == {"To do": "info", "Done": "success"}
    assert column(cols, "tags")["tones"] == {"Docs": "warning"}
    form = Tester(
        App(
            Db(),
            lambda s: DataView(s.rows, FIELDS, views=(ViewSpec("form"),), on_add=Db.add, key="dv"),
        )
    )
    status = form.find("dvf-status").props["options"]
    assert [(o["label"], o.get("dot")) for o in status] == [("To do", "info"), ("Done", "success")]
    tags = form.find("dvf-tags").props["options"]
    assert [(o["label"], o.get("dot")) for o in tags] == [("Docs", "warning"), ("Bug", None)]


def test_a_table_with_column_widths_keeps_the_option_tones():
    spec = ViewSpec("table", widths={"status": 200, "tags": 180})

    t = Tester(App(Db(), lambda s: DataView(s.rows, FIELDS, views=(spec,), key="dv")))
    cols = t.find("dv-table").props["columns"]
    assert (column(cols, "status")["width"], column(cols, "status")["tones"]) == (
        200,
        {"To do": "info", "Done": "success"},
    )
    assert (column(cols, "tags")["width"], column(cols, "tags")["tones"]) == (180, {"Docs": "warning"})


# ---------------------------------------------------------------- GridColumn rating and progress


def test_rating_and_progress_columns_default_and_check_their_limits():
    rating = GridColumn("score", "Score", "rating")
    progress = GridColumn("done", "Done", "progress")
    assert (rating.limit, progress.limit) == (5, 100)
    assert rating.to_json()["max"] == 5
    assert progress.to_json()["max"] == 100
    assert GridColumn("score", "Score", "rating", max=10).to_json()["max"] == 10
    assert GridColumn("done", "Done", "progress", max=20.5).limit == 20.5


@pytest.mark.parametrize(
    ("kind", "bad"),
    [("rating", 0), ("rating", 2.5), ("rating", True), ("progress", 0), ("progress", -1), ("progress", True)],
)
def test_a_bad_max_is_refused(kind: Any, bad: Any):
    with pytest.raises(ValueError, match="max"):
        GridColumn("x", "X", kind, max=bad)
    with pytest.raises(ValueError, match="max"):
        DataField("x", type=kind, max=bad)
    with pytest.raises(ValueError, match="max"):
        Property("x", type=kind, max=bad)


def test_max_on_another_type_is_refused():
    with pytest.raises(ValueError, match="max"):
        GridColumn("x", "X", max=5)
    with pytest.raises(ValueError, match="max"):
        DataField("x", max=5)


@pytest.mark.parametrize(
    ("kind", "raw", "expected"),
    [
        ("rating", 4, 4),
        ("rating", 4.0, 4),
        ("rating", 0, 0),
        ("rating", None, None),
        ("progress", 40, 40),
        ("progress", 40.5, 40.5),
        ("progress", None, None),
    ],
)
def test_rating_and_progress_cells_are_cleaned_by_their_limits(kind: Any, raw: Any, expected: Any):
    col = GridColumn("x", "X", kind, max=10 if kind == "rating" else 50)
    assert col.clean(raw) == expected
    assert type(col.clean(raw)) is type(expected)


@pytest.mark.parametrize(
    ("kind", "raw"),
    [
        ("rating", 11),
        ("rating", -1),
        ("rating", 2.5),
        ("rating", True),
        ("rating", "4"),
        ("progress", 51),
        ("progress", -0.1),
    ],
)
def test_out_of_range_or_wrong_values_are_refused(kind: Any, raw: Any):
    col = GridColumn("x", "X", kind, max=10 if kind == "rating" else 50)
    with pytest.raises(ValueError, match=r"between 0 and|whole number"):
        col.clean(raw)


def test_required_rating_and_progress_refuse_an_empty_value():
    rating = GridColumn("score", "Score", "rating", required=True)
    progress = GridColumn("done", "Done", "progress", required=True)
    with pytest.raises(ValueError, match="required"):
        rating.clean(None)
    with pytest.raises(ValueError, match="required"):
        progress.clean(None)
    assert GridColumn("score", "Score", "rating", required=True).clean(0) == 0


class Cells(State):
    rows: tuple[dict, ...] = ({"id": 1, "score": 4, "done": 60},)
    changed: tuple[GridEdit, ...] = ()

    def edit(self, edit: GridEdit) -> None:
        self.rows = edit.apply(self.rows)
        self.changed = (*self.changed, edit)


def cells_grid() -> Tester:
    columns = (
        GridColumn("score", "Score", "rating", width=140),
        GridColumn("done", "Done", "progress", max=200),
    )

    def view(s: Cells):
        yield DataGrid(s.rows, columns, on_edit=Cells.edit, key="g")

    return Tester(App(Cells(), view))


def test_a_grid_sends_the_limits_to_the_page_and_accepts_edits():
    t = cells_grid()
    cols = t.find("g").props["columns"]
    assert cols[0]["type"] == "rating"
    assert cols[0]["max"] == 5
    assert cols[1]["type"] == "progress"
    assert cols[1]["max"] == 200
    t.send("g", "edit", [[1, "score", 5]])
    t.send("g", "edit", [[1, "done", 150.5]])
    assert t.state.rows == ({"id": 1, "score": 5, "done": 150.5},)


@pytest.mark.parametrize("bad", [[1, "score", 6], [1, "score", 4.5], [1, "done", 201], [1, "done", True]])
def test_a_grid_refuses_a_value_outside_the_limits(bad: list[Any]):
    t = cells_grid()
    t.send("g", "edit", [bad])
    assert t.state.changed == ()
    assert t.state.rows == ({"id": 1, "score": 4, "done": 60},)


def test_an_initial_value_outside_the_limits_raises():
    with pytest.raises(ValueError, match="rating"):
        DataGrid([{"id": 1, "score": 7, "done": 0}], [GridColumn("score", "Score", "rating")])
    with pytest.raises(ValueError, match="progress"):
        DataGrid([{"id": 1, "done": 101}], [GridColumn("done", "Done", "progress")])


# ---------------------------------------------------------------- DataField rating and progress


def test_a_data_field_shows_rating_and_progress_in_text():
    assert FIELDS[3].show(8) == "8/10"
    assert FIELDS[4].show(40) == "40.0%"
    assert FIELDS[3].show(None) == ""
    assert FIELDS[4].show(None) == ""


def test_a_data_field_cleans_rating_and_progress():
    assert FIELDS[3].clean(8.0) == 8
    assert FIELDS[4].clean(40.5) == 40.5
    for bad in (11, -1, 2.5, True, "4"):
        with pytest.raises(ValueError, match="invalid rating"):
            FIELDS[3].clean(bad)
    for bad in (101, -1, True):
        with pytest.raises(ValueError, match=r"invalid (progress|number)"):
            FIELDS[4].clean(bad)


def test_the_table_carries_the_rating_and_progress_columns_and_edits_them():
    t = table_grid()
    cols = t.find("dv-table").props["columns"]
    assert column(cols, "score")["type"] == "rating"
    assert column(cols, "score")["max"] == 10
    assert column(cols, "progress")["type"] == "progress"
    assert column(cols, "progress")["max"] == 100
    t.send("dv-table", "edit", [[1, "score", 9]])
    t.send("dv-table", "edit", [[1, "progress", 75.5]])
    assert [(c.field, c.value) for c in t.state.changed] == [("score", 9), ("progress", 75.5)]
    t.send("dv-table", "edit", [[1, "score", 11]])
    t.send("dv-table", "edit", [[1, "progress", 101]])
    assert len(t.state.changed) == 2


def test_the_form_has_a_rating_and_a_number_progress_control_and_types_them():
    t = Tester(
        App(
            Db(),
            lambda s: DataView(s.rows, FIELDS, views=(ViewSpec("form"),), on_add=Db.add, key="dv"),
        )
    )
    assert t.find("dvf-score").kind == "rating"
    assert t.find("dvf-score").props["max"] == 10
    assert t.find("dvf-progress").kind == "input"
    assert t.find("dvf-progress").props["type"] == "number"
    t.send("dv-form", "submit", {"title": "New", "score": "7", "progress": "55"})
    assert t.state.added == ({"title": "New", "status": None, "tags": (), "score": 7, "progress": 55},)


def test_a_form_refuses_a_rating_or_progress_that_does_not_fit():
    rating = FIELDS[3]
    progress = FIELDS[4]
    assert typed(rating, "7") == 7
    assert typed(progress, "55.5") == 55.5
    draft = check_draft((rating, progress), {"score": "11", "progress": "101"})
    assert set(draft.errors) == {"score", "progress"}
    assert check_draft((rating,), {"score": "2.5"}).errors["score"]


def test_csv_exports_and_reads_ratings_and_progress():
    fields = (FIELDS[0], FIELDS[3], FIELDS[4])
    text = records_to_csv(fields, ROWS)
    assert text.splitlines() == ["Title,Score,Progress", "Write,8,40", "Fix,,"]
    rows, problems = csv_to_records("Title,Score,Progress\nWrite,8,40.5\nFix,11,101\n", fields)
    assert problems == [(3, "score", "invalid rating"), (3, "progress", "invalid progress: use 0 to 100")]
    assert rows == [{"title": "Write", "score": 8, "progress": 40.5}]


def test_rating_and_progress_filter_and_sort_as_numbers():
    by_name = {f.name: f for f in FIELDS}
    recs = records(ROWS, FIELDS)
    found = shown(recs, by_name, DataQuery(filters=(DataFilter("score", "ge", 8),)))
    assert [r.key for r in found] == [1]
    found = shown(recs, by_name, DataQuery(filters=(DataFilter("progress", "range", (10, 50)),)))
    assert [r.key for r in found] == [1]
    found = shown(recs, by_name, DataQuery(sort=("score", "asc")))
    assert [r.key for r in found] == [1, 2]  # empty last in both directions
    found = shown(recs, by_name, DataQuery(sort=("score", "desc")))
    assert [r.key for r in found] == [1, 2]


# ---------------------------------------------------------------- Property rating and progress


def test_a_property_rating_and_progress_check_show_and_edit_their_values():
    stars = Property("stars", "Stars", "rating", max=10)
    done = Property("done", "Done", "progress")
    assert stars.coerce(8.0) == 8
    assert stars.show(8) == "8/10"
    assert done.coerce("40") == 40
    assert done.show(40) == "40.0%"
    with pytest.raises(ValueError, match="invalid rating"):
        stars.coerce(11)
    with pytest.raises(ValueError, match="invalid progress"):
        done.coerce(101)


def test_a_property_rating_and_progress_render_the_rating_and_progress_components():
    fields = (
        Property("stars", "Stars", "rating", max=10),
        Property("done", "Done", "progress"),
    )
    values = {"stars": 8, "done": 40}
    read_only = Tester(App(State(), lambda s: Properties(fields, values)))
    rating = next(n for n in iter_nodes(read_only.tree) if n.kind == "rating")
    assert (rating.props["value"], rating.props["max"], rating.props["disabled"]) == (8, 10, True)
    progress = next(n for n in iter_nodes(read_only.tree) if n.kind == "progress")
    assert (progress.props["value"], progress.props["max"], progress.props["show_value"]) == (40, 100, True)


def test_an_editable_property_rating_and_progress_send_checked_values():
    fields = (
        Property("stars", "Stars", "rating", max=10),
        Property("done", "Done", "progress", max=50),
    )

    class Page(State):
        got: tuple[tuple[str, object], ...] = ()

        def remember(self, name: str, value: object) -> None:
            self.got = (*self.got, (name, value))

    def view(s: Page):
        yield Properties(fields, {"stars": 3, "done": 20}, Page.remember, key="props")

    t = Tester(App(Page(), view))
    assert t.find("prop-stars").kind == "rating"
    assert t.find("prop-stars").props["max"] == 10
    assert t.find("prop-done").kind == "input"
    t.send("prop-stars", "change", 9)
    t.send("prop-stars", "change", 11)
    t.send("prop-done", "change", "45")
    t.send("prop-done", "change", "51")
    assert t.state.got == (("stars", 9), ("done", 45))


def test_property_of_a_data_field_keeps_tones_and_max():
    field = DataField("stars", "Stars", "rating", max=10)
    prop = Property.of(field)
    assert (prop.type, prop.max, prop.limit) == ("rating", 10, 10)
    field = DataField("status", "Status", "select", (("To do", "info"), "Done"))
    prop = Property.of(field)
    assert prop.options == ("To do", "Done")
    assert prop.tones == {"To do": "info"}
    assert prop.show("To do") == "To do"
