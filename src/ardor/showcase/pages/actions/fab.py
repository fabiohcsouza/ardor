"""The Fab page."""

from __future__ import annotations

from ardor import Badge, Column, Fab, FloatingPanel, Text

from ...components import demo, page
from ...registry import docs
from .state import ActionsState

FAB_BOX = {"position": "relative", "width": "100%", "height": "9rem", "transform": "translateZ(0)"}


def fab_basic(s):
    # the transform on the container pins the button (fixed to the window) to the demo stage
    with Column(css=FAB_BOX, align="center", justify="center"):
        yield Text(f"{s.actions.fab_clicks} items created", muted=True)
        yield Fab("plus", "New item", on_click=ActionsState.new_fab)


def fab_icons(s):
    with Column(css=FAB_BOX, align="center", justify="center"):
        yield Badge("Hover the button", tone="outline")
        yield Fab("message-circle", "Open the chat", on_click=ActionsState.new_fab)


def fab_toast(s):
    with Column(css=FAB_BOX, align="center", justify="center"):
        yield Text("A click shows a notice.", muted=True)
        yield Fab("arrow-up", "Back to top", on_click=ActionsState.to_top)


def fab_panel(s):
    with Column(css=FAB_BOX, align="center", justify="center"):
        yield Text("A chat window opens beside the button.", muted=True)
        yield Fab("message-circle", "Chat", key="fab-chat", on_click=ActionsState.toggle_fab_panel)
    # outside the transformed box: the panel floats over the window, beside the Fab's place on screen
    with FloatingPanel(title="Chat", open=ActionsState.fab_panel, anchor="fab-chat"):
        yield Text("Closing keeps the content; the panel follows the Fab.", muted=True)


@docs("actions", "Fab")
def fab(s):
    yield page(
        "Fab",
        "A round button pinned to the bottom right corner of the window, for the main action of the screen.",
        demo(fab_basic, "Default", "In a real app it sits in the window corner; here the stage holds it."),
        demo(fab_icons, "Another icon"),
        demo(fab_toast, "With a notice"),
        demo(fab_panel, "With a floating panel", "A `FloatingPanel` anchored to the Fab: a small chat over any page."),
        props={
            "icon": "Lucide icon name.",
            "label": "Read by screen readers and shown as a hint.",
            "on_click": "Handler called on click.",
            "value": "What the handler receives.",
        },
    )
