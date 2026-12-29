"""The Kanban page."""

from __future__ import annotations

from ardor import Badge, Dialog, Kanban, Text

from ...components import demo, page
from ...registry import docs
from .state import BoardState


def kanban_basic(s):
    yield Kanban(s.board.columns, on_move=BoardState.move, on_open=BoardState.open, label="Sprint board")
    yield Text(s.board.last, muted=True, size="sm")
    card = s.board.opened
    if card:
        with Dialog(open=BoardState.showing, title=card.title, description=card.description or "No description."):
            if card.badge:
                yield Badge(card.badge, tone=card.tone)


def kanban_lanes(s):
    yield Kanban(
        s.board.lane_columns,
        lanes=s.board.lanes,
        on_move=BoardState.move_lane,
        label="Sprint board with lanes",
    )
    yield Text(s.board.last_lane, muted=True, size="sm")


def kanban_readonly(s):
    yield Kanban(s.board.columns, label="Read-only board")


@docs("board", "Kanban")
def kanban(s):
    yield page(
        "Kanban",
        "Columns of cards. Drag with the mouse (neighbors make room) or use the keyboard: Space picks up and drops, "
        "the arrows move, Esc cancels, and each step is announced. Add `lanes` for a second grouping: the arrows "
        "cross lanes at the edge of a cell.",
        demo(
            kanban_basic,
            "Default",
            "`on_move` receives a `KanbanMove`; `move.apply(columns)` returns the new board. Click a card (or "
            "press Enter on it) and `on_open` receives the card: here it opens in a `Dialog`.",
        ),
        demo(
            kanban_lanes,
            "Swimlanes",
            "Each `KanbanCard(lane=...)` sits in one `KanbanLane`. Drag across columns and lanes, or use Space and "
            "the arrows. `on_move` receives a `KanbanLaneMove(card, column, lane, index)`; `move.apply(columns)` "
            "returns the new board.",
        ),
        demo(kanban_readonly, "Read only", "Without `on_move` the cards cannot be dragged."),
        props={
            "columns": "List of `KanbanColumn(id, title, cards=[KanbanCard(id, title, ...)])`; with lanes each "
            "`KanbanCard` also takes `lane`.",
            "lanes": "List of `KanbanLane(id, title)` for a board with a second grouping level.",
            "on_move": "Handler `(state, move)`: a `KanbanMove`, or a `KanbanLaneMove` with lanes; Python checks "
            "ids and position against `columns` and `lanes`.",
            "on_add": "Handler `(state, cell)` with a `KanbanCell(column, lane)` for a cell's New button.",
            "on_open": "Handler `(state, card)` for a click or Enter on a card. With it, only Space picks a card up.",
            "filter": "Function `(card) -> bool` that hides cards without removing them from the data.",
            "label": "Board name for screen readers.",
        },
        also=("KanbanColumn", "KanbanCard", "KanbanMove", "KanbanLane", "KanbanLaneMove", "KanbanCell"),
    )
