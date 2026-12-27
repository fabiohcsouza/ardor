"""The session behind a recording: it refuses what needs a computer, and the message of the refusal is the reason the
page gives for a picture."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from ardor import State
from ardor.session import Session


class UnrecordableError(Exception):
    """The answer depends on something a file cannot hold; the message says on what."""


def _stop(reason: str) -> Callable[..., Any]:
    def raises(*_args: Any, **_options: Any) -> Any:
        raise UnrecordableError(reason)

    return raises


class Tape:
    """The transport of a recording: it keeps the patches and refuses what needs a computer behind it."""

    native = False

    def __init__(self) -> None:
        self.patches: list[list[Any]] = []
        self.media: dict[str, Path] = {}  # name in the site -> the file on disk
        self.config: dict[str, Any] = {}

    def send(self, message: dict[str, Any]) -> None:
        if message["op"] == "mount":
            self.config = {name: value for name, value in message.items() if name not in ("op", "tree")}
        else:
            self.patches.extend(message["patches"])

    def open_url(self, url: str) -> None:
        self.patches.append(["open_url", url])

    def media_url(self, path: Path) -> str:
        self.media[path.name] = path
        return f"media/{path.name}"

    window = close = set_tray = _stop("the window itself")
    open_window = _stop("another window")
    file_dialog = open_path = export_page = _stop("files")
    notify = dismiss_notice = _stop("system notifications")


class Take(Session):
    """A session that only runs what ends at once."""

    run_background = _stop("work in the background")
    set_timer = _stop("a timer")
    set_locale = _stop("the language of the whole window")
    go = _stop("another page")
    file_dialog = _stop("files")

    def _start_async(self, coro: Any, draft: State, on_end: Any = None) -> None:
        coro.close()
        raise UnrecordableError("work over time")

    def _report(self, exc: BaseException) -> None:
        raise UnrecordableError(f"an error: {exc}") from exc
