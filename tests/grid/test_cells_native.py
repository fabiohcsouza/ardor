"""Rating, progress and option tones in the native window.

uv run pytest -m native tests/grid/test_cells_native.py
"""

import multiprocessing
import os
import sys

import pytest

from .native_cells import child

HAS_DISPLAY = bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")) or sys.platform != "linux"
pytestmark = [pytest.mark.native, pytest.mark.skipif(not HAS_DISPLAY, reason="needs a display")]


def run(scenario: str) -> dict:
    context = multiprocessing.get_context("spawn")
    queue = context.Queue()
    process = context.Process(target=child, args=(scenario, queue))
    process.start()
    try:
        result = queue.get(timeout=120)
    finally:
        process.join(timeout=30)
    assert result["ok"], result.get("error", "") + "\n" + result.get("trace", "")
    return result


def test_rating_progress_and_option_tones_paint_and_edit():
    run("cell-types")


def test_rule_tones_paint_and_follow_an_edit():
    run("rules")


def test_row_handle_drags_and_alt_arrows_move_a_row():
    run("row-move")
