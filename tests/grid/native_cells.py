"""Rating, progress and option tones in the DataGrid, in the real (headless) window.

    uv run python tests/grid/native_cells.py cell-types

Used by tests/grid/test_cells_native.py (`uv run pytest -m native`). Each scenario runs in its own process.
"""

from __future__ import annotations

import dataclasses
import json
import os
import sys
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from native_dataview import HELPERS
from native_driver import Page

from ardor import App, Button, DataGrid, GridColumn, GridEdit, GridRowMove, GridRule, State, Text
from ardor.transport.native import NativeTransport, run_native

COLUMNS = (
    GridColumn("status", "Status", "select", (("To do", "info"), ("Done", "success")), width=120),
    GridColumn("tags", "Tags", "multi", (("Bug", "destructive"), "Docs"), width=120),
    GridColumn("score", "Score", "rating", width=150),
    GridColumn("progress", "Progress", "progress", width=180),
)


class Cells(State):
    rows: tuple[dict, ...] = (
        {"id": 1, "status": "To do", "tags": ("Bug",), "score": 4, "progress": 60},
        {"id": 2, "status": "Done", "tags": ("Docs",), "score": None, "progress": None},
    )
    last: str = ""

    def edit(self, edit: GridEdit) -> None:
        self.rows = edit.apply(self.rows)
        self.last = f"{edit.row}:{edit.key}:{edit.value}"


def view(s: Cells):
    yield DataGrid(s.rows, COLUMNS, on_edit=Cells.edit, key="g")
    yield Text(s.last, key="last")


def app() -> App[Any]:
    return App(Cells(), view)


RULE_COLUMNS = (
    GridColumn("title", "Title", width=120),
    GridColumn(
        "status",
        "Status",
        "select",
        (("blocked", "destructive"), ("doing", "info")),
        width=120,
        rules=(GridRule("status", "eq", "blocked", tone="destructive"),),
    ),
    GridColumn(
        "hours",
        "Hours",
        "number",
        width=120,
        rules=(GridRule("hours", "gt", 8, tone="warning"), GridRule("hours", "le", 4, tone="success")),
    ),
)
RULE_ROWS = (
    GridRule("status", "eq", "blocked", tone="destructive"),
    GridRule("hours", "empty", tone="info"),
)


class Rules(State):
    rows: tuple[dict, ...] = (
        {"id": 1, "title": "One", "status": "blocked", "hours": 12},
        {"id": 2, "title": "Two", "status": "doing", "hours": 4},
    )
    last: str = ""
    use_row_rules: bool = True
    use_column_rules: bool = True
    use_tones: bool = True

    def edit(self, edit: GridEdit) -> None:
        self.rows = edit.apply(self.rows)
        self.last = f"{edit.row}:{edit.key}:{edit.value}"

    def toggle_row_rules(self) -> None:
        self.use_row_rules = not self.use_row_rules

    def toggle_column_rules(self) -> None:
        self.use_column_rules = not self.use_column_rules

    def toggle_tones(self) -> None:
        self.use_tones = not self.use_tones


def rules_columns(s: Rules) -> tuple[GridColumn, ...]:
    out = []
    for col in RULE_COLUMNS:
        if col.key == "status" and not s.use_tones:
            col = dataclasses.replace(col, options=(("blocked", "info"), ("doing", "secondary")))
        out.append(dataclasses.replace(col, rules=col.rules if s.use_column_rules else ()))
    return tuple(out)


def rules_view(s: Rules):
    yield Button("Row rules", on_click=Rules.toggle_row_rules, key="row-rules-toggle")
    yield Button("Column rules", on_click=Rules.toggle_column_rules, key="column-rules-toggle")
    yield Button("Option tones", on_click=Rules.toggle_tones, key="tones-toggle")
    yield DataGrid(
        s.rows,
        rules_columns(s),
        row_rules=RULE_ROWS if s.use_row_rules else (),
        on_edit=Rules.edit,
        window=True,
        key="g",
    )
    yield Text(s.last, key="last")


def app_rules() -> App[Any]:
    return App(Rules(), rules_view)


