"""A fixed date for the build, so two builds of the same code give the same files.

`freeze()` runs before anything imports the showcase: its samples read the date while they load.
"""

from __future__ import annotations

import datetime as dt
import os
import time
from typing import Any

NOW = dt.datetime(2026, 1, 14, 10, 30)
_Date, _Datetime = dt.date, dt.datetime


class _AsReal(type):
    """`isinstance(x, date)` stays true for the dates of the real classes."""

    def __instancecheck__(cls, value: object) -> bool:
        return isinstance(value, _Datetime if issubclass(cls, _Datetime) else _Date)


class FixedDate(dt.date, metaclass=_AsReal):
    @classmethod
    def today(cls) -> Any:
        return cls(NOW.year, NOW.month, NOW.day)


class FixedDatetime(dt.datetime, metaclass=_AsReal):
    @classmethod
    def now(cls, tz: dt.tzinfo | None = None) -> Any:
        return cls.fromtimestamp(NOW.replace(tzinfo=dt.UTC).timestamp(), tz)


FixedDate.__name__, FixedDatetime.__name__ = "date", "datetime"  # the tables of properties print them


def freeze() -> None:
    os.environ["TZ"] = "UTC"
    if hasattr(time, "tzset"):  # not on Windows
        time.tzset()
    vars(dt).update(date=FixedDate, datetime=FixedDatetime)


def date_js() -> str:
    """The same date for the page: a calendar with no value opens on the month Python used."""
    now = int(NOW.replace(tzinfo=dt.UTC).timestamp() * 1000)
    return (
        "window.Date = class extends Date {"
        f" constructor(...args) {{ args.length ? super(...args) : super({now}); }}"
        f" static now() {{ return {now}; }} }};\n"
    )
