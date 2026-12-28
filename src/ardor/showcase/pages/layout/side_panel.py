"""The SidePanel page."""

from __future__ import annotations

from ardor import Button, Page, Row, SidePanel, Tabs, Text

from ...components import FRAME, demo, page
from ...registry import docs
from .state import LayoutState


def sidepanel_basic(s):
    with Row(height=28, width="100%", css=FRAME):
        yield SidePanel(Page(Text("Menu", weight="medium")), size=LayoutState.side_w, minimum=140, maximum=360)
        with Page():
            yield Text("Content: does not resize along with the panel.", muted=True, size="sm")
    yield Text(f"Width: {s.layout.side_w}px", muted=True, size="sm")


def sidepanel_right(s):
    with Row(height=24, width="100%", css=FRAME):
        with Page():
            yield Text("Content", muted=True, size="sm")
        yield SidePanel(Page(Text("Details", weight="medium")), size=200, minimum=120, maximum=320, side="right")


def sidepanel_tools(s):
    tabs = [("search", "Search", {"icon": "search"}), ("library", "Library", {"icon": "book-open"})]
    with Row(height=56, width="100%", css=FRAME):
        with Page():
            yield Text("Content", muted=True, size="sm")
            if not s.layout.panel_open:
                yield Button("Open panel", variant="outline", on_click=LayoutState.show_panel)
        with (
            SidePanel(side="right", size=220, open=LayoutState.panel_open, pinned=LayoutState.panel_pinned),
            Page(),
            Tabs(value=LayoutState.panel_tab, tabs=tabs, variant="icons", label="Side panel"),
        ):
            yield Text(f"Panel: {s.layout.panel_tab}.", muted=True, size="sm")


@docs("layout", "SidePanel")
def sidepanel_doc(s):
    yield page(
        "SidePanel",
        "A side panel with a drag handle: only it changes width, without wrapping the page in a `Resizable`. "
        "For a movable window that floats over the page, opened from a `Fab`, see `FloatingPanel`.",
        demo(
            sidepanel_basic,
            "Default",
            "`size` binds to a field in px; it writes when the handle is released or the keyboard is used.",
            width=44,
        ),
        demo(sidepanel_right, "On the right", '`side="right"` puts the handle on the left edge.', width=44),
        demo(
            sidepanel_tools,
            "Pin and close",
            "`open=` adds a close button and `pinned=` a pin: unpinned, the panel floats over the content.",
            width=44,
        ),
        props={
            "size": "Width in px (default 280). Accepts a state field.",
            "minimum": "Minimum width in px (default 160).",
            "maximum": "Maximum width in px (default 480).",
            "side": "`left` (default) or `right`: the side of the page the panel sits on.",
            "open": "Bound to a state field, adds a close button; False hides the panel (default True).",
            "pinned": "Adds a pin button. True sits beside the content, False floats over it (default: no button).",
            "on_close": "Handler for the close button, in place of the automatic write.",
            "on_pin": "Handler for the pin button (receives the new value), in place of the automatic write.",
            "on_change": "Handler that receives the width (px) when the handle is released; "
            "replaces the automatic write.",
        },
    )