MOVE_ROWS = (
    {"id": 1, "title": "A"},
    {"id": 2, "title": "B"},
    {"id": 3, "title": "C"},
    {"id": 4, "title": "D"},
)


class Moves(State):
    rows: tuple[dict, ...] = MOVE_ROWS
    last: str = ""

    def move(self, move: GridRowMove) -> None:
        self.rows = move.apply(self.rows)
        self.last = f"{move.row}:{move.index}"


def moves_view(s: Moves):
    yield DataGrid(
        s.rows,
        (GridColumn("title", "Title", width=200),),
        on_row_move=Moves.move,
        key="g",
    )
    yield Text(s.last, key="last")


def app_moves() -> App[Any]:
    return App(Moves(), moves_view)


def rules(page: Page) -> dict[str, Any]:
    """Windowed grid: rule tones follow an edit, and row and column rules, option tones and columns turn on and off."""
    page.js(HELPERS)
    page.until("document.querySelectorAll('.ui-grid-row').length === 2")
    assert page.js("document.querySelectorAll('.ui-grid-row')[0].dataset.tone") == "destructive"
    assert page.js("cell(0, 1).dataset.tone") == "destructive"
    assert page.js("cell(0, 2).dataset.tone") == "warning"
    assert not page.js("document.querySelectorAll('.ui-grid-row')[1].hasAttribute('data-tone')")
    assert page.js("cell(1, 2).dataset.tone") == "success"
    # row 2: 4 -> 10 repaints the cell tone and leaves the row without a tone
    page.js("focusCell(1, 2); true")
    page.until("document.activeElement === cell(1, 2)")
    page.js("key(document.activeElement, 'Enter'); true")
    page.until("document.querySelector('.ui-grid-input')")
    page.js(
        "const i = document.querySelector('.ui-grid-input'); i.value = '10';"
        " i.dispatchEvent(new Event('input', {bubbles: true})); true"
    )
    page.js("key(document.activeElement, 'Enter'); true")
    page.until("text('last') === '2:hours:10'", timeout=5)
    page.until("cell(1, 2).dataset.tone === 'warning'")
    assert not page.js("document.querySelectorAll('.ui-grid-row')[1].hasAttribute('data-tone')")
    # clearing the hours removes the cell tone and gives the row the empty rule's tone
    page.js("focusCell(1, 2); true")
    page.until("document.activeElement === cell(1, 2)")
    page.js("key(document.activeElement, 'Enter'); true")
    page.until("document.querySelector('.ui-grid-input')")
    page.js(
        "const i = document.querySelector('.ui-grid-input'); i.value = '';"
        " i.dispatchEvent(new Event('input', {bubbles: true})); true"
    )
    page.js("key(document.activeElement, 'Enter'); true")
    page.until("text('last') === '2:hours:None'", timeout=5)
    page.until("document.querySelectorAll('.ui-grid-row')[1].dataset.tone === 'info'")
    assert not page.js("cell(1, 2).hasAttribute('data-tone')")
    # row rules off: both row tones go, column rules stay
    page.click("[data-key=row-rules-toggle]")
    page.until("!document.querySelectorAll('.ui-grid-row')[0].hasAttribute('data-tone')")
    assert not page.js("document.querySelectorAll('.ui-grid-row')[1].hasAttribute('data-tone')")
    assert page.js("cell(0, 2).dataset.tone") == "warning"
    page.click("[data-key=row-rules-toggle]")
    page.until("document.querySelectorAll('.ui-grid-row')[0].dataset.tone === 'destructive'")
    assert page.js("document.querySelectorAll('.ui-grid-row')[1].dataset.tone") == "info"
    # column rules off: cell tones go, row rules stay
    page.click("[data-key=column-rules-toggle]")
    page.until("!cell(0, 2).hasAttribute('data-tone')")
    assert not page.js("cell(0, 1).hasAttribute('data-tone')")
    assert page.js("document.querySelectorAll('.ui-grid-row')[0].dataset.tone") == "destructive"
    page.click("[data-key=column-rules-toggle]")
    page.until("cell(0, 2).dataset.tone === 'warning'")
    assert page.js("cell(0, 1).dataset.tone") == "destructive"
    # option tones change with the columns
    assert page.js("cell(0, 1).querySelector('.ui-badge').classList.contains('destructive')")
    page.click("[data-key=tones-toggle]")
    page.until("cell(0, 1).querySelector('.ui-badge').classList.contains('info')")
    page.click("[data-key=tones-toggle]")
    page.until("cell(0, 1).querySelector('.ui-badge').classList.contains('destructive')")
    return {}


