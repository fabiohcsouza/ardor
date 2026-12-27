"""Records a demo: every state its clicks reach and what each answer sends, so a page can replay it with no server.

A state is the tree the view draws, without the node ids (they depend on the path taken), plus the `State` behind it.
Two paths that end in the same place are one state, and the page works out the patches from the tree it shows.
"""

from __future__ import annotations

import inspect
import json
from collections import deque
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any, cast

from ardor import App, State
from ardor.components.blocks import blocks
from ardor.effects.effects import MAIN
from ardor.showcase.app import build_app
from ardor.showcase.components.demo import Demo, stage
from ardor.showcase.pages.embeds import state as embeds
from ardor.tree import Callback, Node

from .events import ANY, values_of
from .take import Take, Tape, UnrecordableError

STATES_MAX = 200
EVENTS_MAX = 3_000
BYTES_MAX = 600_000
MANY = 20  # an event with more values than this is sampled first
SAMPLE = 6
RECORD_S = 120  # a demo that takes longer than this is a fault in the recorder
ROWS_MAX = 500  # rows of a table kept in the page
DEPTH_MIN = 2  # a cut recording is still worth it when everything this many clicks deep is there
CLOSED = {"dialog", "sheet", "drawer", "command-palette"}  # shut, nothing inside them can be clicked
TREE_OPS = {"set", "insert", "remove", "replace", "order"}  # the page derives these from the two trees
PAGE_OPS = {"toast", "dialog", "copy", "focus", "scroll", "send", "echo", "open_url", "theme"}  # and replays these
NETWORK = {"map": "map tiles from the network", "terminal": "a live terminal"}


@dataclass(frozen=True, slots=True)
class Moment:
    """What to put back in the session to try another click from the same place."""

    state: State
    tree: Node
    theme: str
    lazy: dict[Any, Node]
    tables: dict[int, Any]


@dataclass(slots=True)
class Place:
    """A state of the recording."""

    moment: Moment
    root: int
    depth: int
    answers: dict[str, dict[str, Any]] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Recording:
    """`reason` is why the demo stays a picture; `None` when it is live."""

    data: dict[str, Any]
    config: dict[str, Any]
    media: dict[str, Path]
    reason: str | None = None
    cut: bool = False  # stopped at a limit
    states: int = 1
    answers: int = 0


def _js_numbers(value: Any) -> Any:
    """`5.0` as `5`: the page has one kind of number."""
    if isinstance(value, dict):
        return {name: _js_numbers(one) for name, one in value.items()}
    if isinstance(value, list | tuple):
        return [_js_numbers(one) for one in value]
    return int(value) if isinstance(value, float) and value.is_integer() else value


def sent(data: Any) -> str:
    """What the page sends, as the text its answer is found by."""
    return data if data == ANY else dumps(_js_numbers(data))


