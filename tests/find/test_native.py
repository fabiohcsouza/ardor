"""Find inside BlockEditor, Markdown and Chat in the native window.

uv run pytest -m native tests/find/test_native.py
"""

import multiprocessing
import os
import sys

import pytest

from .native import child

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


def test_find_highlights_steps_replaces_undoes_and_keeps_to_the_target_component():
    run("find")


def test_a_read_only_editor_finds_but_has_no_replace():
    run("find-readonly")


def test_a_lone_markdown_needs_a_click_before_it_takes_ctrl_f():
    run("markdown-sole")


def test_a_lone_chat_takes_ctrl_f_with_no_focus():
    run("chat-sole")