def row_move(page: Page) -> dict[str, Any]:
    """The handle drags a row to the top; Alt+Up moves one row and announces the new place."""
    page.js(HELPERS)
    page.js(
        """
        window.titles = () => [...document.querySelectorAll('.ui-grid-row')].map((r) => r.children[1].textContent);
        window.pressHandle = () => {
          const h = document.querySelectorAll('.ui-grid-row')[2].querySelector('.ui-grid-handle');
          const r = h.getBoundingClientRect();
          h.dispatchEvent(new PointerEvent('pointerdown', {bubbles: true, button: 0,
            clientX: r.left + r.width / 2, clientY: r.top + r.height / 2}));
        };
        window.dragTo = (y) => {
          const first = document.querySelectorAll('.ui-grid-row')[0].getBoundingClientRect();
          const x = first.left + 20;
          document.dispatchEvent(new PointerEvent('pointermove', {bubbles: true, button: 0,
            buttons: 1, clientX: x, clientY: y}));
          document.dispatchEvent(new PointerEvent('pointerup', {bubbles: true, button: 0, clientX: x, clientY: y}));
        };
        true
        """
    )
    page.until("titles().join(',') === 'A,B,C,D'")
    assert page.js("document.querySelectorAll('.ui-grid-handle').length") == 4
    page.js("pressHandle(); true")
    page.js("dragTo(document.querySelectorAll('.ui-grid-row')[0].getBoundingClientRect().top + 2); true")
    page.until("text('last') === '3:0'", timeout=5)
    page.until("titles().join(',') === 'C,A,B,D'")
    # Alt+Up on the cell of row A (now index 1) moves it to the first place
    page.js("focusCell(1, 0); true")
    page.until("document.activeElement === cell(1, 0)")
    page.js("key(document.activeElement, 'ArrowUp', {altKey: true}); true")
    page.until("text('last') === '1:0'", timeout=5)
    page.until("titles().join(',') === 'A,C,B,D'")
    page.until("document.querySelector('.ui-grid-live').textContent.includes('position 1 of 4')", timeout=5)
    # on the first row Alt+Up does nothing and says so
    page.js("focusCell(0, 0); true")
    page.until("document.activeElement === cell(0, 0)")
    page.js("key(document.activeElement, 'ArrowUp', {altKey: true}); true")
    page.until("document.querySelector('.ui-grid-live').textContent.includes('already first')", timeout=5)
    assert page.js("titles().join(',') === 'A,C,B,D'")
    return {}


