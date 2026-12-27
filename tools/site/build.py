"""Writes the pages of the documentation site into `.docs/pages`; `zensical build` makes the site from them.

    uv run python -m tools.site                   # everything
    uv run python -m tools.site button dialog     # only these components, to look at a page quickly

`zensical.toml` says which hand-written pages go in: the ones its navigation names.
"""

from __future__ import annotations

import argparse
import shutil
import time
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ardor.showcase.registry import DOCS, Doc, ordered

from . import docs, pages, preview, reference, shot
from .record import demos_of, record, showcase

OUT = docs.ROOT / ".docs"


def read_component(doc: Doc) -> pages.Component:
    """The page of the showcase with every demo recorded."""
    said = demos_of(doc.view, showcase().state)
    shown = tuple(preview.Shown(doc.slug, demo, record(doc.slug, demo)) for demo in said["demos"])
    return pages.Component(doc, said["description"], shown, said["props"] or {}, said["also"])


def write_components(out: Path, slugs: list[str], shoot: Callable[..., None] = shot.shoot) -> list[preview.Shown]:
    components = [read_component(doc) for doc in ordered() if not slugs or doc.slug in slugs]
    shown = [one for component in components for one in component.shown]
    previews = out / preview.FOLDER
    pages.write(out, components)
    preview.write_assets(previews, shown)
    for one in shown:
        if one.live:
            preview.write_demo(previews, one)
    shoot(shown, previews / "pictures")
    return shown


def summary(shown: list[preview.Shown]) -> str:
    reasons = Counter(one.take.reason for one in shown if not one.live)
    lines = [f"{len(shown)} demos: {sum(one.live for one in shown)} live, {sum(reasons.values())} pictures"]
    return "\n".join([*lines, *(f"  {count:3} {reason}" for reason, count in reasons.most_common())])


def main(argv: list[str] | None = None, out: Path = OUT) -> int:
    showcase()  # fills the registry
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("slugs", nargs="*", choices=[*DOCS, []], metavar="component")
    slugs: Any = parser.parse_args(argv).slugs
    started = time.monotonic()
    shutil.rmtree(out, ignore_errors=True)  # what an older build left would stay in the site
    docs.write(out, [page for page in docs.listed(docs.config_nav()) if page.endswith(".md")])
    shown = write_components(out / "pages" / "components", slugs)
    reference.write(out / "pages" / "reference")
    print(summary(shown), f"\nwritten to {out} in {time.monotonic() - started:.0f} s")
    return 0
