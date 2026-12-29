"""Find inside BlockEditor, Markdown and Chat in the real (headless) window.

    uv run python tests/find/native.py find
    uv run python tests/find/native.py find-readonly
    uv run python tests/find/native.py markdown-sole
    uv run python tests/find/native.py chat-sole

Used by tests/find/test_native.py (`uv run pytest -m native`). Each scenario runs in its own process.
"""

from __future__ import annotations

import json
import os
import sys
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from native_driver import Page

from ardor import (
    App,
    Block,
    BlockEditor,
    Chat,
    ChatMessage,
    Input,
    Markdown,
    State,
    Text,
    blocks_to_markdown,
)
from ardor.transport.native import NativeTransport, run_native

HELPERS = """
window.press = (target, key, opts = {}) => {
  const ev = new KeyboardEvent('keydown', {key, bubbles: true, cancelable: true, ...opts});
  target.dispatchEvent(ev);
  return ev.defaultPrevented;
};
true
"""


class Doc(State):
    doc: tuple[Block, ...] = (
        Block("p1", "paragraph", "alpha beta alpha"),
        Block("p2", "paragraph", "gamma alpha"),
    )
    events: int = 0
    hits: int = 0

    def edited(self, blocks: tuple[Block, ...]) -> None:
        self.doc = blocks
        self.events += 1

    def hit(self) -> None:
        self.hits += 1


def view(s: Doc):
    yield Input("elsewhere", key="elsewhere")
    yield BlockEditor(s.doc, on_change=Doc.edited, key="ed")
    yield Markdown("# Alpha title\n\nSecond alpha paragraph.", key="md")
    yield Chat(
        ChatMessage("Hello alpha", role="user"),
        ChatMessage("Second alpha in chat"),
        key="chat",
        height=40,
    )
    yield Text(blocks_to_markdown(s.doc), key="docmd")
    yield Text(str(s.events), key="events")
    yield Text(str(s.hits), key="hits")


def app() -> App[Any]:
    return App(Doc(), view, keys={"Ctrl+K": Doc.hit})


class Locked(State):
    doc: tuple[Block, ...] = (Block("p1", "paragraph", "alpha beta alpha"),)


def locked_view(s: Locked):
    yield BlockEditor(s.doc, readonly=True, key="ed")


def locked_app() -> App[Any]:
    return App(Locked(), locked_view)


class MarkdownOnly(State):
    pass


def markdown_only_view(s: MarkdownOnly):
    yield Markdown("# Alpha title\n\nSecond alpha paragraph.", key="md")


def markdown_only_app() -> App[Any]:
    return App(MarkdownOnly(), markdown_only_view)


class ChatOnly(State):
    pass


def chat_only_view(s: ChatOnly):
    yield Chat(
        ChatMessage("Hello alpha", role="user"),
        ChatMessage("Second alpha in chat"),
        key="chat",
        height=40,
    )


def chat_only_app() -> App[Any]:
    return App(ChatOnly(), chat_only_view)


def _press(page: Page, target: str, key: str, opts: str = "") -> bool:
    extra = f", {opts}" if opts else ""
    return page.js(f"press({target}, {json.dumps(key)}{extra})")