def cell_types(page: Page) -> dict[str, Any]:
    """Tones paint the badges, stars and the progress bar draw, and the keyboard and the pointer edit both types."""
    page.js(HELPERS)
    page.until("cell(0, 3)")
    assert page.js("cell(0, 0).querySelector('.ui-badge').className.includes('info')")
    assert page.js("cell(1, 0).querySelector('.ui-badge').className.includes('success')")
    assert page.js("cell(0, 1).querySelector('.ui-badge').className.includes('destructive')")
    assert page.js("cell(0, 2).querySelectorAll('.ui-grid-stars .ui-rating-star.filled').length") == 4
    assert page.js("cell(0, 2).querySelectorAll('.ui-grid-stars .ui-rating-star').length") == 5
    assert page.js("cell(0, 3).querySelector('.ui-grid-progress > progress').value") == 60
    assert page.js("cell(0, 3).querySelector('.ui-grid-progress > progress').max") == 100
    assert "60" in page.js("cell(0, 3).querySelector('.ui-grid-progress-text').textContent")
    # Enter opens the star picker; arrows move the rating and Enter commits it
    page.js("focusCell(0, 2); true")
    page.until("document.activeElement === cell(0, 2)")
    page.js("key(document.activeElement, 'Enter'); true")
    page.until("document.querySelector('.ui-grid-rating-pop .ui-rating-star')")
    assert page.js("document.querySelectorAll('.ui-grid-rating-pop .ui-rating-star').length") == 5
    page.js("key(document.activeElement, 'ArrowRight'); true")
    page.js("key(document.activeElement, 'Enter'); true")
    page.until("text('last') === '1:score:5'", timeout=5)
    page.until("cell(0, 2).querySelectorAll('.ui-grid-stars .ui-rating-star.filled').length === 5")
    # a click on a star picks it too
    page.js("focusCell(1, 2); true")
    page.until("document.activeElement === cell(1, 2)")
    page.js("key(document.activeElement, 'Enter'); true")
    page.until("document.querySelector('.ui-grid-rating-pop .ui-rating-star')")
    page.js("document.querySelectorAll('.ui-grid-rating-pop .ui-rating-star')[2].click(); true")
    page.until("text('last') === '2:score:3'", timeout=5)
    # progress edits as a number in place, and a value over the limit stays in the field marked as an error
    page.js("focusCell(0, 3); true")
    page.until("document.activeElement === cell(0, 3)")
    page.js("key(document.activeElement, 'Enter'); true")
    page.until("document.querySelector('.ui-grid-input')")
    assert page.js("document.querySelector('.ui-grid-input').value").startswith("60")
    page.js(
        "const i = document.querySelector('.ui-grid-input'); i.value = '75.5';"
        " i.dispatchEvent(new Event('input', {bubbles: true})); true"
    )
    page.js("key(document.activeElement, 'Enter'); true")
    page.until("text('last') === '1:progress:75.5'", timeout=5)
    page.until("cell(0, 3).querySelector('.ui-grid-progress > progress')?.value === 75.5")
    page.js("focusCell(1, 3); true")
    page.until("document.activeElement === cell(1, 3)")
    page.js("key(document.activeElement, 'Enter'); true")
    page.until("document.querySelector('.ui-grid-input')")
    page.js(
        "const i = document.querySelector('.ui-grid-input'); i.value = '120';"
        " i.dispatchEvent(new Event('input', {bubbles: true})); true"
    )
    page.js("key(document.activeElement, 'Enter'); true")
    page.until("document.querySelector('.ui-grid-input[aria-invalid]')")
    assert page.js("text('last')") == "1:progress:75.5"
    page.js("key(document.activeElement, 'Escape'); true")
    page.until("!document.querySelector('.ui-grid-input')")
    # the option picker shows each option in its own tone
    page.js("focusCell(0, 0); true")
    page.until("document.activeElement === cell(0, 0)")
    page.js("key(document.activeElement, 'Enter'); true")
    page.until("document.querySelector('.ui-grid-picker .ui-option')")
    tones = page.js("[...document.querySelectorAll('.ui-grid-picker .ui-option .ui-badge')].map((b) => b.className)")
    assert any("info" in name for name in tones), tones
    assert any("success" in name for name in tones), tones
    return {}


SCENARIOS: dict[str, Callable[[Page], dict[str, Any]]] = {
    "cell-types": cell_types,
    "rules": rules,
    "row-move": row_move,
}
APPS: dict[str, Callable[[], App[Any]]] = {"cell-types": app, "rules": app_rules, "row-move": app_moves}


def run_scenario(name: str) -> dict[str, Any]:
    result: dict[str, Any] = {"scenario": name}

    def drive(transport: NativeTransport) -> None:
        try:
            page = Page(transport)
            page.until("document.querySelectorAll('.ui-grid-row').length > 0", timeout=20)
            result.update(SCENARIOS[name](page), ok=True)
        except Exception as exc:  # the report goes back for the test to show
            result.update(ok=False, error=f"{type(exc).__name__}: {exc}", trace=traceback.format_exc(limit=3))
        finally:
            transport.close()

    run_native(APPS[name](), driver=drive, headless=not os.environ.get("ARDOR_SHOW"))
    return result


def child(name: str, queue: Any) -> None:
    """Runs in a process of its own (Qt wants one window system per process) and sends the result back."""
    queue.put(run_scenario(name))


if __name__ == "__main__":
    print(json.dumps(run_scenario(sys.argv[1]), ensure_ascii=False))
