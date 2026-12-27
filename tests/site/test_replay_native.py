"""A built preview in a hidden browser: its clicks, the line for what was not recorded, its height and its theme.

uv run pytest -m native tests/site/test_replay_native.py
"""

import importlib.util
import multiprocessing

import pytest
from site_child import click_through

pytestmark = pytest.mark.native
skip_if_no_qt = pytest.mark.skipif(
    importlib.util.find_spec("PySide6") is None,
    reason="the site builder takes its pictures with Qt, installed on Linux only",
)


@skip_if_no_qt
def test_a_live_preview_answers_clicks_and_follows_the_theme(tmp_path):
    context = multiprocessing.get_context("spawn")
    queue = context.Queue()
    process = context.Process(target=click_through, args=(str(tmp_path / "components"), queue))
    process.start()
    try:
        error = queue.get(timeout=120)
    finally:
        process.join(timeout=30)
    assert error is None, error
