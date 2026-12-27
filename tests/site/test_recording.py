"""The recordings behind the live previews: what is followed, merged, cut and refused."""

import json

import pytest

import tools.site.record as recorder
from ardor import App, Button, Column, Input, State, Switch, Text, toast
from ardor.showcase.components.demo import Demo, stage
from ardor.showcase.pages.embeds import terminal_shell
from ardor.showcase.registry import DOCS
from ardor.testing import Tester
from ardor.tree import Node
from tools.site.record import ANY, Recording, demos_of, dumps, record, sent, showcase


def demo_of(slug: str, name: str) -> Demo:
    app = showcase()
    demos = demos_of(DOCS[slug].view, app.state)["demos"]
    return next(demo for demo in demos if demo.id == name)


def shape(node: Node) -> list:
    """A tree without its node ids."""
    return json.loads(dumps([node.kind, node.props, sorted(node.events), node.key, [shape(c) for c in node.children]]))


class Player:
    """Plays a recording the way `replay.js` does."""

    def __init__(self, take: Recording) -> None:
        self.data = take.data
        self.place = 0

    def tree(self, number: int | None = None) -> list:
        number = self.data["places"][self.place][0] if number is None else number
        kind, props, events, key, kids, _rows = self.data["nodes"][number]
        return [kind, props, events, key, [self.tree(kid) for kid in kids]]

    def refs(self) -> list[tuple[int, list]]:
        found: list[list] = []

        def walk(node: list) -> None:
            found.append(node)
            for kid in node[4]:
                walk(kid)

        walk(self.tree())
        return list(enumerate(found))

    def send(self, kind: str, event: str, data: object = None) -> list:
        ref = next(at for at, node in self.refs() if node[0] == kind and event in node[2])
        found = self.data["maps"][self.data["answers"][self.data["places"][self.place][1]][f"{ref}|{event}"]]
        answer = found[ANY] if ANY in found else found[sent(data)]
        self.place, extra = answer if isinstance(answer, list) else (answer, [])
        return extra


@pytest.mark.parametrize(
    ("slug", "name", "kind", "event", "sends"),
    [
        ("button", "actions.button_basic", "button", "click", [None, None, None]),
        ("switch", "inputs.switch_basic", "switch", "change", [True, False, True]),
        ("select", "inputs.select_basic", "select", "change", ["ca", "au", "ca"]),
    ],
)
def test_a_replayed_demo_shows_what_a_real_session_shows(slug, name, kind, event, sends):
    demo = demo_of(slug, name)
    take = record(slug, demo)
    assert take.reason is None
    app = showcase()
    app.view = lambda state: stage(demo, state)
    tester, player = Tester(app), Player(take)
    try:
        assert player.tree() == shape(tester.tree)
        for data in sends:
            node = next(n for n in _nodes(tester.tree) if n.kind == kind)
            tester.send(node, event, data)
            player.send(kind, event, data)
            assert player.tree() == shape(tester.tree)
    finally:
        tester.close()


def _nodes(node: Node) -> list[Node]:
    return [node, *(found for child in node.children for found in _nodes(child))]


class Small(State):
    on: bool = False
    count: int = 0
    text: str = ""

    def inc(self) -> None:
        self.count += 1

    def back(self) -> None:
        self.count = 0

    def say(self) -> None:
        toast("Saved")

    def shout(self) -> None:
        self.text = self.text.upper()

    async def later(self) -> None:
        self.count += 1


def take_of(monkeypatch: pytest.MonkeyPatch, view) -> Recording:
    monkeypatch.setattr(recorder, "showcase", lambda: App(Small(), pages={"small": view}))
    return recorder.Recorder("small", view).run()


def test_two_paths_to_the_same_screen_are_one_state(monkeypatch):
    def view(s: Small):
        with Column():
            yield Switch(Small.on, "Wifi")
            yield Text("on" if s.on else "off")

    take = take_of(monkeypatch, view)
    assert take.states == 2
    assert take.answers == 2


def test_a_control_that_only_writes_its_own_value_needs_no_states(monkeypatch):
    take = take_of(monkeypatch, lambda s: Column(Input(Small.text), Switch(Small.on, "Wifi")))
    assert take.reason is None
    assert sorted(take.data["local"].values()) == ["checked", "value"]


def test_a_limit_keeps_what_the_first_clicks_reach(monkeypatch):
    def view(s: Small):
        yield Column(Button("Add", on_click=Small.inc), Text(str(s.count)))

    monkeypatch.setattr(recorder, "STATES_MAX", 5)
    take = take_of(monkeypatch, view)
    assert (take.reason, take.cut, take.states) == (None, True, 5)
    last = Player(take)
    for _ in range(4):
        last.send("button", "click")
    with pytest.raises(KeyError):  # the page shows its line instead
        last.send("button", "click")


def test_too_few_states_make_it_a_picture(monkeypatch):
    def view(s: Small):
        yield Column(Button("Add", on_click=Small.inc), Text(str(s.count)))

    monkeypatch.setattr(recorder, "STATES_MAX", 2)
    assert take_of(monkeypatch, view).reason == "too many states"


def test_a_toast_is_part_of_the_answer(monkeypatch):
    take = take_of(monkeypatch, lambda s: Button("Save", on_click=Small.say))
    ((op, props),) = Player(take).send("button", "click")
    assert (op, props["text"]) == ("toast", "Saved")


def test_what_needs_python_behind_it_is_a_picture(monkeypatch):
    def typed(s: Small):
        yield Column(Input(Small.text), Text(s.text))

    assert take_of(monkeypatch, typed).reason == "free text"
    assert take_of(monkeypatch, lambda s: Button("Go", on_click=Small.later)).reason == "work over time"


def test_a_demo_starts_from_the_same_state_every_time():
    demo = demo_of("switch", "inputs.switch_basic")
    record("switch", demo)
    assert record("switch", demo).data == record("switch", demo).data


def test_a_number_is_found_by_the_text_the_page_sends():
    assert sent([5.0, 1.5, {"a": 2.0}]) == '[5,1.5,{"a":2}]'


def test_the_terminal_of_the_pictures_never_starts_a_shell(monkeypatch):
    started = []
    monkeypatch.setattr(terminal_shell.SHELL, "start", lambda *_: started.append("a real shell"))
    demo = demo_of("terminal", "embeds.terminal_echo")
    app = showcase()
    app.view = lambda state: stage(demo, state)
    tester = Tester(app)
    try:
        node = next(n for n in _nodes(tester.tree) if n.kind == "terminal")
        tester.send(node, "resize", [80, 24])
        assert "Nothing here runs a real shell" in json.dumps(tester.patches)
    finally:
        tester.close()
    assert started == []
