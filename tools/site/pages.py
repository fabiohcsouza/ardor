"""The component pages, their index by group and their part of the navigation."""

from __future__ import annotations

import json
import textwrap
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from ardor.showcase.components.demo import code_of
from ardor.showcase.components.page import import_line
from ardor.showcase.components.props import props_rows
from ardor.showcase.registry import COVERED, GROUPS, Doc

from .preview import Shown, embed, picture


@dataclass(frozen=True, slots=True)
class Component:
    """A page of the showcase, read from its `page(...)`."""

    doc: Doc
    description: str
    shown: tuple[Shown, ...]
    props: Mapping[str, str]
    also: tuple[str, ...]


def covered(name: str) -> list[str]:
    """The public names documented on the page of another one."""
    return sorted(part for part, owner in COVERED.items() if owner == name)


def cell(text: str) -> str:
    """One line, its `|` escaped except in code, where Markdown needs no escape and would show it."""
    parts = " ".join(text.split()).split("`")
    return "`".join(part if n % 2 else part.replace("|", "\\|") for n, part in enumerate(parts))


def table(head: tuple[str, ...], rows: Sequence[tuple[str, ...]]) -> str:
    lines = [head, tuple("---" for _ in head), *rows]
    return "\n".join(f"| {' | '.join(line)} |" for line in lines)


def props_md(name: str, props: Mapping[str, str]) -> str:
    rows = [
        (f"`{prop}`", cell(f"`{kind}`"), cell(f"`{default}`") if default != "—" else "", cell(text))
        for prop, kind, default, text in props_rows(name, props)
    ]
    return "## Properties\n\n" + table(("Property", "Type", "Default", "Meaning"), rows)


def fence(code: str) -> str:
    return f"```python\n{code}\n```"


def demo_md(shown: Shown, *, first: bool) -> str:
    """The title, the text and the two tabs of a demo."""
    demo = shown.demo
    preview = embed(shown, first=first) if shown.live else picture(shown)
    tabs = [
        f'=== "{name}"\n\n{textwrap.indent(body, "    ")}'
        for name, body in (("Preview", preview), ("Code", fence(code_of(demo))))
    ]
    head = [f"## {demo.title}"] if demo.title else []
    return "\n\n".join([*head, *([demo.description] if demo.description else []), *tabs])


def head_md(title: str, description: str) -> str:
    """The title, with the description where the theme reads the line under it: plain text there."""
    plain = " ".join(description.replace("`", "").replace("**", "").split())
    return f"---\ndescription: {json.dumps(plain, ensure_ascii=False)}\n---\n\n# {title}"


def component_md(component: Component) -> str:
    name = component.doc.name
    parts = [head_md(name, component.description), fence(import_line(name, component.also))]
    live = [shown for shown in component.shown if shown.live]
    parts += [demo_md(shown, first=shown is live[0] if live else False) for shown in component.shown]
    if component.props:
        parts.append(props_md(name, component.props))
    if names := covered(name):
        parts.append("## Related API")
        parts += [f"::: ardor.{part}" for part in names]
    return "\n\n".join(parts) + "\n"


def index_md(components: list[Component]) -> str:
    groups: dict[str, list[str]] = defaultdict(list)
    for one in components:
        groups[one.doc.group].append(f"- [{one.doc.name}]({one.doc.slug}.md): {' '.join(one.description.split())}")
    parts = [head_md("Components", "Every component and function of ardor, by group.")]
    for key, lines in groups.items():
        parts += [f"## {GROUPS[key].title}", GROUPS[key].blurb, "\n".join(lines)]
    return "\n\n".join(parts) + "\n"


def summary_md(components: list[Component]) -> str:
    """The navigation of this folder (`SUMMARY.md`): the index and a section by group."""
    lines = ["- [All components](index.md)"]
    group = ""
    for one in components:
        if one.doc.group != group:
            group = one.doc.group
            lines.append(f"- {GROUPS[group].title}")
        lines.append(f"    - [{one.doc.name}]({one.doc.slug}.md)")
    return "\n".join(lines) + "\n"


def write(out: Path, components: list[Component]) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for one in components:
        (out / f"{one.doc.slug}.md").write_text(component_md(one), encoding="utf-8")
    (out / "index.md").write_text(index_md(components), encoding="utf-8")
    (out / "SUMMARY.md").write_text(summary_md(components), encoding="utf-8")