def blocks_find(page: Page) -> dict[str, Any]:
    """Find, next/previous, replace, replace all, undo, Markdown, Chat and the shortcut scope."""
    page.js(HELPERS)
    page.until("document.querySelector('[data-key=ed] .ui-block-text')")
    page.until("document.querySelector('[data-key=md] h1')")
    page.until("document.querySelector('[data-key=chat] .ui-chat-text')")
    assert page.js("!!(window.Highlight && CSS.highlights)"), "the WebView lacks the CSS Custom Highlight API"
    before = page.js("[...document.querySelectorAll('[data-key=ed] .ui-block-text')].map(e => e.innerHTML)")

    # with several documents on the page and no focus or pointer in one, Ctrl+F is not taken
    assert _press(page, "document.body", "f", "{ctrlKey: true}") is False
    assert page.js("!document.querySelector('.ui-find')")

    # focus inside the editor: Ctrl+F belongs to it
    page.js("document.querySelectorAll('[data-key=ed] .ui-block-text')[0].focus(); true")
    assert _press(page, "document.activeElement", "f", "{ctrlKey: true}") is True
    page.until("document.querySelector('[data-key=ed] .ui-find')")
    page.until("document.activeElement === document.querySelector('[data-key=ed] .ui-find-search input')")
    page.type("[data-key=ed] .ui-find-search input", "alpha")
    page.until("document.querySelector('[data-key=ed] .ui-find-count').textContent === '1 of 3'")
    assert page.js("document.querySelectorAll('[data-key=ed] .ui-find-replace').length") == 1
    assert page.js("CSS.highlights.get('ardor-find')?.size") == 3
    assert page.js("CSS.highlights.get('ardor-find-current')?.size") == 1
    assert page.js("[...document.querySelectorAll('[data-key=ed] .ui-block-text')].map(e => e.innerHTML)") == before

    page.click("[data-key=ed] .ui-find-next")
    page.until("document.querySelector('[data-key=ed] .ui-find-count').textContent === '2 of 3'")
    page.click("[data-key=ed] .ui-find-prev")
    page.until("document.querySelector('[data-key=ed] .ui-find-count').textContent === '1 of 3'")
    page.js(
        "(() => { const i = document.querySelector('[data-key=ed] .ui-find-search input'); i.focus();"
        " return press(i, 'Enter'); })()"
    )
    page.until("document.querySelector('[data-key=ed] .ui-find-count').textContent === '2 of 3'")
    page.js(
        "(() => { const i = document.querySelector('[data-key=ed] .ui-find-search input');"
        " return press(i, 'Enter', {shiftKey: true}); })()"
    )
    page.until("document.querySelector('[data-key=ed] .ui-find-count').textContent === '1 of 3'")

    # replace one match: Python receives the new document through on_change
    page.type("[data-key=ed] .ui-find-replace-input input", "omega")
    page.click("[data-key=ed] .ui-find-replace-btn")
    page.until(
        "[...document.querySelectorAll('[data-key=ed] .ui-block-text')].map(e => e.textContent).join('|')"
        " === 'omega beta alpha|gamma alpha'"
    )
    page.until("document.querySelector('[data-key=docmd]').textContent.includes('omega beta alpha')")
    page.until("Number(document.querySelector('[data-key=events]').textContent) >= 1")
    page.until("document.querySelector('[data-key=ed] .ui-find-count').textContent === '1 of 2'")
    assert _press(page, "document.activeElement", "Escape") is True
    page.until("!document.querySelector('[data-key=ed] .ui-find')")
    assert page.js("document.activeElement === document.querySelectorAll('[data-key=ed] .ui-block-text')[0]")
    assert page.js("!CSS.highlights.has('ardor-find') && !CSS.highlights.has('ardor-find-current')")

    # Ctrl+Z undoes the replacement in the document and in Python
    assert _press(page, "document.activeElement", "z", "{ctrlKey: true}") is True
    page.until(
        "[...document.querySelectorAll('[data-key=ed] .ui-block-text')].map(e => e.textContent).join('|')"
        " === 'alpha beta alpha|gamma alpha'"
    )
    page.until("document.querySelector('[data-key=docmd]').textContent.includes('alpha beta alpha')")

    # replace all
    assert _press(page, "document.activeElement", "f", "{ctrlKey: true}") is True
    page.until("document.querySelector('[data-key=ed] .ui-find')")
    page.type("[data-key=ed] .ui-find-search input", "alpha")
    page.until("document.querySelector('[data-key=ed] .ui-find-count').textContent === '1 of 3'")
    page.type("[data-key=ed] .ui-find-replace-input input", "X")
    page.click("[data-key=ed] .ui-find-replace-all")
    page.until(
        "[...document.querySelectorAll('[data-key=ed] .ui-block-text')].map(e => e.textContent).join('|')"
        " === 'X beta X|gamma X'"
    )
    page.until("document.querySelector('[data-key=docmd]').textContent.includes('gamma X')")
    assert _press(page, "document.activeElement", "Escape") is True
    page.until("!document.querySelector('[data-key=ed] .ui-find')")

    # an app shortcut still works, and Ctrl+F outside every component does not open find
    hits = int(page.js("document.querySelector('[data-key=hits]').textContent"))
    _press(page, "document.activeElement", "k", "{ctrlKey: true}")
    page.until(f"document.querySelector('[data-key=hits]').textContent === '{hits + 1}'")
    page.js("document.querySelector('[data-key=elsewhere] input').focus(); true")
    assert _press(page, "document.activeElement", "f", "{ctrlKey: true}") is False
    assert page.js("!document.querySelector('.ui-find')")

    # Markdown: clicked inside it, no replace row
    page.js(
        "(() => { document.activeElement?.blur?.();"
        " const md = document.querySelector('[data-key=md]');"
        " md.querySelector('h1').dispatchEvent(new PointerEvent('pointerdown', {bubbles: true, cancelable: true}));"
        " return press(document.body, 'f', {ctrlKey: true}); })()"
    )
    page.until("document.querySelector('[data-key=md] .ui-find')")
    page.type("[data-key=md] .ui-find-search input", "alpha")
    page.until("document.querySelector('[data-key=md] .ui-find-count').textContent === '1 of 2'")
    assert page.js("document.querySelectorAll('[data-key=md] .ui-find-replace').length") == 0
    assert page.js("CSS.highlights.get('ardor-find')?.size") == 2
    assert page.js("getComputedStyle(document.querySelector('[data-key=md] h1')).marginTop === '0px'")
    page.click("[data-key=md] .ui-find-next")
    page.until("document.querySelector('[data-key=md] .ui-find-count').textContent === '2 of 2'")
    page.click("[data-key=md] .ui-find-close")
    page.until("!document.querySelector('[data-key=md] .ui-find')")
    assert page.js("!CSS.highlights.has('ardor-find')")

    # Chat: focused as a whole, no replace row, focus comes back on close
    assert page.js(
        "(() => { const el = document.querySelector('[data-key=chat]'); el.focus();"
        " return press(el, 'f', {ctrlKey: true}); })()"
    )
    page.until("document.querySelector('[data-key=chat] .ui-find')")
    page.type("[data-key=chat] .ui-find-search input", "alpha")
    page.until("document.querySelector('[data-key=chat] .ui-find-count').textContent === '1 of 2'")
    assert page.js("document.querySelectorAll('[data-key=chat] .ui-find-replace').length") == 0
    assert page.js("CSS.highlights.get('ardor-find')?.size") == 2
    page.click("[data-key=chat] .ui-find-next")
    page.until("document.querySelector('[data-key=chat] .ui-find-count').textContent === '2 of 2'")
    page.click("[data-key=chat] .ui-find-close")
    page.until("!document.querySelector('[data-key=chat] .ui-find')")
    assert page.js("document.activeElement === document.querySelector('[data-key=chat]')")
    assert page.js("!CSS.highlights.has('ardor-find')")
    return {"matches": 3}


