"""The columns of a `DataView`: `DataField` (type, validation, text shown, relations, rollup and formula settings)."""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Literal

from ...l10n import format_date, format_number, format_percent, t
from ..content import Tone
from ..data import FORMATS
from ..grid.grid import (
    GridColumn,
    GridOption,
    GridType,
    _field,
    check_max,
    limit_of,
    normalize_kept_options,
    option_specs,
)
from .formula import Err, is_number

type FieldType = Literal[
    "text",
    "number",
    "money",
    "date",
    "checkbox",
    "select",
    "multiselect",
    "relation",
    "rollup",
    "formula",
    "rating",
    "progress",
]

_GRID_KINDS: dict[str, GridType] = {
    "text": "text",
    "number": "number",
    "money": "number",
    "date": "date",
    "checkbox": "checkbox",
    "select": "select",
    "multiselect": "multi",
    "rollup": "text",
    "formula": "text",
    "rating": "rating",
    "progress": "progress",
}
FIELD_TYPES = (
    "text",
    "number",
    "money",
    "date",
    "checkbox",
    "select",
    "multiselect",
    "relation",
    "rollup",
    "formula",
    "rating",
    "progress",
)
COMPUTED = ("rollup", "formula")
DATE_ROLLUPS = ("earliest", "latest")  # `min` and `max` of dates
ROLLUPS = ("count", "sum", "avg", "min", "max", "list", *DATE_ROLLUPS)
RESULT_FORMATS = ("number", "money", "percent")  # the `TableColumn(format=...)` names that fit a computed number
MAX_TEXT = 10_000  # characters of a text value


def _all_numbers(values: Iterable[Any]) -> bool:
    """Whether the cells that are not errors or empty are all numbers, and there is one."""
    cells = [v for v in values if v not in (None, "") and not isinstance(v, Err)]
    return bool(cells) and all(is_number(v) for v in cells)


