"""What the page can send for each control: the finite values of an event, or a few samples when it has no end."""

from __future__ import annotations

import datetime as dt
import html
import json
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any, cast

from ardor.tree import Callback, Node

ANY = "*"  # the page sends nothing the handler reads: one answer for whatever comes
STEPS_MAX = 200  # a slider or a number field with more stops than this has no end for us
ROWS_MAX = 60  # rows of a table whose clicks are recorded
MONTH = 31  # days recorded on each side of the date a calendar shows


@dataclass(frozen=True, slots=True)
class Values:
    """`data` is what to try; `free` says why the page can send more than that (`None`: it cannot)."""

    data: tuple[Any, ...]
    free: str | None = None


TEXT = Values(("a", "Hello world 42", ""), "free text")
DRAG = Values((), "drag and drop")
FILES = Values((), "files")
EDITOR = Values((), "an editor")
SCROLL = Values((), "scrolling")

type Reader = Callable[[Node], Values]


def _text(node: Node) -> Values:
    """A few texts; one that fits, when the field has a mask."""
    mask = node.props.get("mask")
    if not mask:
        return TEXT
    fits = (mask if isinstance(mask, str) else mask[-1]).translate(str.maketrans("0A*", "1ax"))
    return Values((fits, ""), TEXT.free)


def flag(prop: str) -> Reader:
    """A control that flips: it only ever sends the other value."""
    return lambda node: Values((not node.props.get(prop, False),))


def one_of(prop: str, key: str | int | None = "value", current: str = "value") -> Reader:
    """One entry of the list `prop`, but the one already chosen."""

    def read(node: Node) -> Values:
        found = [entry if key is None else entry[key] for entry in node.props.get(prop, ())]
        return Values(tuple(value for value in found if value != node.props.get(current)))

    return read


def index_of(prop: str) -> Reader:
    return lambda node: Values(tuple(range(len(node.props.get(prop, ())))))


def _toggled(node: Node, values: list[Any]) -> tuple[Any, ...]:
    now = list(node.props.get("value") or ())
    return tuple([v for v in now if v != value] if value in now else [*now, value] for value in values)


def _options(node: Node) -> list[Any]:
    return [o["value"] for o in node.props.get("options", ()) if not o.get("disabled")]


def _choice(node: Node) -> Values:
    """Select, Combobox, ToggleGroup, RadioGroup."""
    values = _options(node)
    if node.props.get("multi"):
        data = _toggled(node, values)
    else:
        now = node.props.get("value")
        unselect = [None] if node.kind == "togglegroup" and not node.props.get("required") and now in values else []
        data = tuple([v for v in values if v != now] + unselect)
    return Values(data, "free text" if node.props.get("allow_create") else None)


def _stops(node: Node) -> list[Any]:
    low, high, step = (node.props.get(name) for name in ("min", "max", "step"))
    if low is None or high is None or not step or (high - low) / step > STEPS_MAX:
        return []
    return [_number(low + i * step) for i in range(round((high - low) / step) + 1)]


def _number(value: float) -> int | float:
    value = round(value, 6)
    return int(value) if value == int(value) else value


def _slider(node: Node) -> Values:
    now, stops = node.props.get("value"), _stops(node)
    if not stops:
        return Values((now,), "too many values")
    return Values(_ranges(*now, stops) if isinstance(now, list | tuple) else tuple(s for s in stops if s != now))


def _ranges(low: Any, high: Any, stops: list[Any]) -> tuple[Any, ...]:
    """One end moves at a time, and never past the other."""
    pairs = [[s, high] for s in stops if s <= high] + [[low, s] for s in stops if s >= low]
    return tuple(p for p in pairs if p != [low, high])


def _number_field(node: Node) -> Values:
    found = _slider(node)
    return found if not found.free else Values((_number((node.props.get("value") or 0) + 1),), "any number")


def _day(node: Node) -> dt.date:
    value = node.props.get("value")
    value = value[0] if isinstance(value, list | tuple) else value
    try:
        return dt.date.fromisoformat(value or "")
    except ValueError:
        return dt.date.today()


def _days(node: Node) -> list[str]:
    around = [_day(node) + dt.timedelta(days=n) for n in range(-MONTH, MONTH + 1)]
    low, high = node.props.get("min") or "", node.props.get("max") or "9999"
    return [d for d in (day.isoformat() for day in around) if low <= d <= high]


def _dates(node: Node) -> Values:
    """The month the calendar opens on and the ones around it. A range sends the second day over the first."""
    days = _days(node)
    if node.props.get("mode") == "range":
        return Values(tuple([a, b] for a, b in zip(days, days[2:], strict=False)), "date ranges")
    return Values(tuple(d for d in days if d != node.props.get("value")))