def blocks_readonly(page: Page) -> dict[str, Any]:
    """A read-only editor finds but offers no replace and leaves the text alone."""
    page.js(HELPERS)
    page.until("document.querySelector('[data-key=ed] .ui-block-text')")
    assert page.js("document.querySelector('[data-key=ed] .ui-block-text').contentEditable") == "false"
    before = page.js("document.querySelector('[data-key=ed] .ui-block-text').innerHTML")
    assert _press(page, "document.body", "f", "{ctrlKey: true}") is True
    page.until("document.querySelector('[data-key=ed] .ui-find')")
    page.type("[data-key=ed] .ui-find-search input", "alpha")
    page.until("document.querySelector('[data-key=ed] .ui-find-count').textContent === '1 of 2'")
    assert page.js("!document.querySelector('[data-key=ed] .ui-find-replace')")
    assert page.js("!document.querySelector('[data-key=ed] .ui-find-replace-btn')")
    page.js(
        "(() => { const i = document.querySelector('[data-key=ed] .ui-find-search input'); i.focus();"
        " return press(i, 'Escape'); })()"
    )
    page.until("!document.querySelector('[data-key=ed] .ui-find')")
    assert page.js("document.querySelector('[data-key=ed] .ui-block-text').innerHTML") == before
    assert page.js("!CSS.highlights.has('ardor-find')")
    return {"matches": 2}