def dumps(value: Any) -> str:
    """JSON as `JSON.stringify` writes it, so the page finds an answer by the text of what it sends."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


class Shelf:
    """Equal values once, by number."""

    def __init__(self) -> None:
        self.numbers: dict[str, int] = {}

    def put(self, value: Any) -> int:
        return self.numbers.setdefault(dumps(value), len(self.numbers))

    def items(self) -> list[Any]:
        return [json.loads(text) for text in self.numbers]


def preorder(node: Node) -> Iterator[Node]:
    yield node
    for child in node.children:
        yield from preorder(child)


def reachable(node: Node, at: int = 0) -> Iterator[tuple[int, Node]]:
    """The nodes a person can click, with their place in the tree."""
    shut = node.kind in CLOSED and not node.props.get("open")
    if not shut and not node.props.get("disabled") and not node.props.get("loading"):
        yield at, node
    at += 1
    for child in node.children:
        if not shut:
            yield from reachable(child, at)
        at += sum(1 for _ in preorder(child))


def demos_of(view: Callable[..., Any], state: State) -> dict[str, Any]:
    """The arguments of the `page(...)` a showcase view yields: name, description, demos, props, also."""
    return inspect.getgeneratorlocals(next(view(state)))


@cache
def showcase() -> App[Any]:
    """One app for every recording: a session starts from its first `State`, which never changes."""
    app = build_app()
    embeds.REAL = False  # the small fake terminal: the shell of who builds the site must not be in a picture
    blocks.CLIP_TOKEN = __name__  # random in each run, and written in the page
    return app


def record(slug: str, demo: Demo) -> Recording:
    return Recorder(slug, lambda state: stage(demo, state)).run()


class Recorder:
    """Walks one demo, breadth first, on a session of its own."""

    def __init__(self, slug: str, view: Callable[..., Any]) -> None:
        app = showcase()
        app.view = view
        self.tape = Tape()
        self.session = Take(app, cast("Any", self.tape))
        self.session.page = slug
        self.nodes, self.maps = Shelf(), Shelf()
        self.places: list[Place] = []
        self.known: dict[tuple[int, str], list[int]] = {}
        self.popups: list[dict[str, Callback]] = []
        self.todo: deque[tuple[int, int | str, str, tuple[Any, ...]]] = deque()  # place, node, event, values
        self.asked: set[tuple[int, str]] = set()  # popups whose answers a state already has in line
        self.answers = 0
        self.missing: list[int] = []  # how deep each state with an answer left out is

    def run(self) -> Recording:
        try:
            outcome = self.session.submit(self._outcome).result(RECORD_S)
        finally:
            self.session.stop()
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    def _outcome(self) -> Recording | Exception:
        """On the session's own thread, where `raise` would stop its queue."""
        try:
            return self._record()
        except Exception as exc:
            return exc

    # ------------------------------------------------------------ the session, back and forth

    def _record(self) -> Recording:
        self.session._mount()
        try:
            self._refuse_network()
            self._shelve(self._now().tree)  # refuses a tree too large for the page
            if (local := self._local()) is not None:
                return self._done({"local": local}, answers=len(local))
            self._arrive(0)
            self._walk()
        except UnrecordableError as why:
            return self._done({}, reason=str(why))
        return self._finish()

    def _done(self, extra: dict[str, Any], reason: str | None = None, **counts: int) -> Recording:
        if reason is None and "nodes" not in extra:  # a demo that does everything by itself: one state
            self.nodes = Shelf()
            root = self._shelve(self._now().tree)
            extra = {"nodes": self.nodes.items(), "places": [[root, 0]], "maps": [], "answers": [{}], **extra}
        return Recording(extra, self.tape.config, self.tape.media, reason, bool(self.missing), **counts)

    def _finish(self) -> Recording:
        tables = Shelf()
        places = [
            [p.root, tables.put({key: self.maps.put(found) for key, found in p.answers.items()})] for p in self.places
        ]
        data = {"nodes": self.nodes.items(), "places": places, "maps": self.maps.items(), "answers": tables.items()}
        if len(dumps(data)) > BYTES_MAX or not self._worth():
            return self._done({}, reason="too many states", states=len(places), answers=self.answers)
        return self._done(data, states=len(places), answers=self.answers)

    def _worth(self) -> bool:
        """Every answer of the first clicks is there."""
        return min(self.missing, default=DEPTH_MIN) >= DEPTH_MIN

    def _now(self) -> Moment:
        screen = self.session.screens[MAIN]
        return Moment(
            self.session.state, cast("Node", screen.tree), self.session.theme, screen.lazy_cache, screen.tables
        )

    def _back(self, moment: Moment) -> None:
        screen = self.session.screens[MAIN]
        self.session.state, self.session.theme = moment.state, moment.theme
        screen.tree, screen.lazy_cache, screen.tables = moment.tree, moment.lazy, moment.tables
        self.session._index(screen, moment.tree)
        self.tape.patches.clear()

    def _fire(self, ref: int | str, name: str, data: Any) -> list[list[Any]]:
        """Runs one event and gives the patches it sent."""
        if isinstance(ref, str):
            self.session.screens[MAIN].handlers[ref] = self.popups[int(ref[1:])]
        self.session._event(ref, name, None if data == ANY else data)
        patches = self.tape.patches[:]
        self.tape.patches.clear()
        return patches

    # ------------------------------------------------------------ what the page does by itself

    def _refuse_network(self) -> None:
        for node in preorder(self._now().tree):
            if node.kind in NETWORK:
                raise UnrecordableError(NETWORK[node.kind])

    def _local(self) -> dict[str, str | None] | None:
        """The prop each event writes on its own control, when no event of the demo does anything else."""
        start, props = self._now(), {}
        events = [(at, node.id, name) for at, node in reachable(start.tree) for name in node.events]
        try:
            for _twice in range(2):  # the second round starts with every value changed: a rule over two fields shows
                for at, ref, name in events:
                    node = next(n for n in preorder(self._now().tree) if n.id == ref)
                    values = values_of(node, name)
                    if not values.data:
                        return None
                    for data in values.data:
                        props[f"{at}|{name}"] = self._own_prop(ref, data, self._fire(ref, name, data))
        except UnrecordableError, LookupError:
            return None
        finally:
            self._back(start)
        return props

    def _own_prop(self, ref: int, data: Any, patches: list[list[Any]]) -> str | None:
        if data == ANY and patches:
            raise LookupError("a click that changes the screen")
        if not patches:
            return None
        if len(patches) > 1 or patches[0][:2] != ["set", ref] or dumps(patches[0][3]) != dumps(data):
            raise LookupError("more than its own value")
        return cast("str", patches[0][2])

    # ------------------------------------------------------------ the walk

    def _shelve(self, node: Node) -> int:
        """Puts the tree on the shelf from the leaves up and gives the number of its root."""
        kids = [self._shelve(child) for child in node.children]
        props, rows = node.props, None
        if node.data is not None and hasattr(node, "slice_rows"):
            rows = cast("Any", node).slice_rows(0, ROWS_MAX)["rows"]
            if len(node.data) > ROWS_MAX:
                raise UnrecordableError("a long table")
            props = props | {"version": self.nodes.put(["rows", rows])}
        return self.nodes.put([node.kind, props, sorted(node.events), node.key, kids, rows])

    def _arrive(self, depth: int) -> int | None:
        """The number of the state the session is in now, new or known; `None` when there is no room for a new one."""
        moment = self._now()
        key = (self._shelve(moment.tree), moment.theme)
        for number in self.known.setdefault(key, []):
            if self.places[number].moment.state == moment.state:
                return number
        if len(self.places) >= STATES_MAX:
            return None
        self.places.append(Place(moment, key[0], depth))
        number = len(self.places) - 1
        self.known[key].append(number)
        for at, node in reachable(moment.tree):
            for name in sorted(node.events):
                self._plan(number, at, node, name)
        return number

    def _plan(self, number: int, at: int, node: Node, name: str) -> None:
        values = values_of(node, name)
        if values.free is not None:
            raise UnrecordableError(values.free)
        self.todo.append((number, node.id, f"{at}|{name}", values.data))

    def _walk(self) -> None:
        while self.todo and self.answers < EVENTS_MAX and self._worth():
            number, ref, key, values = self.todo.popleft()
            place = self.places[number]
            place.answers[key] = found = {}
            if len(values) > MANY:
                found |= self._borrowed(number, ref, key, values)
            for data in values:
                if (text := sent(data)) in found:
                    continue
                if (answer := self._try(number, ref, key, data)) is None:
                    self.missing.append(place.depth)
                else:
                    found[text] = answer
        self.missing.extend(self.places[number].depth for number, *_ in self.todo)

    def _try(self, number: int, ref: int | str, key: str, data: Any) -> Any:
        """The state one event leads to, with the patches that are not about the tree when there are any."""
        place = self.places[number]
        self._back(place.moment)
        patches = self._fire(ref, key.split("|")[1], data)
        self.answers += 1
        if (target := self._arrive(place.depth + 1)) is None:
            return None
        extra = [self._extra(target, p) for p in patches if p[0] not in TREE_OPS]
        return [target, extra] if extra else target

    def _borrowed(self, number: int, ref: int | str, key: str, values: tuple[Any, ...]) -> dict[str, Any]:
        """The answers of an earlier state, when a sample of them holds here too: where a slider goes seldom depends on
        where it was, and trying each stop from each stop takes ten thousand runs.
        shortcut: a rule for a few stops only ("not over 80 when at 20") passes the sample, try all if one has it."""
        sample = values[:: max(1, len(values) // SAMPLE)]
        tried = {sent(data): self._try(number, ref, key, data) for data in sample}
        for place in self.places[:number]:
            earlier = place.answers.get(key, {})
            if len(earlier) >= len(values) and all(earlier.get(t, answer) == answer for t, answer in tried.items()):
                return earlier | tried
        return {text: answer for text, answer in tried.items() if answer is not None}

    def _extra(self, target: int, patch: list[Any]) -> list[Any]:
        """A patch that is not about the tree, with ids that mean the same on every path."""
        op, first, *rest = patch
        if op not in PAGE_OPS:
            raise UnrecordableError(
                {"title": "the window itself", "keys": "keyboard shortcuts", "png": "files"}.get(op, op)
            )
        if op == "echo":
            at = next(i for i, node in enumerate(preorder(self._now().tree)) if node.id == first)
            return [op, at, *rest]
        if isinstance(first, dict) and "id" in first:
            return [op, first | {"id": self._popup(target, first)}]
        return patch

    def _popup(self, target: int, props: dict[str, Any]) -> str:
        """Names a dialog, or a toast with a button, and lines up its answers over the state it opens on."""
        handlers = self.session.screens[MAIN].handlers[props["id"]]
        if handlers not in self.popups:
            self.popups.append(handlers)
        name = f"p{self.popups.index(handlers)}"
        if (target, name) not in self.asked:
            self.asked.add((target, name))
            for answer in handlers:
                self.todo.append((target, name, f"{name}|{answer}", _replies(props, answer)))
        return name


def _replies(props: dict[str, Any], answer: str) -> tuple[Any, ...]:
    """What the page can send back for a popup."""
    if props.get("kind") == "prompt" and answer == "yes":
        raise UnrecordableError("free text")
    if props.get("kind") == "choose" and answer == "yes":
        return tuple(props["options"])
    return (ANY,)
