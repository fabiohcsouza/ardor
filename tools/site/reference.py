"""The reference: the public names with no component page, from their docstrings, and an index of all of them."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import ardor
from ardor.showcase.registry import COVERED, DOCS, slug_of

from .pages import head_md, table


@dataclass(frozen=True, slots=True)
class Subject:
    title: str
    description: str
    names: tuple[str, ...]
    module: str = "ardor"


SUBJECTS = {
    "app": Subject(
        "App",
        "The application: its window, its menu and the settings it keeps.",
        ("App", "Menu", "MenuEntry", "TrayEntry", "Prefs", "ThemeMode", "Density", "ToastPosition"),
    ),
    "state": Subject(
        "State",
        "The data of an app and the fields its controls write to.",
        ("State", "Field", "FieldRef", "FrozenStateError"),
    ),
    "types": Subject(
        "Nodes and types",
        "The base of every component and the types to annotate your own code with.",
        ("Node", "Handler", "AlertTone", "AvatarSize", "ButtonVariant", "ChatRole", "Tone"),
    ),
    "testing": Subject(
        "Testing",
        "Drive an app from a test, without a window.",
        ("Tester", "TrayProbe", "capture"),
        "ardor.testing",
    ),
}


def pages_of(name: str) -> list[str]:
    """The pages that document a public name, from the root of the site."""
    owner = COVERED.get(name, name)
    components = [f"components/{doc.slug}.md" for doc in DOCS.values() if doc.name == owner]
    subjects = [f"reference/{key}.md" for key, one in SUBJECTS.items() if one.module == "ardor" and name in one.names]
    return components + subjects


def subject_md(subject: Subject) -> str:
    parts = [head_md(subject.title, subject.description)]
    return "\n\n".join(parts + [f"::: {subject.module}.{name}" for name in subject.names]) + "\n"


def _link(name: str) -> str:
    page = pages_of(name)[0]
    anchor = "" if page == f"components/{slug_of(name)}.md" else f"#ardor.{name}"
    return f"[`{name}`]({page.removeprefix('reference/') if page.startswith('reference/') else f'../{page}'}{anchor})"


def index_md() -> str:
    subjects = "\n".join(f"- [{one.title}]({key}.md): {one.description}" for key, one in SUBJECTS.items())
    rows = [(_link(name),) for name in sorted(ardor.__all__, key=str.lower)]
    head = head_md("Reference", "Every public name of ardor and the page that documents it.")
    return "\n\n".join([head, "## By subject", subjects, "## By name", table(("Name",), rows)]) + "\n"


def summary_md() -> str:
    """The navigation of this folder (`SUMMARY.md`)."""
    return "\n".join(["- [All names](index.md)", *(f"- [{s.title}]({key}.md)" for key, s in SUBJECTS.items())]) + "\n"


def write(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for key, subject in SUBJECTS.items():
        (out / f"{key}.md").write_text(subject_md(subject), encoding="utf-8")
    (out / "index.md").write_text(index_md(), encoding="utf-8")
    (out / "SUMMARY.md").write_text(summary_md(), encoding="utf-8")