@dataclass(frozen=True, slots=True, eq=False)
class DataField:
    """A column of `DataView`: `name` is the row field (a Python name, so a formula can use it); `label` is its title.

    `type` is one of `text`, `number`, `money`, `date` (`datetime.date`), `checkbox`, `select` and `multiselect`
    (from `options`; each is its text or a `(text, tone)` pair, with a tone from `Tone`), `rating` (int 0 to `max`,
    5 by default), `progress` (number 0 to `max`, 100 by default), `relation`, `rollup` and `formula`.
    `editable=False` makes a stored field read-only; `hidden=True`
    keeps it out of the table, the cards and the filters (a cover image address, say); `width` is in px (table).

    `relation`: `to` are the rows it points at, `to_key` their key field and `to_label` the field shown. The row
    stores one key (`many=False`) or a tuple of keys (`many=True`); the labels must be unique.

    `required=True` marks the field a form view must have a value for (a checkbox is never missing).

    `rollup` (read-only) sums up other rows with `fn`: `count`, `sum`, `avg`, `min`, `max`, `list`,
    `earliest` or `latest` (`min` and `max` also take dates), over `field` of
    the rows a relation field of this row points at (`relation="orders"`), or of the rows that point at this one
    (`reverse=(tasks, "project")`: the rows of `tasks` whose `project` holds this row's key).

    A rollup `field` that is a formula (or a rollup) of the related table needs `to_fields`: that table's `DataField`s
    (or a function that returns them, which lets two tables read each other). The related rows are computed first,
    then rolled up; tables that read each other in a circle show `#CYCLE`.

    `formula` (read-only): a function `(row) -> value` that gets the row's values (stored, rollups and the formulas
    before it), or a text like `"price * qty"` (it may use dates, `days(due, today())`, and lists, `join(tags)`): see
    `formula_error` for what it may hold. A cell that cannot be
    computed shows `#ERR` (`#CYCLE` when formulas use each other in a circle).

    Numbers go right in the table, and `money` fields show as `$1,234.50` (the app's currency and separators) in every
    view. A number a rollup or formula computes goes right too; `format` (`"number"`, `"money"` or `"percent"`, rollup
    and formula only) says how to show it. A rollup `sum`, `avg`, `min` or `max` over `field` is `money` by itself
    when this view has a money field of that name; an `avg` shows two decimals at most.

    ```python
    status = DataField("status", label="Status", type="select", options=("To do", "Done"))

    def view(s):
        yield Text(status.show("Done"))
    ```
    """

    name: str
    label: str | None = None
    type: FieldType = "text"
    options: tuple[GridOption, ...] = ()
    editable: bool = True
    hidden: bool = False
    required: bool = False
    width: int | None = None
    to: Sequence[Any] = ()
    to_key: str = "id"
    to_label: str = "name"
    many: bool = False
    relation: str = ""
    reverse: tuple[Sequence[Any], str] | None = None
    field: str = ""
    fn: str = "count"
    formula: str | Callable[[Any], Any] | None = None
    format: Literal["number", "money", "percent"] | None = None
    to_fields: Sequence[DataField] | Callable[[], Sequence[DataField]] = ()
    max: int | float | None = None
    _index: dict[Any, Any] = dataclasses.field(default_factory=dict, init=False, repr=False)
    _tones: tuple[tuple[str, Tone], ...] = dataclasses.field(default=(), repr=False)

    def __post_init__(self) -> None:
        if not self.name.isidentifier():
            raise ValueError(f"field name {self.name!r} must be a Python name")
        if self.type not in FIELD_TYPES:
            raise ValueError(f"unknown type {self.type!r}; use {', '.join(FIELD_TYPES)}")
        texts, tones = normalize_kept_options(self.options, self._tones, f"field {self.name!r}")
        if self.type in ("select", "multiselect") and not texts:
            raise ValueError(f"field {self.name!r} needs unique non-empty text options")
        object.__setattr__(self, "options", texts)
        object.__setattr__(self, "_tones", tones)
        check_max(self.type, self.max, f"field {self.name!r}")
        if self.type == "relation":
            self._set_relation()
        if self.type == "rollup":
            self._check_rollup()
        self._check_computed()

    @property
    def tones(self) -> dict[str, Tone]:
        """The tone chosen for each option that has one."""
        return dict(self._tones)

    @property
    def option_texts(self) -> tuple[str, ...]:
        """The option texts (what `options` holds once normalized)."""
        return tuple(o for o in self.options if isinstance(o, str))

    @property
    def limit(self) -> int | float | None:
        """The top of a rating or progress field (`max`, or 5 and 100)."""
        return limit_of(self.type, self.max)

    def _check_rollup(self) -> None:
        if bool(self.relation) == bool(self.reverse) or self.fn not in ROLLUPS:
            raise ValueError(f"rollup {self.name!r}: use one of relation= or reverse=, and fn in {ROLLUPS}")
        if self.fn != "count" and not self.field:
            raise ValueError(f"rollup {self.name!r} needs field=")

    def _check_computed(self) -> None:
        """The settings only rollups and formulas take; a computed field is read-only."""
        self._check_formula()
        if self.format is not None and (self.type not in COMPUTED or self.format not in RESULT_FORMATS):
            raise ValueError(f"field {self.name!r}: format ({', '.join(RESULT_FORMATS)}) is for rollups and formulas")
        if self.to_fields and self.type != "rollup":
            raise ValueError(f"field {self.name!r}: to_fields is for rollups")
        if not callable(self.to_fields):
            object.__setattr__(self, "to_fields", tuple(self.to_fields))
        if self.type in COMPUTED:
            object.__setattr__(self, "editable", False)

    def _check_formula(self) -> None:
        valid = isinstance(self.formula, str) or callable(self.formula)
        if (self.type == "formula") != (self.formula is not None) or (self.formula is not None and not valid):
            raise ValueError(f"field {self.name!r}: a formula field needs formula= (a text or a function), others none")

    def _set_relation(self) -> None:
        rows = tuple(self.to)
        object.__setattr__(self, "to", rows)
        index = {row_key(r, self.to_key): r for r in rows}
        labels = [self._label_of(r, k) for k, r in index.items()]
        if len(index) != len(rows) or "" in index:
            raise ValueError(f"relation {self.name!r}: the keys of `to` must be unique and not empty")
        if len(set(labels)) != len(labels):
            raise ValueError(f"relation {self.name!r}: the labels of `to` must be unique")
        self._index.update(index)

    def _label_of(self, row: Any, key: Any) -> str:
        return str(_field(row, self.to_label) or key)

    @property
    def title(self) -> str:
        return self.label or self.name.replace("_", " ").capitalize()

    @property
    def computed(self) -> bool:
        return self.type in COMPUTED

    def choices(self) -> tuple[tuple[Any, str], ...]:
        """The `(value, label)` a select or relation field can hold; empty for other types."""
        if self.type == "relation":
            return tuple((k, self._label_of(r, k)) for k, r in self._index.items())
        return tuple((o, o) for o in self.option_texts)

    def _labels_of(self, value: Any) -> tuple[str, ...]:
        """The labels of the rows a relation value points at; a key with no row shows as itself."""
        if not (keys := keys_of(value)):
            return ()  # an empty cell does not read the labels of the other table
        labels = dict(self.choices())
        return tuple(labels.get(k, str(k)) for k in keys)

    def show(self, value: Any) -> str:
        """The text of a value: what cards, rows and search use."""
        if value is None:
            return ""
        return self._show(value)

    def _show(self, value: Any) -> str:
        if self.type == "date":
            return value.isoformat() if isinstance(value, date) else str(value)
        if self.type == "checkbox":
            return t("common.yes") if value else t("common.no")
        if self.type in ("rating", "progress"):
            return self._show_limit(value)
        if self.type == "multiselect":
            return ", ".join(map(str, value))
        if self.type == "relation":
            return ", ".join(self._labels_of(value))
        return self._show_plain(value)

    def _show_plain(self, value: Any) -> str:
        if isinstance(value, date):
            return format_date(value)  # a date a rollup or a formula computed, in the locale's order
        if not is_number(value):
            return str(value)
        return self._show_number(value)

    def _show_limit(self, value: Any) -> str:
        if not is_number(value):
            return str(value)
        if self.type == "rating":
            return f"{value}/{self.limit}"
        return format_percent(value * 100 / (self.limit or 100))

    def _show_number(self, value: int | float) -> str:
        """A number in the field's format (`money` fields always in money)."""
        fmt = "money" if self.type == "money" else self.format
        return FORMATS[fmt](value) if fmt is not None else _number_text(value)

    # ------------------------------------------------------------ what the page sends

    def clean(self, raw: Any) -> Any:
        """Validate a new value for this field and return what the row should store; `ValueError` if it does not fit."""
        if not self.editable:
            raise ValueError(f"field {self.name!r} is read-only")
        return getattr(self, f"_clean_{self.type}")(raw)

    def _clean_text(self, raw: Any) -> str:
        if raw is None:
            return ""
        if not isinstance(raw, str) or len(raw) > MAX_TEXT:
            raise ValueError("invalid text")
        return raw

    def _clean_number(self, raw: Any) -> int | float | None:
        if raw is None:
            return None
        if not is_number(raw) or not math.isfinite(raw):
            raise ValueError("invalid number")
        return raw

    _clean_money = _clean_number

    def _clean_rating(self, raw: Any) -> int | None:
        if raw is None:
            return None
        if isinstance(raw, bool):
            raise ValueError("invalid rating")
        limit = self.limit or 5
        if isinstance(raw, float):
            if not math.isfinite(raw) or not raw.is_integer():
                raise ValueError("invalid rating")
            raw = int(raw)
        if not isinstance(raw, int) or not 0 <= raw <= limit:
            raise ValueError("invalid rating")
        return raw

    def _clean_progress(self, raw: Any) -> int | float | None:
        value = self._clean_number(raw)
        if value is None:
            return None
        limit = self.limit or 100
        if not 0 <= value <= limit:
            raise ValueError(f"invalid progress: use 0 to {limit}")
        return value

    def _clean_date(self, raw: Any) -> date | None:
        if raw is None:
            return None
        if not isinstance(raw, date):
            raise ValueError("invalid date")
        return raw.date() if isinstance(raw, datetime) else raw

    def _clean_checkbox(self, raw: Any) -> bool:
        if not isinstance(raw, bool):
            raise ValueError("invalid checkbox value")
        return raw

    def _clean_select(self, raw: Any) -> str | None:
        if raw in (None, ""):
            return None
        if raw not in self.options:
            raise ValueError(f"{raw!r} is not an option of {self.name!r}")
        return raw

    def _clean_multiselect(self, raw: Any) -> tuple[str, ...]:
        items = keys_of(raw)
        if not all(o in self.options for o in items) or len(set(items)) != len(items):
            raise ValueError(f"invalid options for {self.name!r}")
        return items

    def _clean_relation(self, raw: Any) -> Any:
        if not self.many and isinstance(raw, (list, tuple)):
            raise ValueError(f"relation {self.name!r} holds one row")
        keys = keys_of(raw)
        known = all(isinstance(k, (str, int)) and not isinstance(k, bool) and k in self._index for k in keys)
        if not known or len(set(keys)) != len(keys):
            raise ValueError(f"unknown row for relation {self.name!r}")
        if self.many:
            return keys
        return keys[0] if keys else None

    # ------------------------------------------------------------ the table view (DataGrid)

    def numeric(self, values: Iterable[Any] = ()) -> bool:
        """Whether a computed column holds numbers (`values` are its cells): a rollup that is not a list, a formula
        with a `format` or whose cells that are not errors or empty are all numbers."""
        if self.type == "rollup":
            return self.fn not in ("list", *DATE_ROLLUPS) and not any(isinstance(v, date) for v in values)
        if self.type != "formula":
            return False
        return self.format is not None or _all_numbers(values)

    def grid_column(self, values: Iterable[Any] = ()) -> GridColumn:
        kind: GridType = ("multi" if self.many else "select") if self.type == "relation" else _GRID_KINDS[self.type]
        if self.type in ("select", "multiselect"):
            options = option_specs(self.option_texts, self._tones)
        else:
            options = tuple(label for _, label in self.choices())
        return GridColumn(
            self.name,
            self.title,
            kind,
            options,
            width=self.width,
            editable=self.editable,
            format="money" if self.type == "money" else None,
            align="right" if self.numeric(values) else None,
            max=self.max,
        )

    def grid_value(self, value: Any) -> Any:
        """The value as the grid holds it (a relation by its labels, a computed cell as text)."""
        if self.computed:
            return self.show(value)
        if self.type == "relation":
            labels = self._labels_of(value)
            return labels if self.many else (labels[0] if labels else None)
        return value.date() if isinstance(value, datetime) else value

    def from_grid(self, value: Any) -> Any:
        """The value the grid sent (a relation by its labels) as the keys the row stores."""
        if self.type != "relation":
            return value
        by_label = {label: key for key, label in self.choices()}
        labels = keys_of(value)
        if any(v not in by_label for v in labels):
            raise ValueError(f"unknown row for relation {self.name!r}")
        keys = tuple(by_label[v] for v in labels)
        return keys if self.many else (keys[0] if keys else None)


