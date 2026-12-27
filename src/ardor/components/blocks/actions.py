"""The app's own entries in a `BlockEditor`: the block menu (one block or several), the `/` list and the bar over
selected text. What the page sends back is checked here against the document and the enabled entries."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from functools import partial
from typing import Any

from ...tree import Args, Node
from ..overlay import MenuItem, _menu_data, _tag
from .inline import inline_span
from .model import NO_INLINE, Block

type Handler = Callable[..., Any]
type Keys = set[int | str]
type EachBlock = Callable[[Block], Iterable[MenuItem]]

_WANTS = {  # what each handler gets after the state
    "actions": "(block_id, key)",
    "slash": "(block_id, key)",
    "group_actions": "(block_ids, key)",
    "text_actions": "(block_id, start, end, key)",
}


def _entries(raw: Iterable[Any] | None, name: str, handler: Handler | None) -> tuple[MenuItem, ...]:
    """`MenuItem`s that only name themselves: the handler of `name` gets what was picked."""
    entries = () if raw is None else tuple(raw)
    on = f"on_{name.removesuffix('s')}"
    for e in entries:
        if not isinstance(e, MenuItem) or e.on_click is not None or e.to is not None or e.href is not None:
            raise TypeError(f"BlockEditor {name}: MenuItem with no on_click, to or href; {on} gets {_WANTS[name]}")
    if entries and handler is None:
        raise ValueError(f"BlockEditor: {name} needs {on}")
    return entries


def _key(tag: object, keys: Keys) -> int | str:
    """The key (or index) of an enabled entry."""
    if not isinstance(tag, (int, str)) or isinstance(tag, bool) or tag not in keys:
        raise ValueError("invalid block action")
    return tag


def _fields(data: object, count: int) -> list[Any]:
    if not isinstance(data, (list, tuple)) or len(data) != count:
        raise ValueError("invalid block action")
    return list(data)


def _block(block_id: object, items: tuple[Block, ...]) -> Block:
    found = next((b for b in items if b.id == block_id), None)
    if found is None:
        raise ValueError("not a block this document holds")
    return found


def clean_one(items: tuple[Block, ...], keys: Keys, data: object) -> Args:
    """`[block id, key]`: a block the document holds and an enabled entry."""
    block_id, tag = _fields(data, 2)
    return Args((_block(block_id, items).id, _key(tag, keys)))


def clean_group(items: tuple[Block, ...], keys: Keys, data: object) -> Args:
    """`[[block id, ...], key]`: blocks the document holds, given in the order of the document."""
    ids, tag = _fields(data, 2)
    if not isinstance(ids, list) or not ids or not all(isinstance(i, str) for i in ids):
        raise ValueError("invalid block action")
    picked = set(ids)
    held = tuple(b.id for b in items if b.id in picked)
    if len(held) != len(ids):
        raise ValueError("not blocks this document holds")
    return Args((held, _key(tag, keys)))


def clean_text(items: tuple[Block, ...], keys: Keys, data: object) -> Args:
    """`[block id, start, end, key]`: a piece of the `text` of a block, widened to whole marks."""
    block_id, start, end, tag = _fields(data, 4)
    block = _block(block_id, items)
    if type(start) is not int or type(end) is not int or not 0 <= start < end <= len(block.text):
        raise ValueError("not a piece of the text of this block")
    if block.type not in NO_INLINE:
        start, end = inline_span(block.text, start, end)
    return Args((block.id, start, end, _key(tag, keys)))


_CLEAN = {"actions": clean_one, "slash": clean_one, "group_actions": clean_group, "text_actions": clean_text}


def _enabled(entries: tuple[MenuItem, ...]) -> Keys:
    return {_tag(e, n) for n, e in enumerate(entries) if not e.disabled}


def clean_each(items: tuple[Block, ...], keys: dict[str, Keys], data: object) -> Args:
    """`[block id, key]` when each block has its own entries: an enabled one of that block."""
    block_id, tag = _fields(data, 2)
    found = _block(block_id, items).id
    return Args((found, _key(tag, keys.get(found, set()))))


class AppEntries:
    """The entries of each place (`name -> (items, handler)`), as props of the editor and as its events. `actions` may
    be a function of the block."""

    def __init__(
        self,
        actions: tuple[Iterable[MenuItem] | EachBlock | None, Handler | None],
        **places: tuple[Iterable[MenuItem] | None, Handler | None],
    ) -> None:
        raw, self._on_each = actions
        self._each: EachBlock | None = None
        if raw is None or isinstance(raw, Iterable):
            places = {"actions": (raw, self._on_each), **places}
        elif self._on_each is None:
            raise ValueError("BlockEditor: actions needs on_action")
        else:
            self._each = raw
        self._places = {name: (_entries(raw, name, on), on) for name, (raw, on) in places.items()}
        self._keys: dict[str, Keys] = {}  # block id -> its enabled entries, from the function

    def props(self, items: tuple[Block, ...]) -> dict[str, Any]:
        out: dict[str, Any] = {name: _menu_data(entries) or None for name, (entries, _) in self._places.items()}
        return out | (self._each_props(self._each, items) if self._each else {})

    def _each_props(self, each: EachBlock, items: tuple[Block, ...]) -> dict[str, Any]:
        """The distinct lists once (`actions_lists`) and, by block id, the one it has (`actions_of`)."""
        lists: list[list[dict[str, Any]]] = []
        seen: dict[str, int] = {}
        of: dict[str, int] = {}
        for block in items:
            if not (entries := _entries(each(block), "actions", self._on_each)):
                continue
            data = _menu_data(entries)
            of[block.id] = seen.setdefault(json.dumps(data), len(lists))
            if of[block.id] == len(lists):
                lists.append(data)
            self._keys[block.id] = _enabled(entries)
        return {"actions_lists": lists or None, "actions_of": of or None}

    def listen(self, node: Node, items: tuple[Block, ...]) -> None:
        if self._each:
            node.on("action", self._on_each, clean=partial(clean_each, items, self._keys))
        for name, (entries, handler) in self._places.items():
            node.on(name.removesuffix("s"), handler, clean=partial(_CLEAN[name], items, _enabled(entries)))
