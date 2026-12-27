"""A sub-state `async def` handler writes at each `await`, as in the root class."""

import asyncio
import threading
import time

import pytest

from ardor import App, Button, Column, State, Text
from ardor.testing import Tester

PARK_S = 0.002  # only paces the wait
gate = threading.Event()  # what the handlers below wait for: the test opens it


async def parked() -> None:
    while not gate.is_set():
        await asyncio.sleep(PARK_S)


def until_shows(t: Tester, text: str) -> None:
    deadline = time.monotonic() + 5
    while t.texts() != [text]:
        assert time.monotonic() < deadline, t.texts()
        time.sleep(PARK_S)


class Deep(State):
    done: int = 0


class Job(State):
    steps: int = 0
    deep: Deep = Deep()

    async def run(self) -> None:
        self.steps = 1
        await parked()
        self.steps += 1
        self.deep.done = self.steps

    async def fail(self) -> None:
        self.steps = 99
        await asyncio.sleep(0)
        raise RuntimeError("falhou")


class Root(State):
    job: Job = Job()
    other: int = 0

    def bump(self) -> None:
        self.other += 1


def view(s: Root):
    with Column():
        yield Text(f"{s.job.steps}/{s.job.deep.done}/{s.other}")


def test_async_handler_in_substate_commits_each_await_and_keeps_other_events():
    t = Tester(App(Root(), view))
    gate.clear()
    t.session.submit(t.session.apply_handler, Job.run).result()
    until_shows(t, "1/0/0")  # the handler is parked at the await
    t.session.submit(t.session.apply_handler, Root.bump).result()
    gate.set()
    t.settle()
    assert t.state.job.steps == 2
    assert t.state.job.deep.done == 2  # sub-sub-state too
    assert t.state.other == 1  # the event between the awaits was not lost
    assert t.texts() == ["2/2/1"]
    t.close()


def test_async_handler_error_in_substate_keeps_state_committed_so_far():
    t = Tester(App(Root(), view))
    t.session.submit(t.session.apply_handler, Job.fail).result()
    t.settle()
    assert t.state.job.steps == 99  # written at the await, as in the root
    assert t.toasts  # and the error showed up
    t.close()


class Task(State):
    name: str = ""
    saved: int = 0

    async def save(self) -> None:
        self.saved = 1
        await parked()
        self.saved += 1

    def rename(self) -> None:
        self.name += "!"


class Board(State):
    tasks: tuple[Task, ...] = (Task(name="a"), Task(name="b"), Task(name="c"))

    def drop_first(self) -> None:
        self.tasks = self.tasks[1:]

    def clear(self) -> None:
        self.tasks = ()


def board_view(s: Board):
    yield Text(" ".join(f"{t.name}{t.saved}" for t in s.tasks))


def run_on_item(change) -> Tester:
    t = Tester(App(Board(), board_view))
    gate.clear()
    t.session.submit(t.session.apply_handler, t.state.tasks[1].save).result()
    until_shows(t, "a0 b1 c0")  # parked at the await, with the first step already written
    change(t)
    gate.set()
    t.settle()
    return t


def test_async_handler_of_a_list_item_commits_each_await():
    t = run_on_item(lambda t: None)
    assert t.texts() == ["a0 b2 c0"]
    t.close()


def test_async_item_handler_follows_the_item_when_the_list_shifts():
    t = run_on_item(lambda t: t.session.submit(t.session.apply_handler, Board.drop_first).result())
    assert t.texts() == ["b2 c0"]  # found by identity, not by index
    t.close()


def test_async_item_handler_keeps_another_event_on_the_same_item():
    t = run_on_item(lambda t: t.session.submit(t.session.apply_handler, t.state.tasks[1].rename).result())
    assert t.texts() == ["a0 b!2 c0"]
    t.close()


def test_async_item_handler_stops_with_an_error_when_the_item_is_gone():
    t = run_on_item(lambda t: t.session.submit(t.session.apply_handler, Board.clear).result())
    assert t.state.tasks == ()
    assert t.toasts
    t.close()


class Clock(State):
    ticks: int = 0

    async def tick(self) -> None:
        self.ticks += 1
        await asyncio.sleep(0)
        self.ticks += 1


class Room(State):
    clock: Clock = Clock()