def markdown_alone(page: Page) -> dict[str, Any]:
    """A lone Markdown does not take Ctrl+F with nothing focused, clicked or selected; a click opens it."""
    page.js(HELPERS)
    page.until("document.querySelector('[data-key=md] h1')")
    assert _press(page, "document.body", "f", "{ctrlKey: true}") is False
    assert page.js("!document.querySelector('.ui-find')")
    page.js(
        "(() => { const md = document.querySelector('[data-key=md]');"
        " md.querySelector('h1').dispatchEvent(new PointerEvent('pointerdown', {bubbles: true, cancelable: true}));"
        " return press(document.body, 'f', {ctrlKey: true}); })()"
    )
    page.until("document.querySelector('[data-key=md] .ui-find')")
    page.type("[data-key=md] .ui-find-search input", "alpha")
    page.until("document.querySelector('[data-key=md] .ui-find-count').textContent === '1 of 2'")
    assert page.js("CSS.highlights.get('ardor-find')?.size") == 2
    return {"matches": 2}


def chat_alone(page: Page) -> dict[str, Any]:
    """A lone Chat takes Ctrl+F with nothing focused."""
    page.js(HELPERS)
    page.until("document.querySelector('[data-key=chat] .ui-chat-text')")
    assert _press(page, "document.body", "f", "{ctrlKey: true}") is True
    page.until("document.querySelector('[data-key=chat] .ui-find')")
    page.type("[data-key=chat] .ui-find-search input", "alpha")
    page.until("document.querySelector('[data-key=chat] .ui-find-count').textContent === '1 of 2'")
    assert page.js("CSS.highlights.get('ardor-find')?.size") == 2
    return {"matches": 2}


APPS: dict[str, Callable[[], App[Any]]] = {
    "find": app,
    "find-ro": locked_app,
    "md": markdown_only_app,
    "chat": chat_only_app,
}
SCENARIOS: dict[str, tuple[str, Callable[[Page], dict[str, Any]]]] = {
    "find": ("find", blocks_find),
    "find-readonly": ("find-ro", blocks_readonly),
    "markdown-sole": ("md", markdown_alone),
    "chat-sole": ("chat", chat_alone),
}


def run_scenario(name: str) -> dict[str, Any]:
    result: dict[str, Any] = {"scenario": name}
    app_name, scenario = SCENARIOS[name]

    def drive(transport: NativeTransport) -> None:
        try:
            page = Page(transport)
            page.until("document.querySelectorAll('[data-id]').length > 1", timeout=20)
            result.update(scenario(page), ok=True)
        except Exception as exc:
            result.update(ok=False, error=f"{type(exc).__name__}: {exc}", trace=traceback.format_exc(limit=3))
        finally:
            transport.close()

    run_native(APPS[app_name](), driver=drive, headless=not os.environ.get("ARDOR_SHOW"))
    return result


def child(name: str, queue: Any) -> None:
    """Runs in a process of its own (Qt wants one window system per process) and sends the result back."""
    queue.put(run_scenario(name))


if __name__ == "__main__":
    print(json.dumps(run_scenario(sys.argv[1]), ensure_ascii=False))
