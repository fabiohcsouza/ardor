"""Sortable: a column whose children, of any kind, are reordered by drag or keyboard, also between containers.

The page only proposes a move. Python checks it against the tree on screen and the app's handler changes the order.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from typing import Any, Literal, NamedTuple

from ..effects.effects import screen_tree
from ..icons import icon_svg
from ..tree import Node

type Handler = Callable[..., Any]
type Key = str | int


def _take(lists: Mapping[Any, Iterable[Any]], key: Key) -> dict[Any, tuple[Any, ...]]:
    """`lists` as tuples, without the item `key`, which must be in one of them."""
    before = {name: tuple(keys) for name, keys in lists.items()}
    if not any(key in keys for keys in before.values()):
        raise ValueError(f"SortMove: no item {key!r}")
    return {name: tuple(k for k in keys if k != key) for name, keys in before.items()}


class SortMove(NamedTuple):
    """What `Sortable(on_move=...)` receives: item `key` goes `before` or `after` the item `target`, or `into` the
    container `target`, which is empty. `key, target, place = move` also works.

    ```python
    def move(s, change):
        s.tasks = change.apply(s.tasks)

    def view(s):
        with Sortable(key="todo", on_move=move, label="To do"):
            for task in s.tasks["todo"]:
                yield Item(task, key=task)
    ```
    """

    key: Key
    target: Key
    place: Literal["before", "after", "into"]

    def apply(self, lists: Mapping[Any, Iterable[Any]]) -> dict[Any, tuple[Any, ...]]:
        """`lists` (the item keys of each container, in order) with the move done."""
        out = _take(lists, self.key)
        if self.place == "into" and self.target in out:
            out[self.target] += (self.key,)
            return out
        for name, keys in out.items():
            if self.place != "into" and self.target in keys:
                at = keys.index(self.target) + (self.place == "after")
                out[name] = (*keys[:at], self.key, *keys[at:])
                return out
        raise ValueError(f"SortMove: nothing with the key {self.target!r} to go {self.place}")


class _SortItem(Node):
    """The box `Sortable` puts around a child: its grip and the child, untouched."""

    kind = "sortable-item"

    def __init__(self, child: Node, item: Key) -> None:
        super().__init__(child, key=f"{item}:item", item=str(item), grip_icon=icon_svg("grip-vertical"))
        self.item = item


class Sortable(Node):
    """A column whose children are reordered by dragging their grip: cards, rows, forms, other `Sortable`s.

    `with Sortable(key="todo", group="board", on_move=Board.move, label="To do"): ...`

    Each child with a `key=` gets a grip; one without a key stays where it is. Containers with the same `group`
    exchange items, also when one is inside an item of the other; without `group` the items stay in this one. The keys
    of the items are unique in the whole group. `on_move(state, move)` runs on the container that receives the item,
    with a `SortMove` (`key`, `target`, `place`) already checked; `move.apply(lists)` gives the new order. Nothing moves
    until the state does.
    Keyboard, on the grip: Space picks up and drops, up and down go through every place, also into and out of nested
    containers, left and right go to the previous and next container, Esc cancels. `label` names the container in the
    announcements. `grip="hover"` shows the grip only under the pointer or with the focus, over the end of the row,
    so the rows are not indented (a list in a `Sidebar`).
    """

    kind = "sortable"

    def __init__(
        self,
        *children: Any,
        key: Key,
        on_move: Handler,
        group: str | None = None,
        label: str | None = None,
        gap: int | str = 2,
        grip: Literal["always", "hover"] = "always",
        **props: Any,
    ) -> None:
        if grip not in ("always", "hover"):
            raise ValueError(f'Sortable: grip must be "always" or "hover", got {grip!r}')
        shown = "hover" if grip == "hover" else None
        super().__init__(*children, key=key, group=group, label=label, gap=gap, grip=shown, **props)
        self.name = key
        self._wrap()
        self.on("move", on_move, clean=self._clean_move)

    def __exit__(self, *exc: object) -> None:
        super().__exit__(*exc)
        self._wrap()

    def _wrap(self) -> None:
        self.children = [c if c.key is None or isinstance(c, _SortItem) else _SortItem(c, c.key) for c in self.children]

    def _items(self) -> dict[str, Key]:
        return {str(c.item): c.item for c in self.children if isinstance(c, _SortItem)}

    def _clean_move(self, data: Any) -> SortMove:
        match data:
            case [str(key), str(target), "before" | "after" as place]:
                pass
            case [str(key), None as target, "into" as place]:
                pass
            case _:
                raise ValueError("invalid move")
        items, around = self._group_items()
        if key not in items:
            raise ValueError(f"unknown item {key!r}")
        if key in around:
            raise ValueError(f"{key!r} cannot go inside itself")
        if target is None:
            return SortMove(items[key], self.name, "into")
        own = self._items()
        if target not in own or target == key:
            raise ValueError(f"unknown target {target!r}")
        return SortMove(items[key], own[target], place)

    def _group_items(self) -> tuple[dict[str, Key], frozenset[str]]:
        """Every item of the group on screen, and those this container is inside of."""
        items: dict[str, Key] = {}
        around: frozenset[str] = frozenset()

        def visit(node: Node, above: frozenset[str]) -> None:
            nonlocal around
            related = node is self or (self.props.get("group") is not None and _group(node) == self.props["group"])
            if node is self:
                around = above
            for child in node.children:
                if not related or not isinstance(child, _SortItem):
                    visit(child, above)
                    continue
                name = str(child.item)
                if name in items:
                    raise ValueError(f"key={name!r} is repeated in the group; each item needs a unique one")
                items[name] = child.item
                visit(child, above | {name})

        visit(screen_tree() or self, frozenset())
        return items, around


def _group(node: Node) -> str | None:
    return node.props.get("group") if isinstance(node, Sortable) else None
