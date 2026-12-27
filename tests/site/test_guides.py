"""Runs the code of the hand-written docs (`docs/index.md`, `docs/start` and `docs/guides`), without a window.

How a fence is marked:

- ```` ```python ````: a whole example. It runs as a script (`__name__ == "__main__"`): every `App` it runs is
  mounted on a `Tester`, everything clickable is clicked, and its `test_*` functions are called.
- ```` ```py ````: a fragment. The page highlights it the same way; it does not run.
- A fence with `title="name.ext"` is also written to a file of that name, and a titled `.py` block can be imported
  by the later blocks of the same page (`from app import Todo`).
"""

import importlib.util
import logging
import re
import sys
from pathlib import Path
from types import ModuleType

import pytest

from ardor import App, JsComponent
from ardor.testing import Tester
from ardor.tree import iter_nodes

DOCS = Path(__file__).resolve().parents[2] / "docs"
PAGES = sorted([DOCS / "index.md", *DOCS.glob("start/*.md"), *DOCS.glob("guides/*.md")])
FENCE = re.compile(r"^( *)```(\w+)([^\n]*)\n(.*?)^\1```", re.MULTILINE | re.DOTALL)
TITLE = re.compile(r'title="([^"]+)"')


def blocks(page: Path) -> list[tuple[str, str | None, str]]:
    """`(language, title, code)` of each fence, without the indentation it has inside a tab or an admonition."""
    found = []
    for indent, language, info, body in FENCE.findall(page.read_text(encoding="utf-8")):
        code = "".join(line.removeprefix(indent) for line in body.splitlines(keepends=True))
        title = TITLE.search(info)
        found.append((language, title[1] if title else None, code))
    return found


def click_everything(tester: Tester) -> None:
    for node in list(iter_nodes(tester.tree)):
        if "click" in node.events:
            tester.send(node, "click")


def run_block(code: str, path: Path, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    path.write_text(code, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("__main__", path)
    assert spec
    assert spec.loader
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "__main__", module)
    monkeypatch.setitem(sys.modules, path.stem, module)
    apps: list[App] = []
    monkeypatch.setattr(App, "run", lambda app, **_: apps.append(app) or app.state)
    spec.loader.exec_module(module)
    for app in apps:
        tester = Tester(app)
        click_everything(tester)
        tester.close()
    tests = [fn for name, fn in list(module.__dict__.items()) if name.startswith("test_") and callable(fn)]
    for test in tests:
        test()
    assert apps or tests or "Tester" in module.__dict__, "a ```python block must run an app or a test; else use ```py"
    return module


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.relative_to(DOCS).as_posix())
def test_page_code_runs(page: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture):
    monkeypatch.setattr(JsComponent, "registry", list(JsComponent.registry))  # a page's components stay in the page
    monkeypatch.setattr(sys, "argv", ["app.py"])
    found = blocks(page)
    for _, title, code in found:
        if title:
            (tmp_path / title).write_text(code, encoding="utf-8")
    for number, (language, title, code) in enumerate(found):
        if language == "python":
            run_block(code, tmp_path / (title or f"block_{number}.py"), monkeypatch)
            errors = [r.getMessage() for r in caplog.records if r.levelno >= logging.ERROR]
            assert not errors, f"block {number} of {page.name}: {errors}"