def keys_of(value: Any) -> tuple[Any, ...]:
    """The keys a relation value holds (it is a key, a tuple of keys or empty)."""
    if value is None or value == ():
        return ()
    return tuple(value) if isinstance(value, (tuple, list)) else (value,)


def _number_text(value: int | float) -> str:
    if isinstance(value, int):
        return str(value)
    return str(int(value)) if value.is_integer() else format_number(value)


def row_key(row: Any, name: str) -> str | int:
    """The key of a row: its `name` field, which must be a non-empty text or an integer."""
    value = _field(row, name)
    if isinstance(value, bool) or not isinstance(value, (str, int)) or value == "":
        raise ValueError(f"every row needs a text or integer `{name}`")
    return value


def check_fields(fields: Sequence[DataField]) -> dict[str, DataField]:
    """The fields by name; `ValueError` for repeated names or a rollup that points at no relation."""
    by_name = {f.name: f for f in fields}
    if not fields or len(by_name) != len(fields):
        raise ValueError("DataView needs fields with unique names")
    for f in fields:
        _check_rollup_relation(f, by_name)
        if _adds_money(f, by_name):
            by_name[f.name] = dataclasses.replace(f, format="money")
    return by_name


def _check_rollup_relation(field: DataField, by_name: dict[str, DataField]) -> None:
    if field.type == "rollup" and field.relation and (by_name.get(field.relation) or field).type != "relation":
        raise ValueError(f"rollup {field.name!r}: {field.relation!r} is not a relation field")


def _adds_money(field: DataField, by_name: dict[str, DataField]) -> bool:
    """A rollup with no `format` whose result is an amount of a money field."""
    money = field.fn in ("sum", "avg", "min", "max") and (by_name.get(field.field) or field).type == "money"
    return field.type == "rollup" and field.format is None and money
