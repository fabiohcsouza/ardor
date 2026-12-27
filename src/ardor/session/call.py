"""Running a handler: which state it runs on (root, sub-state, list item) and which arguments it takes."""

from __future__ import annotations

import inspect
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from typing import TYPE_CHECKING, Any

from ..state import State, field_names, find_path, read_path, walk, write_path
from ..tree import UNSET, Args, Around, Callback

if TYPE_CHECKING:
    from .session import Session


@cache
def _positional_count(fn: Callable[..., Any], defaults: bool) -> int:
    """How many positional arguments the handler takes (decides whether it receives the event value); `defaults` also
    counts those that have one."""
    try:
        params = inspect.signature(fn).parameters.values()
    except TypeError, ValueError:
        return 2
    if any(p.kind is p.VAR_POSITIONAL for p in params):
        return 99
    named = [p for p in params if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
    return sum(defaults or p.default is p.empty for p in named)


def _owner(fn: Callable[..., Any]) -> type | None:
    """The class where the handler was defined (`Settings.toggle` → Settings), to find the right sub-state."""
    qualname = getattr(fn, "__qualname__", "")
    module = inspect.getmodule(fn)
    if "." not in qualname or module is None or "<locals>" in qualname:
        return None  # shortcut: handlers defined inside functions run on the root
    obj: Any = module
    for part in qualname.split(".")[:-1]:
        obj = getattr(obj, part, None)
    return obj if isinstance(obj, type) and issubclass(obj, State) else None


def _rebase_into(draft: State, current: State) -> None:
    """Copy the current state into the draft, keeping the sub-drafts the handler still holds."""
    for name in field_names(current):
        value = current.__dict__[name]
        mine = draft.__dict__.get(name)
        if isinstance(mine, State) and not mine.is_frozen and isinstance(value, State):
            _rebase_into(mine, value)
        else:
            draft.__dict__[name] = value


def _attach(draft: State, path: tuple[str | int, ...], target: State) -> None:
    """Put the async handler's sub-draft inside the root draft (which `_Steps` commits at each `await`)."""
    node = draft
    for name in path[:-1]:
        node = getattr(node, str(name))  # reading a frozen sub-state from a draft already makes it a draft
    node.__dict__[str(path[-1])] = target


type _Lists = tuple[tuple[int, tuple[Any, ...]], ...]  # (index of the item, items)


def _lists_on(draft: State, path: tuple[str | int, ...]) -> _Lists:
    """Each list the path goes through, with the place of the path's item in it."""
    return tuple((step, read_path(draft, path[:at])) for at, step in enumerate(path) if isinstance(step, int))


def _fields(path: tuple[str | int, ...]) -> list[str]:
    return [step for step in path if isinstance(step, str)]


def _in_place(draft: State, path: tuple[str | int, ...], last: State, lists: _Lists) -> bool:
    """Whether what is at `path` counts as `last`, made anew: each list kept its size and no neighbour moved there."""
    if not lists:  # the item moved to a field of its own: another object there is another item
        return False
    try:
        now, item = _lists_on(draft, path), read_path(draft, path)
    except IndexError, KeyError, AttributeError:
        return False
    return type(item) is type(last) and all(
        len(items) == len(before) and not any(items[at] is b for i, b in enumerate(before) if i != at)
        for (at, before), (_, items) in zip(lists, now, strict=True)
    )


def _find_again(draft: State, path: tuple[str | int, ...], last: State, lists: _Lists) -> tuple[str | int, ...]:
    """Where `last`, a state inside `lists`, is now, after others wrote; or raise. The same object in the same list
    comes first, then what is in its place, then the same object in another field (which may be an older copy the app
    keeps). A list whose items were all made anew is known by place alone."""
    found = [p for p, value in walk(draft) if value is last]
    if path in found:
        return path
    if same := [p for p in found if _fields(p) == _fields(path)]:
        return same[0]
    if _in_place(draft, path, last, lists):
        return path
    if found:
        return found[0]
    raise LookupError(f"{type(last).__name__}: the handler's item is no longer in the state")


@dataclass(eq=False)
class _ItemLink:
    """Async handler of a list item (tuple): the item's draft, where it is and the last committed version.

    A tuple holds no draft, so the item is written back to the path at each `await` and found again afterwards
    by identity (another event may have touched the list in between).
    """

    path: tuple[str | int, ...]
    target: State
    last: State
    lists: _Lists  # the ones the item is in, as they were at `path`

    def follow(self, draft: State) -> None:
        """After the `await`: find the item again, or raise if it left the list."""
        self.path = _find_again(draft, self.path, self.last, self.lists)
        if (item := read_path(draft, self.path)) is not self.last:  # replaced by another event
            _rebase_into(self.target, item)
            self.last = item
        self.lists = _lists_on(draft, self.path)


class Calls:
    """The `Session` part that calls a handler on the right piece of the draft."""

    def _path(self: Session, fn: Callable[..., Any], draft: State) -> tuple[str | int, ...]:
        """Where the state the handler runs on is: the root, its class's sub-state, or the instance of
        `item.toggle`."""
        instance = getattr(fn, "__self__", None)
        if isinstance(instance, State):
            if instance is self.state:
                return ()
            path = find_path(draft, instance)  # by identity: the exact item of that list row
            if path is None:
                raise LookupError(
                    f"{getattr(fn, '__qualname__', fn)}: this {type(instance).__name__} is no longer in the state"
                )
        elif hasattr(fn, "__func__") and not isinstance(instance, type):
            name = getattr(fn, "__name__", "method")
            raise TypeError(
                f"{type(instance).__name__}.{name}: a handler is a State method or a function of the state, not a "
                f"method of another object; wrap it: lambda s: obj.{name}()"
            )
        else:
            owner = _owner(fn)
            if owner is None or isinstance(draft, owner):
                return ()
            path = find_path(draft, owner)
            if path is None:
                raise LookupError(f"{getattr(fn, '__qualname__', fn)}: there is no {owner.__name__} in the app state")
        return path

    def _call(self: Session, callback: Callback, data: Any, draft: State) -> Any:
        path = self._path(callback.fn, draft)
        cleaned = data if data is UNSET or callback.clean is None else callback.clean(data)
        if not isinstance(cleaned, Around):
            return self._run_at(path, callback, cleaned, draft)

        item, lists = read_path(draft, path), _lists_on(draft, path)

        def call(fn: Callable[..., Any], times: list[tuple[Any, ...]]) -> None:
            where = self._path(fn, draft)  # once: the first run replaces a list item, which is found by identity
            for args in times:
                if inspect.iscoroutine(result := self._run_at(where, Callback(fn), Args(args), draft)):
                    result.close()
                    self.items.pop(id(draft), None)
                    raise TypeError(f"{getattr(fn, '__qualname__', fn)}: a plain function, not async")
                if isinstance(result, State):  # the root handler that returns `s.set(...)`
                    _rebase_into(draft, result)

        def then(value: Any) -> Any:  # `call` may have moved the item
            where = _find_again(draft, path, item, lists) if lists else path
            return self._run_at(where, callback, value, draft)

        return cleaned.run(call, then)

    def _run_at(self: Session, path: tuple[str | int, ...], callback: Callback, cleaned: Any, draft: State) -> Any:
        fn = getattr(callback.fn, "__func__", callback.fn)
        target = read_path(draft, path).draft() if path else draft
        args = [] if callback.value is UNSET else [callback.value]
        several = isinstance(cleaned, Args)  # the event has all these values: `desc=False` gets its own too
        if cleaned is not UNSET:
            args.extend(cleaned if several else [cleaned])
        result = fn(target, *args[: max(_positional_count(fn, several) - 1, 0)])
        if not path:
            return result
        if inspect.iscoroutine(result):
            if lists := _lists_on(draft, path):
                self.items[id(draft)] = _ItemLink(path, target, read_path(draft, path), lists)
            else:
                _attach(draft, path, target)  # the sub-state stays in the root draft: each await commits there
            return result
        write_path(draft, path, (result if isinstance(result, State) else target).freeze())
        return None
