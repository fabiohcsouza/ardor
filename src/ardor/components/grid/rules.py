"""Tone rules for `DataGrid` cells and rows: `GridRule` and matching it against a column's value."""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Literal, get_args

from ..content import Tone

type GridRuleOp = Literal["eq", "ne", "contains", "gt", "ge", "lt", "le", "empty", "not_empty"]

GRID_RULE_OPS = ("eq", "ne", "contains", "gt", "ge", "lt", "le", "empty", "not_empty")
TONE_NAMES: tuple[str, ...] = get_args(Tone.__value__)


def _is_json(value: Any, depth: int = 0) -> bool:
    """Whether a rule value can travel as JSON."""
    if value is None or isinstance(value, (str, bool, int)):
        return True
    if isinstance(value, float):
        return math.isfinite(value)
    if depth >= 8:
        return False
    if isinstance(value, (list, tuple)):
        return all(_is_json(item, depth + 1) for item in value)
    if isinstance(value, dict):
        return all(isinstance(key, str) and _is_json(item, depth + 1) for key, item in value.items())
    return False


@dataclass(frozen=True, slots=True)
class GridRule:
    """A tone rule for a `DataGrid` cell (`GridColumn(rules=...)`) or row (`DataGrid(row_rules=...)`).

    `column` names the column whose value is tested; `op` is `eq`, `ne`, `contains`, `gt`, `ge`, `lt`, `le`, `empty`
    or `not_empty`; `value` is JSON data (no value for `empty` and `not_empty`); `tone` is one of `Tone`. The first
    rule that matches wins. Rules are data: they can be stored and rebuilt (`to_json()`), and are checked in Python
    against the value as the column type sends it (dates as ISO text, several as a list).

    ```python
    def view(s):
        columns = (
            GridColumn("title", "Title"),
            GridColumn("hours", "Hours", type="number",
                       rules=(GridRule("hours", "gt", 8, tone="warning"),)),
        )
        rows = s.tasks
        row_rules = (GridRule("hours", "empty", tone="destructive"),)
        yield DataGrid(rows, columns, row_rules=row_rules)
    ```
    """

    column: str
    op: GridRuleOp
    value: Any = None
    tone: Tone = "warning"

    def __post_init__(self) -> None:
        if not isinstance(self.column, str) or not self.column:
            raise ValueError("a rule needs a column name")
        if self.op not in GRID_RULE_OPS:
            raise ValueError(f"unknown rule op {self.op!r}; use {', '.join(GRID_RULE_OPS)}")
        if self.op in ("empty", "not_empty") and self.value is not None:
            raise ValueError(f"rule {self.op!r} takes no value")
        if not _is_json(self.value):
            raise ValueError("rule values must be JSON data")
        if self.tone not in TONE_NAMES:
            raise ValueError(f"rule tone must be one of {', '.join(TONE_NAMES)}")

    def to_json(self) -> dict[str, Any]:
        return {"column": self.column, "op": self.op, "value": self.value, "tone": self.tone}


def _contains(needle: Any, value: Any) -> bool:
    if isinstance(value, (list, tuple)):
        return needle in value
    return isinstance(value, str) and isinstance(needle, str) and needle in value


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _ordered(op: str, left: Any, right: Any) -> bool:
    if not ((_is_number(left) and _is_number(right)) or (isinstance(left, str) and isinstance(right, str))):
        return False
    if op == "gt":
        return left > right
    if op == "ge":
        return left >= right
    return left < right if op == "lt" else left <= right


def _equal(op: str, left: Any, right: Any) -> bool:
    same = isinstance(left, bool) == isinstance(right, bool)
    equal = same and left == right
    return not equal if op == "ne" else equal


def _rule_matches(rule: GridRule, value: Any) -> bool:
    if rule.op == "empty":
        return value in (None, "", (), [])
    if rule.op == "not_empty":
        return value not in (None, "", (), [])
    if rule.op == "contains":
        return _contains(rule.value, value)
    if rule.op in ("gt", "ge", "lt", "le"):
        return _ordered(rule.op, value, rule.value)
    return _equal(rule.op, value, rule.value)


def _first_tone(rules: Iterable[GridRule], values: dict[str, Any]) -> Tone | None:
    for rule in rules:
        if rule.column in values and _rule_matches(rule, values[rule.column]):
            return rule.tone
    return None


def _column_rules(key: str, rules: Iterable[Any]) -> tuple[GridRule, ...]:
    out = tuple(rules)
    for rule in out:
        if not isinstance(rule, GridRule):
            raise ValueError(f"column {key!r}: rules must be GridRule instances")
        if rule.column != key:
            raise ValueError(f"column {key!r}: rules must use column {key!r}")
    return out
