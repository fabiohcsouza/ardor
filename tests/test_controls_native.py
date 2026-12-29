"""Select-like controls, the event calendar and the sidebar row action in the native window.

uv run pytest -m native tests/test_controls_native.py
"""

import multiprocessing
import os
import sys

import pytest
from native_controls import KINDS, child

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


@pytest.mark.parametrize("slug", list(KINDS))
def test_triggers_and_options_show_the_pointer_and_lift_on_hover(slug):
    run(f"select-{slug}")


def test_clicking_a_calendar_event_opens_it_in_a_dialog():
    run("event-calendar-open")


def test_more_in_a_calendar_day_opens_a_popover_with_its_events():
    run("event-calendar-more")


def test_a_queueing_chat_input_sends_while_running_with_enter_and_the_button():
    run("queue-send")


def test_a_nav_row_action_fits_the_sidebar_shows_on_focus_and_runs():
    run("row-action")


def test_a_nav_row_with_an_action_is_as_wide_as_a_plain_nav_item():
    run("row-action-width")


def test_a_key_capture_field_takes_the_next_combo_and_keeps_it_from_app_shortcuts():
    run("key-capture")


def test_a_number_field_shows_the_clamp_python_stored_even_when_the_state_did_not_change():
    run("number-clamp")


def test_a_grid_that_cannot_be_edited_keeps_the_normal_text_colour():
    run("grid-text-color")


def test_a_flush_item_has_no_side_padding():
    run("item-flush")


def test_a_menu_longer_than_the_window_stays_inside_and_scrolls_to_its_last_item():
    run("long-menu")


def test_a_control_goes_back_to_the_value_of_an_app_that_refuses_the_change():
    run("refused")


def test_line_tabs_scroll_a_search_has_one_clear_button_and_a_read_only_document_has_no_empty_line():
    run("pieces")


def test_a_graph_settles_around_a_node_with_many_edges():
    run("graph-hubs")


def test_icon_tabs_keep_focus_and_a_board_of_hidden_shapes_is_not_empty():
    run("icon-panels")


def test_a_side_panel_unpins_and_closes_from_its_buttons():
    run("side-panel")


def test_a_floating_panel_opens_beside_the_fab_keeps_its_draft_and_moves_inside_the_window():
    run("floating-panel")


def test_tooltip_menu_width_and_hover_grip():
    run("look-gaps")


def test_a_compact_page_lines_its_children_up():
    run("page-width")


def test_a_mouse_click_on_a_combobox_selects_its_label_for_a_new_search():
    run("combobox-click-selects-label")


def test_a_collapsed_sidebar_hides_wide_group_content_and_shows_its_rail_icons():
    run("sidebar-collapsed-children")