def _tags(node: Node) -> Values:
    now = list(node.props.get("value") or ())
    return Values((*_toggled(node, now), [*now, "new"]), "free text")


def _picks(node: Node) -> Values:
    """The marks of a chart: each carries what a click on it sends."""
    marks = re.findall(r'data-pick="([^"]*)"', node.props.get("svg", ""))
    return Values(tuple(json.loads(html.unescape(mark)) for mark in dict.fromkeys(marks)))


def _tree(nodes: Any) -> Iterator[dict[str, Any]]:
    for node in nodes:
        yield node
        yield from _tree(node.get("children") or ())


def _tree_rows(node: Node) -> list[dict[str, Any]]:
    return list(_tree(node.props["nodes"])) if node.kind == "tree" else node.props["rows"]


def _tree_toggle(node: Node) -> Values:
    keys = [row["id"] for row in _tree_rows(node) if row.get("children") or row.get("kids") or row.get("lazy")]
    return Values(tuple([key, opened] for key in keys for opened in (True, False)))


def _tree_pick(node: Node) -> Values:
    return Values(tuple(row["id"] for row in _tree_rows(node)))


def _rows(node: Node) -> Values:
    count = node.props.get("count", 0)
    return Values(tuple(range(min(count, ROWS_MAX))), "a long table" if count > ROWS_MAX else None)


def _sort(node: Node) -> Values:
    names = [c["name"] for c in node.props["columns"] if c.get("sortable")]
    return Values(tuple([name, down] for name in names for down in (False, True)))


def _check(node: Node) -> Values:
    ids = [row.get("_id", i) for i, row in enumerate(cast("Any", node).slice_rows(0, ROWS_MAX)["rows"])]
    return Values(tuple([i, on] for i in ids for on in (True, False)))


def _step(node: Node) -> Values:
    at, last = node.props.get("at") or 0, len(node.props["steps"]) - 1
    return Values(tuple(i for i in (at - 1, at + 1) if 0 <= i <= last))


def _slides(node: Node) -> Values:
    return Values(tuple(range(len(node.children))))


def _items(node: Node) -> Values:
    off = cast("Any", node).off
    return Values(tuple(i for i in range(len(node.data or ())) if i not in off))


def _tabs(node: Node) -> Values:
    names = [name for name, _label, *extra in node.props["tabs"] if not (extra and extra[0].get("disabled"))]
    return Values(tuple(name for name in names if name != node.props["value"]))


def _pages(node: Node) -> Values:
    return Values(tuple(n for n in range(1, node.props["pages"] + 1) if n != node.props["page"]))


def _version(node: Node) -> Values:
    at, total = node.props.get("version") or [1, 1]
    return Values(tuple(n for n in (at - 1, at + 1) if 1 <= n <= total))


def _hunks(node: Node) -> Values:
    return Values(tuple(row["g"] for row in node.props["rows"] if row["k"] == "hunk"))


