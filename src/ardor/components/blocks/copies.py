"""`BlockEditor(on_copy_view=)` and `on_paste_view`: the app copies what is behind each view block the page
duplicated, pasted from the same editor, or pasted from another editor.

The page's change names the source of each new view (`copies`, new id -> source id; `wire.py` checks it) and,
for a paste from another editor, the key of that editor (`pastes`, new id -> source key). The app's handler runs
once for each, in document order, and then the handler of the event, in the same draft (`Around`).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ...tree import Around
from .model import Block
from .wire import Removed

type Handler = Callable[..., Any]


def copying(
    copy: Handler,
    clean: Callable[[Any], tuple[Block, ...]],
    items: tuple[Block, ...],
    removed: Removed,
    shape: Callable[[tuple[Block, ...]], Any],
    paste: Handler | None = None,
) -> Callable[[Any], Around]:
    """The `clean` of an edit event: `copy` for each new view from this document, `paste` for each from another
    editor, then the event's handler with `shape(document)`."""

    def cleaned(data: Any) -> Around:
        known = set(removed.blocks) | {b.id for b in items}  # before `clean` records what this change removes
        new = clean(data)
        ids = [b.id for b in new if b.type == "view" and b.id not in known]
        n = data.get("n") if isinstance(data, dict) else None
        if ids and isinstance(n, str) and n == removed.failed:
            raise ValueError("on_copy_view failed for this change")  # its second event, `change` after `blocks`

        def run(call: Callable[..., None], then: Callable[[Any], Any]) -> Any:
            if ids and paste is not None:
                copies = data.get("copies", {})
                pastes = data.get("pastes", {})
                own = [i for i in ids if i not in pastes]
                other = [i for i in ids if isinstance(pastes.get(i), str)]
                if own:
                    removed.failed = n
                    call(copy, [(copies[i], i) for i in own])
                    removed.failed = None
                if other:
                    removed.failed = n
                    call(paste, [(copies.get(i, ""), i, pastes[i]) for i in other])
                    removed.failed = None
            elif ids:
                removed.failed = n
                call(copy, [(data["copies"][i], i) for i in ids])
                removed.failed = None
            result = then(shape(new))
            for i in ids:  # the document has had it: it may come back (undo, resend) with no other call
                removed.blocks[i] = Block(i, "view")
            return result

        return Around(run)

    return cleaned
