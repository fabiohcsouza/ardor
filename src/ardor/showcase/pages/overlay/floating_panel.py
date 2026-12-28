"""The FloatingPanel page."""

from __future__ import annotations

from ardor import Button, Fab, FloatingPanel, Input, Text

from ...components import demo, page
from ...registry import docs
from .state import OverlayState


def floating_chat(s):
    yield Text(f"Draft kept: {s.overlay.floating_reply or '(empty)'}", muted=True, size="sm")
    yield Fab("message-circle", "Chat", key="floating-fab", on_click=OverlayState.toggle_floating)
    with FloatingPanel(title="Chat", open=OverlayState.floating, anchor="floating-fab"):
        yield Input(OverlayState.floating_reply, label="Message")


def floating_size(s):
    yield Button("Toggle the panel", variant="outline", on_click=OverlayState.toggle_floating_sized)
    with FloatingPanel(title="Small", open=OverlayState.floating_sized, width="18rem", height="12rem"):
        yield Text("A compact window: `width` and `height` take pixels or CSS sizes.", muted=True)


def floating_close(s):
    yield Button("Open", variant="outline", on_click=OverlayState.toggle_floating_controlled)
    yield Text(f"Closes handled: {s.overlay.floating_closes}", muted=True, size="sm")
    with FloatingPanel(title="Controlled", open=OverlayState.floating_controlled, on_close=OverlayState.hide_floating):
        yield Text("`on_close` receives False and decides what happens.", muted=True)


@docs("overlay", "FloatingPanel")
def floating_panel(s):
    yield page(
        "FloatingPanel",
        "A movable window over the page, opened from a `Fab`. Not modal: the page stays usable, closing keeps "
        "the content, and a narrow window turns it into a full sheet.",
        demo(
            floating_chat,
            "Opened from a Fab",
            "The panel opens beside the Fab and follows it. Drag the header, or focus it and use the arrow keys "
            "(Shift moves farther). Closing keeps the draft. The Fab sits at the window corner, as in an app.",
        ),
        demo(floating_size, "Size", "Without `anchor` the panel opens at the bottom right corner."),
        demo(floating_close, "Controlled close", "`on_close` replaces the automatic write to `open`."),
        props={
            "title": "Header text (default: a generic panel name).",
            "open": "Bound to a boolean field: True shows the panel; the close button and Esc write False.",
            "on_close": "Handler for the close button and Esc (receives False), in place of the automatic write.",
            "anchor": "Key of the `Fab` that opens it: the panel sits beside it and follows its position.",
            "width": "Panel width (default `24rem`); pixels or CSS sizes.",
            "height": "Panel height (default `24rem`).",
        },
    )