NOTHING = Values((ANY,))
KINDS: dict[tuple[str, str], Reader | Values] = {
    ("breadcrumb", "click"): one_of("items", 1, "current"),
    ("calendar", "change"): _dates,
    ("carousel", "change"): _slides,
    ("chart", "pick"): _picks,
    ("chat-message", "feedback"): Values(("up", "down")),
    ("chat-message", "edit"): TEXT,
    ("chat-message", "version"): _version,
    ("chat-suggestions", "pick"): one_of("items", None),
    ("checkbox", "change"): flag("checked"),
    ("collapsible", "change"): flag("open"),
    ("combobox", "change"): _choice,
    ("command-palette", "change"): Values((True, False)),
    ("datepicker", "change"): _dates,
    ("dialog", "change"): Values((False,)),
    ("diff", "accept"): _hunks,
    ("diff", "reject"): _hunks,
    ("drawer", "change"): Values((False,)),
    ("gauge", "click"): lambda node: Values((node.props["value"],)),
    ("graph", "select"): one_of("nodes", "id"),
    ("backlinks", "open"): one_of("items", "id"),
    ("search-results", "open"): one_of("items", "id"),
    ("list", "pick"): _items,
    ("number", "change"): _number_field,
    ("outline", "select"): one_of("items", 2),
    ("pagination", "change"): _pages,
    ("popover", "change"): flag("open"),
    ("radiogroup", "change"): _choice,
    ("rating", "change"): lambda node: Values(tuple(range(1, (node.props.get("max") or 5) + 1))),
    ("select", "change"): _choice,
    ("sheet", "change"): Values((False,)),
    ("sidebar-trigger", "change"): flag("collapsed"),
    ("slider", "input"): _slider,
    ("stepper", "change"): index_of("steps"),
    ("switch", "change"): flag("checked"),
    ("table", "check"): _check,
    ("table", "check_all"): Values((True, False)),
    ("table", "pick"): _rows,
    ("table", "action"): _rows,
    ("table", "sort"): _sort,
    ("table", "filter"): Values((), "free text"),
    ("tabs", "change"): _tabs,
    ("tags", "change"): _tags,
    ("theme-toggle", "change"): Values(("light", "dark")),
    ("toggle", "change"): flag("pressed"),
    ("togglegroup", "change"): _choice,
    ("tour", "step"): _step,
    ("transfer-list", "change"): lambda node: Values(_toggled(node, _options(node)), "any subset"),
    ("sortable-list", "change"): lambda node: Values(_toggled(node, _options(node)), "drag and drop"),
    ("tree", "pick"): _tree_pick,
    ("tree", "toggle"): _tree_toggle,
    ("tree", "move"): DRAG,
    ("treetable", "pick"): _tree_pick,
    ("treetable", "toggle"): _tree_toggle,
    ("kanban", "move"): DRAG,
    ("sortable", "move"): DRAG,
    ("gantt", "change"): DRAG,
    ("eventcalendar", "move"): DRAG,
    ("resizable", "change"): lambda node: Values((list(node.props.get("sizes") or ())[::-1],), DRAG.free),
    ("sidepanel", "change"): lambda node: Values((node.props["size"] + 1,), DRAG.free),
    ("scroll", "scroll"): SCROLL,
    ("timepicker", "change"): Values(("08:15", "17:40"), "any time"),
    ("colorpicker", "change"): Values(("#112233", "#ff8800"), "any color"),
    ("key-capture", "change"): Values(("ctrl+k", "alt+x"), "any key"),
    ("otp", "change"): Values(("1", "12"), "free text"),
    ("otp", "complete"): Values((), "free text"),
    ("emoji-panel", "pick"): Values(("😀", "🚀"), "every emoji"),
    ("input", "change"): _text,
    ("input", "submit"): Values((), "free text"),
    ("input-group", "change"): TEXT,
    ("textarea", "change"): TEXT,
    ("md-editor", "change"): TEXT,
    ("chat-input", "change"): TEXT,
    ("chat-input", "submit"): Values((), "free text"),
    ("chat-input", "attach"): FILES,
    ("diff", "comment"): Values((), "free text"),
    ("command-palette", "query"): Values((), "free text"),
    ("dvform", "submit"): Values((), "free text"),
    ("appearance", "change"): Values((), "the look of the whole window"),
    ("file-drop", "click"): FILES,
    ("file-drop", "drop"): FILES,
    ("file-upload", "pick"): FILES,
    ("file-upload", "drop"): FILES,
    ("map", "click"): Values((), "map tiles from the network"),
    ("block_editor", "change"): EDITOR,
    ("block_editor", "blocks"): EDITOR,
    ("block_editor", "action"): EDITOR,
    ("code-editor", "change"): EDITOR,
    ("whiteboard", "change"): EDITOR,
    ("workspace", "change"): DRAG,
    ("flow", "change"): DRAG,
    ("flow-steps", "change"): DRAG,
    ("datagrid", "edit"): EDITOR,
    ("datagrid", "add"): EDITOR,
    ("eventcalendar", "create"): DRAG,
    ("tree", "action"): DRAG,
    ("pdf-view", "page"): Values((), "a PDF document"),
    ("pdf-view", "highlight"): Values((), "a PDF document"),
    ("terminal", "ready"): Values((), "a live terminal"),
}
CLICKS = {"approve", "back", "click", "close", "deny", "ready", "retry", "stop", "submit"}  # nothing comes with them


def _entry(entries: Any, index: str) -> dict[str, Any]:
    """The menu entry `index`, however deep it is."""
    for entry in entries if isinstance(entries, list | tuple) else ():
        if isinstance(entry, dict):
            if str(entry.get("i")) == index:
                return entry
            for inner in ("items", "sub", "menu", "options"):
                if found := _entry(entry.get(inner), index):
                    return found
        elif found := _entry(entry, index):
            return found
    return {}


def _menu_item(node: Node, index: str, callback: Callback) -> Values:
    if callback.clean is None:
        return NOTHING
    entry = _entry(node.props.get("items") or node.props.get("menus"), index)
    return Values((not entry["checked"],)) if "checked" in entry else Values((True, False))


def values_of(node: Node, event: str) -> Values:
    """What the page can send as `event` of `node`."""
    name, _, index = event.partition(":")
    if name in ("item", "link"):
        return _menu_item(node, index, node.events[event])
    known = KINDS.get((node.kind, name), NOTHING if name in CLICKS else Values((), f"{node.kind} {name}"))
    return known if isinstance(known, Values) else known(node)