class House(State):
    rooms: tuple[Room, ...] = (Room(), Room(clock=Clock(5)))


def test_async_handler_of_a_state_inside_a_list_item():
    def view(s: House):
        yield Button("Tick", on_click=s.rooms[1].clock.tick, key="tick")

    t = Tester(App(House(), view))
    t.send("tick", "click")
    assert [r.clock.ticks for r in t.state.rooms] == [0, 7]


def test_list_items_do_not_share_the_default_of_a_sub_state():
    class Desk(State):
        room: Room = Room()

    a, b = Desk(), Desk()
    assert a.room is not b.room
    assert a.room.clock is not b.room.clock
    assert a.room == b.room

    t = Tester(App(House(rooms=(Room(), Room())), lambda s: Button("Tick", on_click=s.rooms[1].clock.tick, key="t")))
    t.send("t", "click")
    assert [r.clock.ticks for r in t.state.rooms] == [0, 2]


def test_async_item_handler_does_not_go_on_in_a_neighbour():
    def first_out_one_in(s):
        s.tasks = (s.tasks[0], s.tasks[2], type(s.tasks[0])("new"))

    t = run_on_item(lambda t: t.session.submit(t.session.apply_handler, first_out_one_in).result())
    assert t.texts() == ["a0 c0 new0"]
    assert t.toasts
    t.close()


@pytest.mark.parametrize("change", ["move", "rename"])
def test_async_item_handler_keeps_to_its_item_while_it_runs(change):
    """The other event comes between two awaits: the handler is running, not parked."""
    inside, go = threading.Event(), threading.Event()

    class Slow(Task):
        async def work(self) -> None:
            await asyncio.sleep(0)
            inside.set()
            go.wait(5)
            self.saved = 1

    def move(s):
        s.tasks = s.tasks[::-1]

    first = Slow(name="a")
    t = Tester(App(Board(tasks=(first, Slow(name="b"))), board_view))
    t.session.submit(t.session.apply_handler, first.work).result()
    assert inside.wait(5)
    t.session.submit(t.session.apply_handler, move if change == "move" else t.state.tasks[0].rename).result()
    go.set()
    t.settle()
    assert t.texts() == ["b0 a1" if change == "move" else "a!1 b0"]
    t.close()


def test_async_item_handler_stays_in_its_list_when_another_field_takes_the_item():
    class Picked(Board):
        selected: Task | None = None

        def pick(self) -> None:
            self.selected = self.tasks[1]

    t = Tester(App(Picked(), board_view))
    gate.clear()
    t.session.submit(t.session.apply_handler, t.state.tasks[1].save).result()
    until_shows(t, "a0 b1 c0")
    t.session.submit(t.session.apply_handler, Picked.pick).result()
    gate.set()
    t.settle()
    assert t.texts() == ["a0 b2 c0"]
    t.close()


def test_async_item_handler_that_moved_to_a_field_does_not_go_on_in_the_next_one_there():
    class Moved(Board):
        selected: Task = Task()

        def take(self) -> None:
            self.selected, *rest = self.tasks
            self.tasks = tuple(rest)

    gates = [asyncio.Event(), asyncio.Event()]

    class Long(Task):
        async def work(self) -> None:
            for n, gate in enumerate(gates, 1):
                self.saved = n
                await gate.wait()
            self.saved = 3

    first = Long(name="a")
    t = Tester(App(Moved(tasks=(first, Long(name="b"), Long(name="c"))), board_view))

    def until(done) -> None:
        end = time.monotonic() + 10
        while not done():
            assert time.monotonic() < end
            time.sleep(0.005)

    def leave(gate: asyncio.Event) -> None:
        assert t.session.loop is not None
        t.session.loop.call_soon_threadsafe(gate.set)

    t.session.submit(t.session.apply_handler, first.work).result()
    until(lambda: t.state.tasks[0].saved == 1)
    t.session.submit(t.session.apply_handler, Moved.take).result()
    leave(gates[0])
    until(lambda: t.state.selected.saved == 2)  # it followed the item
    t.session.submit(t.session.apply_handler, Moved.take).result()
    leave(gates[1])
    t.settle()
    assert (t.state.selected.name, t.state.selected.saved) == ("b", 0)
    assert t.toasts
    t.close()
