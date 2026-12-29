"""Kanban swimlanes in the real (headless) window: drag across columns and lanes, keyboard across lanes, add per cell.

    uv run python tests/board/native_lanes.py lanes

Used by tests/board/test_native.py (`uv run pytest -m native`). Each scenario runs in its own process.
"""

from __future__ import annotations

import json
import os
import sys
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from native_driver import Page

from ardor import App, Kanban, KanbanCard, KanbanCell, KanbanColumn, KanbanLane, KanbanLaneMove, State, Text
from ardor.transport.native import NativeTransport, run_native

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

HELPERS = """
window.card = (id) => document.querySelector(`.ui-kanban-card[data-card="${id}"]`);
window.cell = (c, l) => document.querySelector(`.ui-kanban-col[data-col="${c}"][data-lane="${l}"]`);
window.ids = (c, l) => [...cell(c, l).querySelectorAll('.ui-kanban-card')].map((x) => x.dataset.card);
window.fire = (on, type, x, y) => on.dispatchEvent(new PointerEvent(type, {bubbles: true, cancelable: true,
  button: 0, buttons: 1, clientX: x, clientY: y}));
window.dragCard = (id, c, l, part = 0.5) => {
  const on = card(id);
  const a = on.getBoundingClientRect();
  const b = cell(c, l).querySelector('.ui-kanban-list').getBoundingClientRect();
  const x = b.left + b.width / 2;
  const y = b.top + b.height * part;
  fire(on, 'pointerdown', a.left + a.width / 2, a.top + a.height / 2);
  fire(document, 'pointermove', x, y);
  fire(document, 'pointerup', x, y);
};
window.press = (target, key) => target.dispatchEvent(new KeyboardEvent('keydown',
  {key, bubbles: true, cancelable: true}));
window.text = (k) => document.querySelector(`[data-key=${k}]`)?.textContent;
true
"""


class Board(State):
    columns: tuple[KanbanColumn, ...] = COLUMNS
    last: str = ""
    added: str = ""

    def move(self, move: KanbanLaneMove) -> None:
        self.columns = move.apply(self.columns)
        self.last = f"{move.card.id}:{move.column}:{move.lane}:{move.index}"

    def add(self, cell: KanbanCell) -> None:
        self.added = f"{cell.column}:{cell.lane}"


def view(s: Board):
    yield Kanban(s.columns, lanes=LANES, on_move=Board.move, on_add=Board.add, key="kb")
    yield Text(s.last, key="last")
    yield Text(s.added, key="added")


def app() -> App[Any]:
    return App(Board(), view)


def lanes(page: Page) -> dict[str, Any]:
    """Swimlane cells, a cross-cell drag, the keyboard crossing lanes and the cell's New button."""
    page.js(HELPERS)
    page.until("document.querySelectorAll('.ui-kanban-col').length === 4")
    assert page.js("document.querySelectorAll('.ui-kanban-colhead').length") == 2
    assert page.js("[...document.querySelectorAll('.ui-kanban-lane-title')].map(e => e.textContent).join(',')") == (
        "High,Low"
    )
    assert page.js("document.querySelector('.ui-kanban-lane-title').tagName") == "H3"
    assert page.js("!document.querySelector('[role=rowheader]')")
    assert page.js("ids('todo','high').join(',')") == "a,b"
    assert page.js("ids('todo','low').join(',')") == "c"
    assert page.js("ids('done','low').join(',')") == "d"
    assert page.js("cell('done','high').getAttribute('aria-label')") == "Done - High"
    # pointer drag from todo/high to done/low, before its card
    page.js("dragCard('a', 'done', 'low', 0.05); true")
    page.until("text('last') === 'a:done:low:0'", timeout=5)
    page.until("ids('done','low').join(',') === 'a,d'")
    assert page.js("ids('todo','high').join(',')") == "b"
    # keyboard: pick B up, ArrowDown crosses to the Low lane, Space drops
    page.js("card('b').focus(); true")
    page.until("document.activeElement === card('b')")
    page.js("press(document.activeElement, ' '); true")
    page.js("press(document.activeElement, 'ArrowDown'); true")
    page.until("ids('todo','low').join(',') === 'b,c'")
    page.js("press(document.activeElement, ' '); true")
    page.until("text('last') === 'b:todo:low:0'", timeout=5)
    page.until("[...document.querySelectorAll('.ui-live')].some(e => e.textContent.includes('Low'))")
    assert page.js("ids('todo','high').length") == 0
    # the New button in a cell sends both the column and the lane
    page.js("cell('done','high').querySelector('.ui-kanban-add').click(); true")
    page.until("text('added') === 'done:high'", timeout=5)
    return {}


SCENARIOS: dict[str, Callable[[Page], dict[str, Any]]] = {"lanes": lanes}


def run_scenario(name: str) -> dict[str, Any]:
    result: dict[str, Any] = {"scenario": name}

    def drive(transport: NativeTransport) -> None:
        try:
            page = Page(transport)
            page.until("document.querySelectorAll('.ui-kanban-card').length === 4", timeout=20)
            result.update(SCENARIOS[name](page), ok=True)
        except Exception as exc:  # the report goes back for the test to show
            result.update(ok=False, error=f"{type(exc).__name__}: {exc}", trace=traceback.format_exc(limit=3))
        finally:
            transport.close()

    run_native(app(), driver=drive, headless=not os.environ.get("ARDOR_SHOW"))
    return result


def child(name: str, queue: Any) -> None:
    """Runs in a process of its own (Qt wants one window system per process) and sends the result back."""
    queue.put(run_scenario(name))


if __name__ == "__main__":
    print(json.dumps(run_scenario(sys.argv[1]), ensure_ascii=False))
