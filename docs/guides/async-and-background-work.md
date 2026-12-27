# Async and background work

How to do slow work without freezing the screen.

Handlers run one at a time. A handler that takes long blocks the next events, so hand the work over.

## In a thread

`background(fn, *args, on_done=...)` runs a plain function in a thread. The result comes back to a handler. If the
function is a generator, each `yield` goes to `on_progress` and the `return` goes to `on_done`.

```python
import time

from ardor import App, Button, Progress, State, Text, background, cancel


def copy_files(count: int):
    for n in range(1, count + 1):
        time.sleep(0.01)  # stands for the real work
        yield n * 100 // count
    return f"{count} files copied"


class Job(State):
    percent: int = 0
    result: str = ""

    def start(self) -> None:
        self.result = ""
        background(copy_files, 20, on_progress=Job.moved, on_done=Job.done, key="copy")

    def moved(self, percent: int) -> None:
        self.percent = percent

    def done(self, result: str) -> None:
        self.result = result

    def stop(self) -> None:
        cancel("copy")


def view(s: Job):
    yield Progress(s.percent)
    yield Button("Copy", on_click=Job.start)
    yield Button("Stop", on_click=Job.stop, variant="outline")
    yield Text(s.result)


if __name__ == "__main__":
    App(Job(), view).run()
```

`cancel(key)` drops the result. A thread cannot be killed, so a plain function finishes on its own. A generator stops
at its next `yield`. An error reaches `on_error(state, exception)`; without it, the app shows an error.

`workers=` on `App` sets the number of threads. The default is 4.

## With async

An `async def` handler writes the state to the screen at each `await`. Call `cancellable(key)` on its first line, so
that `cancel(key)` can stop it.

```python
import asyncio

from ardor import App, Button, State, Text, cancel, cancellable


class Feed(State):
    status: str = "idle"

    async def load(self) -> None:
        cancellable("load")
        self.status = "loading..."  # shown before the await
        await asyncio.sleep(0.1)
        self.status = "loaded"

    def stop(self) -> None:
        cancel("load")


def view(s: Feed):
    yield Text(s.status)
    yield Button("Load", on_click=Feed.load)
    yield Button("Stop", on_click=Feed.stop, variant="outline")


if __name__ == "__main__":
    App(Feed(), view).run()
```

If two `async` handlers write the same field, the last one wins.

## On a timer

`every(seconds, handler)` calls a handler again and again. `stop_every(handler)` stops it. `on_start=` of `App` is a
good place to start one.

```python
from ardor import App, State, Text, every


class Clock(State):
    ticks: int = 0

    def start(self) -> None:
        every(1, Clock.tick)

    def tick(self) -> None:
        self.ticks += 1


def view(s: Clock):
    yield Text(f"{s.ticks} s")


if __name__ == "__main__":
    App(Clock(), view, on_start=Clock.start).run()
```

## From your own threads

`app.post(handler, value)` runs a handler from any thread, such as a callback of another library. With `key=`, a post
that is still waiting is replaced by the newer one, which suits fast progress updates.
