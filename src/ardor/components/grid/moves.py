"""Row helpers and the `GridRowMove` a `DataGrid` sends when its rows are reordered."""

from __future__ import annotations

import copy
import dataclasses
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any


def _row_id(row: Any) -> str | int:
    value = row.get("id") if isinstance(row, dict) else getattr(row, "id", None)
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ValueError("every DataGrid row needs an `id` (text or integer)")
    return value


def _field(row: Any, key: str) -> Any:
    return row.get(key) if isinstance(row, dict) else getattr(row, key, None)


def _with(row: Any, key: str, value: Any) -> Any:
    """The row with one field replaced, without touching the original (dict, dataclass or any object)."""
    if isinstance(row, dict):
        return {**row, key: value}
    if dataclasses.is_dataclass(row) and not isinstance(row, type):
        return dataclasses.replace(row, **{key: value})
    clone = copy.copy(row)
    setattr(clone, key, value)
    return clone


@dataclass(frozen=True, slots=True)
class GridRowMove:
    """What `on_row_move` receives: the `row` id and its new `index` in the shown rows (0 is the first).

    `apply(rows)` returns the rows with the row in its new place; pass `key=` when the rows carry their id in another
    field (a `DataView(row_key=...)`, say). Rows are moved by their handle, or by Alt+Up/Down on a cell or on the
    row's tick box. A windowed grid has no row moving.

    ```python
    class Tasks(State):
        rows: tuple = ({"id": 1, "title": "Ship"}, {"id": 2, "title": "Test"})

        def move(self, change: GridRowMove):
            self.rows = change.apply(self.rows)

    state = Tasks()
    fields = [GridColumn("title", "Title")]

    def view(s):
        yield DataGrid(s.rows, fields, on_row_move=Tasks.move)
    ```
    """

    row: str | int
    index: int

    def apply(self, rows: Iterable[Any], key: str = "id") -> tuple[Any, ...]:
        """The rows with the row moved; the originals do not change. `key` is the field that holds each row's id."""
        items = list(rows)
        found = next((row for row in items if _field(row, key) == self.row), None)
        if found is None:
            raise ValueError("unknown row")
        rest = [row for row in items if _field(row, key) != self.row]
        if isinstance(self.index, bool) or not isinstance(self.index, int) or not 0 <= self.index < len(items):
            raise ValueError("row position outside the rows")
        rest.insert(self.index, found)
        return tuple(rest)


def _clean_row_move(data: Any, rows: dict[str | int, Any], ids: list[str | int]) -> GridRowMove:
    if not isinstance(data, (list, tuple)) or len(data) != 2:
        raise ValueError("invalid row move")
    row_id, index = data
    if isinstance(row_id, bool) or not isinstance(row_id, (str, int)) or row_id not in rows:
        raise ValueError("unknown row")
    if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(ids):
        raise ValueError("invalid row position")
    return GridRowMove(row_id, index)
