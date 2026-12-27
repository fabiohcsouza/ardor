"""The hand-written pages: what the navigation of `zensical.toml` lists is copied, with its links made to work there.

A page keeps the links that work on GitHub (`../../assets/images/a.png`, outside `docs/`); the site has the same picture
one folder up from `docs/`, so the copy loses a `../` and the picture comes along.
"""

from __future__ import annotations

import re
import shutil
import tomllib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "zensical.toml"
MERMAID = Path("src/ardor/libs/mermaid")  # the diagrams are drawn by the copy in the package, not by a CDN
# a Markdown link, or a `light:`/`dark:` picture of the home's front matter
PICTURE = re.compile(r"(?P<lead>\]\(|(?:light|dark): )(?P<up>(?:\.\./)+)(?P<file>assets/[^)#\s,]+)")


def listed(nav: Any) -> Iterator[str]:
    """Every page a navigation names, however deep."""
    if isinstance(nav, str):
        yield nav
    elif isinstance(nav, dict):
        for value in nav.values():
            yield from listed(value)
    else:
        for value in nav:
            yield from listed(value)


def config_nav(config: Path = CONFIG) -> Any:
    return tomllib.loads(config.read_text(encoding="utf-8"))["project"]["nav"]


def page_text(text: str, page: str, pictures: set[str]) -> str:
    """The page with its pictures inside the site; `pictures` gets their paths from the root of the repository."""
    outside = "../" * (len(Path(page).parts))  # docs/ itself is one level more than in the site

    def inside(match: re.Match[str]) -> str:
        if match["up"] != outside:
            return match[0]
        pictures.add(match["file"])
        return f"{match['lead']}{match['up'].removeprefix('../')}{match['file']}"

    return PICTURE.sub(inside, text)


def write(out: Path, pages: list[str], root: Path = ROOT) -> None:
    """Copies the pages into `out/pages`, and the changelog they include into `out`, where snippets look first."""
    pictures: set[str] = set()
    for page in pages:
        source, target = root / "docs" / page, out / "pages" / page
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(page_text(source.read_text(encoding="utf-8"), page, pictures), encoding="utf-8")
    for picture in sorted(pictures):
        target = out / "pages" / picture
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / picture, target)
    shutil.copytree(root / MERMAID, out / "pages" / "assets" / "vendor", dirs_exist_ok=True)
    changelog = (root / "CHANGELOG.md").read_text(encoding="utf-8")
    (out / "CHANGELOG.md").write_text(changelog.replace("](docs/", "]("), encoding="utf-8")
