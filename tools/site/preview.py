"""What a component page shows of a demo: a frame that answers clicks, or a picture of it.

`embed` is the only place with HTML of ours: change the markup there and every page follows.
"""

from __future__ import annotations

import html
import shutil
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from ardor import vendor
from ardor.showcase.components.demo import Demo

from .clock import date_js
from .record import Recording, dumps

HERE = Path(__file__).resolve().parent
STATIC = Path(vendor.__file__).resolve().parent / "static"
SERVER_PART = "// ---- src/90-transport.js"  # the renderer from here on talks to a Python process
FOLDER = "previews"  # beside the component pages
ROOM = "26rem"  # what opens over the page (a list, a dialog) needs a taller frame than the control
POPUPS = {
    *("select", "combobox", "colorpicker", "datepicker", "timepicker", "emoji-panel", "popover", "dropdown-menu"),
    *("context-menu", "menubar", "navigation-menu", "hovercard", "dialog", "sheet", "drawer", "command-palette"),
    *("tour", "block_editor", "datagrid"),
}
EFFECTS = {"toast", "dialog"}
LIBS = {"mermaid": "mermaid", "map": "leaflet", "code-editor": "codemirror", "pdf-view": "pdfjs", "terminal": "xterm"}


@dataclass(frozen=True, slots=True)
class Shown:
    """A demo of a page and how it is shown."""

    slug: str
    demo: Demo
    take: Recording

    @property
    def live(self) -> bool:
        return self.take.reason is None

    @property
    def name(self) -> str:
        return self.demo.title or self.slug

    @property
    def command(self) -> str:
        return f"uvx --from pyardor demo --page {self.slug}"


def _kinds(take: Recording) -> set[str]:
    return {node[0] for node in take.data["nodes"]}


def _roomy(take: Recording) -> bool:
    answers = (one for found in take.data["maps"] for one in found.values() if isinstance(one, list))
    return bool(_kinds(take) & POPUPS) or any(op in EFFECTS for _place, extra in answers for op, *_ in extra)


def embed(shown: Shown, *, first: bool) -> str:
    """The live preview. `first` in its page: it brings the script that sizes the frames and passes the theme on."""
    title = html.escape(f"{shown.name}: live preview", quote=True)
    frame = (
        f'<iframe src="{FOLDER}/frame.html?{shown.demo.id}" title="{title}" loading="lazy" data-ardor-preview '
        f'style="display: block; width: 100%; height: {ROOM if _roomy(shown.take) else "12rem"}; border: 0"></iframe>'
    )
    return frame + (f'\n<script src="{FOLDER}/embed.js"></script>' if first else "")


def picture(shown: Shown) -> str:
    """The demo in light and dark, for one that needs Python behind it."""
    alt = f"{shown.name}, drawn by ardor"
    views = [
        f"![{alt} in the {theme} theme]({FOLDER}/pictures/{shown.demo.id}-{theme}.png#only-{theme})"
        for theme in ("light", "dark")
    ]
    return "\n".join(views) + f"\n\nRun the demo to try this: `{shown.command}`"


def write_demo(out: Path, shown: Shown) -> None:
    """The recording of a live demo and the files it plays."""
    data = shown.take.data | {"command": shown.command, "room": ROOM if _roomy(shown.take) else None}
    target = out / "demos" / f"{shown.demo.id}.js"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(f"window.ARDOR_TAKE = {dumps(data)};\n", encoding="utf-8")
    for name, file in shown.take.media.items():
        (out / "media").mkdir(exist_ok=True)
        shutil.copyfile(file, out / "media" / name)


def _renderer() -> str:
    renderer, mark, _server = (STATIC / "renderer.js").read_text(encoding="utf-8").partition(SERVER_PART)
    if not mark:
        raise LookupError(f"renderer.js has no {SERVER_PART!r}")
    return renderer


def write_assets(out: Path, shown: Iterable[Shown]) -> None:
    """What every frame shares, once: the renderer without its server part, the styles and the libs in use."""
    live = [one.take for one in shown if one.live]
    if not live:
        return
    out.mkdir(parents=True, exist_ok=True)
    for file in (HERE / "static").iterdir():
        shutil.copyfile(file, out / file.name)
    shutil.copyfile(STATIC / "ardor.css", out / "ardor.css")
    (out / "renderer.js").write_text(_renderer(), encoding="utf-8")
    libs = sorted({lib for take in live for kind, lib in LIBS.items() if kind in _kinds(take)})
    for lib in libs:
        shutil.copytree(vendor.path(lib), out / "vendor" / lib, dirs_exist_ok=True)
    config = live[0].config | {
        "theme": "system",
        "keys": [],  # the shortcuts of the showcase, not of the demo
        "title": "Preview",
        "vendor": {lib: f"vendor/{lib}" for lib in libs},
    }
    text = f"{date_js()}window.ARDOR_CONFIG = {dumps(config)};\n"
    (out / "config.js").write_text(text, encoding="utf-8")
