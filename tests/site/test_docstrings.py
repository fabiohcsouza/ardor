"""Every public class and function shows how to use it, and the code in its docstring runs.

A ```` ```python ```` block in a docstring runs with every public name of `ardor` already imported. A `view(s)` it
defines is mounted on a `Tester`; other functions (handlers) are only defined.
"""

import inspect
import re
import runpy
from pathlib import Path

import pytest

import ardor
from ardor import App, JsComponent, State
from ardor.testing import Tester

NAMES = sorted(n for n in ardor.__all__ if inspect.isclass(o := getattr(ardor, n)) or inspect.isfunction(o))
FENCE = re.compile(r"^```python\n(.*?)^```", re.MULTILINE | re.DOTALL)


def doc(name: str) -> str:
    return inspect.cleandoc(getattr(ardor, name).__doc__ or "")


@pytest.mark.parametrize("name", NAMES)
def test_public_name_has_an_example(name: str):
    inline = re.search(rf"`[^`\n]*\b{name}\(", doc(name))
    assert inline or FENCE.search(doc(name)), f"{name}: add a ```python block to its docstring"


@pytest.mark.parametrize("name", [n for n in NAMES if FENCE.search(doc(n))])
def test_docstring_code_runs(name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(JsComponent, "registry", list(JsComponent.registry))  # an example's component stays here
    public = {n: getattr(ardor, n) for n in ardor.__all__}
    for number, block in enumerate(FENCE.findall(doc(name))):
        path = tmp_path / f"example_{number}.py"
        path.write_text(block, encoding="utf-8")
        namespace = runpy.run_path(str(path), init_globals=public)
        if view := namespace.get("view"):
            Tester(App(namespace.get("state", State()), view)).close()
