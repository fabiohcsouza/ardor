"""Boards: Kanban (cards dragged between columns) and Tour (guided step-by-step over the page)."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from typing import Any, NamedTuple

from ..icons import icon_svg
from ..tree import UNSET, Node, bind
from .content import Tone
from .overlay import _placement

type Handler = Callable[..., Any]


def _index_of(data: object, size: int, what: str) -> int:
    if isinstance(data, bool) or not isinstance(data, int) or not 0 <= data < size:
        raise ValueError(f"{what} outside the expected range")
    return data


# ---------------------------------------------------------------- Kanban


@dataclass(frozen=True, slots=True)
class KanbanCard:
    """`Kanban` card. `id` is unique on the board; `badge` is a short tag (with `tone`); `lane` is the id of the
    card's lane when the board has `lanes=`.

    ```python
    def view(s):
        card = KanbanCard("c1", "Write the release notes", "Draft by Friday.", badge="urgent", tone="warning")
        yield Kanban((KanbanColumn("todo", "To do", (card,)),))
    ```
    """

    id: str
    title: str
    description: str = ""
    badge: str = ""
    tone: Tone = "secondary"
    lane: str = ""


@dataclass(frozen=True, slots=True)
class KanbanLane:
    """`Kanban` swimlane: unique `id` and title, drawn as a row across the columns.

    ```python
    def view(s):
        lane = KanbanLane("high", "High")
        card = KanbanCard("c1", "Fix it", lane="high")
        yield Kanban((KanbanColumn("todo", "To do", (card,)),), lanes=(lane,))
    ```
    """

    id: str
    title: str


@dataclass(frozen=True, slots=True)
class KanbanColumn:
    """`Kanban` column: unique `id`, title and the cards, top to bottom.

    ```python
    def moved(s, move):
        s.columns = move.apply(s.columns)

    def view(s):
        todo = KanbanColumn("todo", "To do", (KanbanCard("c1", "Reply to Ana"), KanbanCard("c2", "Ship 2.0")))
        yield Kanban((todo, KanbanColumn("done", "Done")), on_move=moved)
    ```
    """

    id: str
    title: str
    cards: tuple[KanbanCard, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "cards", tuple(self.cards))


class KanbanMove(NamedTuple):
    """What `on_move` receives: the card (as in the data), the destination column `id` and the position in it.

    `index` counts in the column without the card (0 = top). `card, column, index = move` also works.

    ```python
    def moved(s, move):
        s.columns = move.apply(s.columns)

    def view(s):
        yield Kanban(s.columns, on_move=moved)
    ```
    """

    card: KanbanCard
    column: str
    index: int

    def apply(self, columns: Iterable[KanbanColumn]) -> tuple[KanbanColumn, ...]:
        """The columns with the card in its new place (for the handler to write to state)."""
        out = []
        for col in columns:
            cards = [c for c in col.cards if c.id != self.card.id]
            if col.id == self.column:
                cards.insert(self.index, self.card)
            out.append(replace(col, cards=tuple(cards)))
        return tuple(out)


class KanbanLaneMove(NamedTuple):
    """What `on_move` receives on a `Kanban` with `lanes=`: the `card`, the destination `column` and `lane` ids, and
    the position in that cell.

    `index` counts in the destination cell without the card (0 = top). The card's `lane` changes too.

    ```python
    def moved(s, move):
        s.columns = move.apply(s.columns)

    lanes = (KanbanLane("high", "High"),)

    def view(s):
        yield Kanban(s.columns, lanes=lanes, on_move=moved)
    ```
    """

    card: KanbanCard
    column: str
    lane: str
    index: int

    def apply(self, columns: Iterable[KanbanColumn]) -> tuple[KanbanColumn, ...]:
        """The columns with the card in its new column and lane (for the handler to write to state)."""
        moved = replace(self.card, lane=self.lane)
        out = []
        for col in columns:
            cards = [c for c in col.cards if c.id != self.card.id]
            if col.id == self.column:
                cell = [c for c in cards if c.lane == self.lane]
                if self.index < len(cell):
                    cards.insert(cards.index(cell[self.index]), moved)
                elif cell:
                    cards.insert(cards.index(cell[-1]) + 1, moved)
                else:
                    cards.append(moved)
            out.append(replace(col, cards=tuple(cards)))
        return tuple(out)


class KanbanCell(NamedTuple):
    """Where a "New" button on a `Kanban` with `lanes=` sits: the `column` and `lane` ids.

    ```python
    class Board(State):
        picked: str = ""

        def add(self, cell: KanbanCell):
            self.picked = f"{cell.column}:{cell.lane}"

    state = Board()
    lane = KanbanLane("high", "High")
    columns = (KanbanColumn("todo", "To do", (KanbanCard("c1", "One", lane="high"),)),)

    def view(s):
        yield Kanban(columns, lanes=(lane,), on_add=Board.add)
    ```
    """

    column: str
    lane: str


def _clean_move(data: object, columns: tuple[KanbanColumn, ...], shown: Callable[[KanbanCard], bool]) -> KanbanMove:
    """Validate `[card id, column id, position]` against the current data.

    The position arrives counted among the visible cards; it leaves counted in the whole column, so the filter
    does not lose the hidden ones.
    """
    card, target, index = _named_move(data, columns)
    rest = [c for c in target.cards if c.id != card.id]
    seen = [c for c in rest if shown(c)]
    if not shown(card) or not _is_position(index, len(seen)):
        raise ValueError("invalid card position")
    return KanbanMove(card, target.id, _column_position(rest, seen, index))


def _named_move(data: object, columns: tuple[KanbanColumn, ...]) -> tuple[KanbanCard, KanbanColumn, Any]:
    """The card and the column the page names, and the position as it came."""
    if not isinstance(data, (list, tuple)) or len(data) != 3:
        raise ValueError("invalid card move")
    card_id, column_id, index = data
    cards = {c.id: c for col in columns for c in col.cards}
    target = next((col for col in columns if col.id == column_id), None)
    if not isinstance(card_id, str) or card_id not in cards or target is None:
        raise ValueError("unknown card or column")
    return cards[card_id], target, index


def _is_position(index: object, length: int) -> bool:
    return not isinstance(index, bool) and isinstance(index, int) and 0 <= index <= length


def _column_position(rest: list[KanbanCard], seen: list[KanbanCard], index: int) -> int:
    """The position among the visible cards as a position in the whole column."""
    if index < len(seen):
        return rest.index(seen[index])
    return rest.index(seen[-1]) + 1 if seen else len(rest)


def _move_parts(data: object, length: int) -> tuple[Any, ...]:
    if not isinstance(data, (list, tuple)) or len(data) != length:
        raise ValueError("invalid card move")
    return tuple(data)


def _move_targets(
    columns: tuple[KanbanColumn, ...],
    lane_ids: set[str],
    card_id: Any,
    column_id: Any,
    lane_id: Any,
) -> tuple[KanbanCard, KanbanColumn, str]:
    cards = {c.id: c for col in columns for c in col.cards}
    target = next((col for col in columns if col.id == column_id), None)
    card = cards.get(card_id) if isinstance(card_id, str) else None
    if card is None or target is None or not isinstance(lane_id, str) or lane_id not in lane_ids:
        raise ValueError("unknown card, column or lane")
    return card, target, lane_id


def _placed(cell: list[KanbanCard], seen: list[KanbanCard], index: int) -> int:
    if index < len(seen):
        return cell.index(seen[index])
    return cell.index(seen[-1]) + 1 if seen else len(cell)


def _clean_lane_move(
    data: object,
    columns: tuple[KanbanColumn, ...],
    lanes: tuple[KanbanLane, ...],
    shown: Callable[[KanbanCard], bool],
) -> KanbanLaneMove:
    """Validate `[card id, column id, lane id, position]` against the current data."""
    card_id, column_id, lane_id, index = _move_parts(data, 4)
    card, target, lane_id = _move_targets(columns, {lane.id for lane in lanes}, card_id, column_id, lane_id)
    rest = [c for c in target.cards if c.id != card.id]
    cell = [c for c in rest if c.lane == lane_id]
    seen = [c for c in cell if shown(c)]
    if not shown(card) or not _is_position(index, len(seen)):
        raise ValueError("invalid card position")
    return KanbanLaneMove(card, target.id, lane_id, _placed(cell, seen, index))


def _clean_card(data: object, columns: tuple[KanbanColumn, ...], shown: Callable[[KanbanCard], bool]) -> KanbanCard:
    card = next((k for col in columns for k in col.cards if k.id == data and shown(k)), None)
    if card is None:
        raise ValueError("unknown card")
    return card


def _clean_column(data: object, columns: tuple[KanbanColumn, ...]) -> str:
    if not isinstance(data, str) or data not in {c.id for c in columns}:
        raise ValueError("unknown column")
    return data


def _clean_cell(data: object, columns: tuple[KanbanColumn, ...], lanes: tuple[KanbanLane, ...]) -> KanbanCell:
    if not isinstance(data, (list, tuple)) or len(data) != 2:
        raise ValueError("invalid card column")
    column_id, lane_id = data
    if (
        not isinstance(column_id, str)
        or column_id not in {c.id for c in columns}
        or not isinstance(lane_id, str)
        or lane_id not in {lane.id for lane in lanes}
    ):
        raise ValueError("unknown column or lane")
    return KanbanCell(column_id, lane_id)


def _check_lanes(lanes: tuple[KanbanLane, ...]) -> set[str]:
    if not all(isinstance(lane, KanbanLane) for lane in lanes):
        raise ValueError("Kanban lanes must be KanbanLane instances")
    lane_ids = {lane.id for lane in lanes}
    if not all(isinstance(i, str) for i in lane_ids) or len(lane_ids) != len(lanes):
        raise ValueError("Kanban lane ids must be unique text")
    return lane_ids


def _check_card_lanes(columns: tuple[KanbanColumn, ...], lane_ids: set[str]) -> None:
    for col in columns:
        for card in col.cards:
            if lane_ids and card.lane not in lane_ids:
                raise ValueError(f"card {card.id!r} has unknown lane {card.lane!r}")
            if not lane_ids and card.lane:
                raise ValueError(f"card {card.id!r} sets lane= but the board has no lanes")


def _check_board(columns: tuple[KanbanColumn, ...], lanes: tuple[KanbanLane, ...] = ()) -> None:
    ids = [c.id for c in columns]
    cards = [card.id for col in columns for card in col.cards]
    if not all(isinstance(i, str) for i in (*ids, *cards)):
        raise ValueError("Kanban column and card ids must be text")
    if len(set(ids)) != len(ids) or len(set(cards)) != len(cards):
        raise ValueError("Kanban column and card ids must be unique")
    _check_card_lanes(columns, _check_lanes(lanes))


def _card_json(card: KanbanCard, with_lane: bool = False) -> dict[str, str]:
    fields = {"id": card.id, "title": card.title, "description": card.description, "badge": card.badge}
    out = {**{k: v for k, v in fields.items() if v}, "tone": card.tone}
    if with_lane:
        out["lane"] = card.lane
    return out


def _flag(value: Any) -> bool | None:
    return True if value else None


def _kanban_data(
    cols: tuple[KanbanColumn, ...], with_lane: bool, shown: Callable[[KanbanCard], bool]
) -> list[dict[str, Any]]:
    return [
        {"id": c.id, "title": c.title, "cards": [_card_json(k, with_lane) for k in c.cards if shown(k)]} for c in cols
    ]


def _lanes_json(lanes: tuple[KanbanLane, ...]) -> list[dict[str, str]] | None:
    return [{"id": lane.id, "title": lane.title} for lane in lanes] if lanes else None


def _bind_kanban(
    node: Kanban,
    cols: tuple[KanbanColumn, ...],
    lanes: tuple[KanbanLane, ...],
    shown: Callable[[KanbanCard], bool],
    on_move: Handler | None,
    on_add: Handler | None,
    on_open: Handler | None,
) -> None:
    if lanes:
        node.on("move", on_move, clean=lambda data: _clean_lane_move(data, cols, lanes, shown))
        node.on("add", on_add, clean=lambda data: _clean_cell(data, cols, lanes))
    else:
        node.on("move", on_move, clean=lambda data: _clean_move(data, cols, shown))
        node.on("add", on_add, clean=lambda data: _clean_column(data, cols))
    node.on("open", on_open, clean=lambda data: _clean_card(data, cols, shown))


class Kanban(Node):
    """Board of columns with cards that drag, within a column and between columns.

    `Kanban(s.columns, on_move=Board.move)`: `on_move(state, move)` receives a `KanbanMove` (`card`, `column`,
    `index`) already validated against `columns`; the handler writes the new columns (`move.apply(columns)`). Without
    `on_move` the board is read-only. `on_open(state, card)` runs on a click or Enter on a card (to show it in a
    `Dialog` or `Sheet`); with it, only Space picks a card up. `on_add(state, column)` puts a "New" button at the foot
    of each column and receives the `id` of the column whose button was pressed.
    `filter=` (card -> bool) hides cards without removing them from the data: the
    move `index` still holds in the whole column. Drag with the mouse (the card follows the pointer and the
    neighbors make room) or a finger that first rests on the card, so that a swipe scrolls. By keyboard, Space picks
    up and drops, arrows move, Esc cancels; each step is announced.
    `lanes=` adds a second grouping level: a `KanbanLane` per swimlane row, each card with its `lane` id, cells
    for every column and lane. Moves become `KanbanLaneMove` (`card`, `column`, `lane`, `index`); arrows at the top or
    bottom of a cell cross to the lane above or below. The "New" button of each cell is still a handler of
    `on_add`, now receiving a `KanbanCell` (`column`, `lane`). Without lanes the move and add types stay
    `KanbanMove` and the column id.
    """

    kind = "kanban"

    def __init__(
        self,
        columns: Iterable[KanbanColumn],
        *,
        lanes: Iterable[KanbanLane] = (),
        on_move: Handler | None = None,
        on_open: Handler | None = None,
        on_add: Handler | None = None,
        filter: Callable[[KanbanCard], bool] | None = None,
        label: str | None = None,
        **props: Any,
    ) -> None:
        cols = tuple(columns)
        lane_list = tuple(lanes)
        _check_board(cols, lane_list)
        shown = filter or (lambda card: True)
        super().__init__(
            columns=_kanban_data(cols, bool(lane_list), shown),
            lanes=_lanes_json(lane_list),
            label=label,
            movable=_flag(on_move),
            openable=_flag(on_open),
            addable=_flag(on_add),
            add_icon=icon_svg("plus") if on_add else None,
            grip_icon=icon_svg("grip-vertical"),
            **props,
        )
        _bind_kanban(self, cols, lane_list, shown, on_move, on_add, on_open)


# ---------------------------------------------------------------- Tour

_SIDES = ("top", "bottom", "left", "right")


@dataclass(frozen=True, slots=True)
class TourStep:
    """A `Tour` step: `target` is the `key` (or the element `id`) to highlight; `side` is the side of the bubble.

    ```python
    def view(s):
        yield Button("Invite", key="invite")
        yield Tour((TourStep("invite", "Invite the team", "Start by adding the people you work with."),))
    ```
    """

    target: str
    title: str
    text: str = ""
    side: str = "bottom"

    def __post_init__(self) -> None:
        if not self.target:
            raise ValueError("TourStep needs a target")
        _placement(self.side, "center")


class Tour(Node):
    """Guided step-by-step: cuts out the current step element and puts beside it a bubble with title, text,
    "n of m" and Back, Next (Done on the last) and Skip.

    `Tour([TourStep("field", "Name", "Start here.")], step=Dash.tour, on_step=..., on_close=...)`.
    `step` is the index in state (`None` = closed); `bind` as in the other controls: with a field, writing is
    automatic; with a value, `on_step(state, index)` and `on_close(state)` change the state. The target is found by the
    node `key`; the page scrolls to it. Esc closes, ← and → navigate and focus stays trapped in the bubble.
    """

    kind = "tour"

    def __init__(
        self,
        steps: Iterable[TourStep],
        *,
        step: Any = None,
        on_step: Handler | None = None,
        on_close: Handler | None = None,
        **props: Any,
    ) -> None:
        items = tuple(steps)
        current, setter = bind(step, kind="Tour")
        if current is not None:
            _index_of(current, len(items), "step")
        data = [{"target": s.target, "title": s.title, "text": s.text, "side": s.side} for s in items]
        super().__init__(steps=data, step=current, **props)
        self.on("step", on_step or setter, clean=lambda data: _index_of(data, len(items), "step"))
        self.on("close", on_close or setter, UNSET if on_close else None)  # the setter writes `None`: closed
